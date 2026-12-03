"""Separate short SNP A/B diagnostics; never overwrite ongoing full experiments."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import shlex
import shutil
import subprocess
from fullgraph_12h import ROOT,digest,save,sanitized
from submit_ndrs_dlc import CLI,REGION

PARENT=ROOT/'build/ndrs-bench/fullgraph12h-20261009-040510'


def prepare(mode,seconds=300):
    old=json.loads((PARENT/'manifest.json').read_text())
    stamp=datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')
    batch=ROOT/'build/ndrs-bench'/('snpprofile-'+mode+'-'+stamp)
    batch.mkdir(parents=True,exist_ok=False)
    shutil.copy2(ROOT/'scripts/fullgraph_12h.py',batch/'runner.py')
    binary=ROOT/'build/bin/greedyPeelingNDRSParallel.exe'
    shutil.copy2(binary,batch/binary.name)
    for directory in ['src','include']:shutil.copytree(ROOT/directory,batch/'source'/directory)
    shutil.copy2(ROOT/'Makefile',batch/'source/Makefile')
    cases=[dict(c,binary=str(batch/binary.name),binary_sha256=digest(batch/binary.name)) for c in old['cases']
           if c['dataset'] in ['Wikipedia_Clickstream','XBlock-ETH'] and c['method']=='SNP' and c['variant']=='parallel']
    save(batch/'manifest.json',dict(old,created_utc=stamp,cases=cases,
         datasets={c['dataset']:old['datasets'][c['dataset']] for c in cases},wall_seconds=seconds,
         diagnostic_only=True,profile_mode=mode,runner_sha256=digest(batch/'runner.py'),
         input_scope=f'Wikipedia and XBlock full graphs; {seconds}-second SNP diagnostic',
         source_sha256={str(p.relative_to(batch/'source')):digest(p) for p in (batch/'source').rglob('*') if p.is_file()},
         note='SNP_PROFILE=1; baseline retains old behavior; optimized uses checkpoints, small-batch fallback, deduplicated affected-node scans and direct edge index mapping. Existing jobs unchanged.'))
    print(batch,flush=True)


def submit(batch):
    batch=batch.resolve();m=json.loads((batch/'manifest.json').read_text())
    path=batch/'jobs.json';jobs=json.loads(path.read_text()) if path.exists() else []
    for c in m['cases']:
        key=c['key']
        if any(j['key']==key for j in jobs):continue
        pending=batch/(key+'.submitting.json')
        if pending.exists():raise RuntimeError('Ambiguous submission; inspect DLC')
        assert digest(c['binary'])==c['binary_sha256']
        req=json.loads((PARENT/(key+'.request.json')).read_text())
        req['DisplayName']='snp-'+m['profile_mode']+'-'+c['dataset']+'-'+batch.name[-6:]
        req['JobMaxRunningTimeMinutes']=m['wall_seconds']//60+10
        env=['SNP_PROFILE=1']+(['SNP_BASELINE_COPY=1'] if m['profile_mode']=='baseline' else [])
        req['UserCommand']=shlex.join(['env',*env,'python3',str(batch/'runner.py'),'worker','--batch',str(batch),'--keys',key])
        save(pending,req)
        proc=subprocess.run([CLI,'pai-dlc','CreateJob','--region',REGION,'--body',json.dumps(req)],capture_output=True,text=True,timeout=120)
        (batch/(key+'.submission.log')).write_text(sanitized(proc.stdout+'\n'+proc.stderr))
        if proc.returncode:raise RuntimeError('Submission failed; inspect log')
        j=dict(key=key,keys=[key],job_id=json.loads(proc.stdout)['JobId']);jobs.append(j);save(path,jobs)
        pending.rename(batch/(key+'.request.json'));print(json.dumps(j),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['prepare','submit']);p.add_argument('value')
    p.add_argument('--seconds',type=int,default=300);a=p.parse_args()
    if a.action=='prepare':
        assert a.value in ['baseline','optimized'] and 1<=a.seconds<=43200;prepare(a.value,a.seconds)
    else:submit(Path(a.value))
