"""MILP references for the explicitly DPA-conditioned 500-graph subsets."""
import argparse
import json
import os
import shlex
import shutil
import subprocess
import time
from datetime import datetime,timezone
from pathlib import Path
from fullgraph_12h import digest,save,sanitized,execute
import milp_size500_dlc as engine
from submit_ndrs_dlc import CLI,REGION

ROOT=Path('/mnt/workspace/ling/DRS_ling')
REF=Path('/mnt/cpfs_A100/ling/DRS_ling/ndrs-bench/subgraphs-all-20261013-134156')
SELECTED=Path('/mnt/cpfs_A100/ling/DRS_ling/ndrs-bench/dpa-conditioned-new-20261014-004500')
DATASETS=['Patents','Wikipedia_Clickstream']


def prepare(b):
    assert json.loads((SELECTED/'independent_audit.json').read_text())['passed']
    b.mkdir(parents=True,exist_ok=False)
    shutil.copytree(REF/'source',b/'source')
    for src,dst in [(Path(__file__),'launcher.py'),(ROOT/'scripts/milp_size500_dlc.py','milp_size500_dlc.py'),
                    (REF/'fullgraph_12h.py','fullgraph_12h.py'),(REF/'submit_ndrs_dlc.py','submit_ndrs_dlc.py')]:
        shutil.copy2(src,b/dst)
    old=json.loads((REF/'manifest.json').read_text());binary=b/'source/build/bin/altGurobiNDRS.exe'
    assert digest(binary)==old['binaries']['MILP']['sha256']
    samples={}
    for d in DATASETS:
        shutil.copytree(SELECTED/'selected'/d,b/'inputs'/d)
        selected=json.loads((b/'inputs'/d/'manifest.json').read_text())
        assert len(selected['rows'])==500
        samples[d]=[]
        for r in selected['rows']:
            sid=r['selected_id'];p=b/'inputs'/d/f'sample_{sid:03d}.txt'
            assert digest(p)==r['sha256'] and digest(p.with_suffix('.mapping.csv'))==r['mapping_sha256']
            samples[d].append(dict(sample_id=sid,candidate_id=r['candidate_id'],path=str(p),sha256=r['sha256'],memory_gib=1600))
    m=dict(created_utc=datetime.now(timezone.utc).isoformat(),samples=samples,sdk=old['sdk'],license=old['license'],
           binary=str(binary),binary_sha256=digest(binary),wall_seconds=43200,wls_token_minutes=5,
           cpu=16,gpu=0,threads=16,memory_gib=1600,expected_cases=1000,solver_logging=True,
           predecessors={d:None for d in DATASETS},not_before_epoch=time.time()+360,license_handoff_seconds=360,
           external_gate={'Wikipedia_Clickstream':str(REF/'Wikipedia_Clickstream.milp_done.json')},
           selection_source=str(SELECTED),warning='Outcome-conditioned DPA-favorable subset, not representative random sampling.',
           timing_note='New MILP nodes; do not claim same-node timing comparisons with earlier heuristic screening.',
           script_sha256={n:digest(b/n) for n in ['launcher.py','milp_size500_dlc.py','fullgraph_12h.py','submit_ndrs_dlc.py']})
    save(b/'manifest.json',m);print(b,flush=True)


def submit(b):
    jp=b/'jobs.json';jobs=json.loads(jp.read_text()) if jp.exists() else []
    for d in DATASETS:
        if any(j['dataset']==d for j in jobs):continue
        pending=b/(d+'.submitting.json');assert not pending.exists()
        req=json.loads((REF/(d+'.request.json')).read_text())
        req['DisplayName']='ndrs-selected500-MILP-'+d+'-'+b.name[-6:]
        req['UserCommand']=shlex.join(['python3',str(b/'launcher.py'),'worker','--batch',str(b),'--dataset',d])
        save(pending,req)
        q=subprocess.run([CLI,'pai-dlc','CreateJob','--region',REGION,'--body',json.dumps(req)],capture_output=True,text=True,timeout=120)
        (b/(d+'.submission.log')).write_text(sanitized(q.stdout+'\n'+q.stderr))
        if q.returncode:raise RuntimeError('Submission failed; inspect saved log')
        j=dict(dataset=d,job_id=json.loads(q.stdout)['JobId']);jobs.append(j);save(jp,jobs)
        pending.rename(b/(d+'.request.json'));print(json.dumps(j),flush=True)


def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['prepare','submit','worker','one'])
    p.add_argument('--batch',type=Path,required=True);p.add_argument('--dataset',choices=DATASETS);p.add_argument('--sample',type=int)
    a=p.parse_args();b=a.batch.resolve()
    if a.action=='prepare':prepare(b);return
    if a.action=='submit':submit(b);return
    os.umask(0o077);m=json.loads((b/'manifest.json').read_text())
    for n,h in m['script_sha256'].items():assert digest(b/n)==h
    os.environ['NDRS_GUROBI_LOG']='1'
    if a.action=='worker':
        gate=m['external_gate'].get(a.dataset)
        if gate:
            save(b/(a.dataset+'.progress.json'),dict(state='waiting_external_license',gate=gate))
            while not Path(gate).exists():time.sleep(15)
            not_before=json.loads(Path(gate).read_text())['next_start_epoch']
            while time.time()<not_before:time.sleep(max(.01,min(15,not_before-time.time())))
        engine.worker(b,a.dataset)
    else:
        s=next(s for s in m['samples'][a.dataset] if s['sample_id']==a.sample)
        m['datasets']={a.dataset:s};execute(b,m,engine.case(m,a.dataset,s))


if __name__=='__main__':main()
