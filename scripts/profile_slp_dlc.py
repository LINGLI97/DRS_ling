"""Short, isolated full-graph SLP diagnostics; not formal benchmark replacements."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile

from fullgraph_12h import ROOT, digest, save, sanitized, validate
from submit_ndrs_dlc import CLI, REGION

PARENT = ROOT/'build/ndrs-bench/fullgraph12h-20261009-040510'


def prepare(full=False, datasets=('Patents','Wikipedia_Clickstream')):
    old = json.loads((PARENT/'manifest.json').read_text())
    binary = ROOT/'build/bin/SLPNDRSParallel.exe'
    baseline = PARENT/'source/build/bin/SLPNDRSParallel.exe'
    checks=[]
    with tempfile.TemporaryDirectory(prefix='slp-profile-check-') as directory:
        tmp=Path(directory)
        for dataset in ['CFD','AML','Patents','Wikipedia_Clickstream','XBlock-ETH']:
            graph=ROOT/'datasets_preprocessed/samples_20261009'/dataset/'sample_000.txt'
            results=[]
            for label,exe in [('baseline',baseline),('profile',binary)]:
                output=tmp/(dataset+'-'+label+'.txt')
                env=dict(os.environ,OMP_NUM_THREADS='16',OMP_DYNAMIC='FALSE',SLP_PROFILE='1')
                proc=subprocess.run([str(exe),'-i',str(graph),'-o',str(output)],env=env,
                                    capture_output=True,text=True,timeout=90,check=True)
                if label=='profile': assert 'SLP_PROFILE elapsed_s=' in proc.stderr
                if not output.exists():
                    assert 'No solution found' in proc.stdout, (dataset,label,proc.stdout)
                    results.append(('no_solution',))
                    continue
                lines=output.read_text().splitlines()
                results.append((lines[0],lines[3],sorted(lines[4:])))
                assert validate(graph,output)['validation_passed']
            assert results[0]==results[1], dataset
            checks.append(dict(dataset=dataset,validated=results[0]!=('no_solution',),
                               identical_outcome=True,outcome='no_solution' if results[0]==('no_solution',) else 'valid_solution'))
    stamp=datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')
    batch=ROOT/'build/ndrs-bench'/(('slpcheckpoints-' if full else 'slpprofile-')+stamp)
    batch.mkdir(parents=True,exist_ok=False)
    shutil.copy2(ROOT/'scripts/fullgraph_12h.py',batch/'runner.py')
    shutil.copy2(binary,batch/binary.name)
    for directory in ['src','include']:
        shutil.copytree(ROOT/directory,batch/'source'/directory)
    shutil.copy2(ROOT/'Makefile',batch/'source/Makefile')
    cases=[]
    for c in old['cases']:
        if c['dataset'] in datasets and c['method']=='SLP' and c['variant']=='parallel':
            cases.append(dict(c,binary=str(batch/binary.name),binary_sha256=digest(batch/binary.name)))
    save(batch/'manifest.json',dict(old,cases=cases,
         datasets={c['dataset']:old['datasets'][c['dataset']] for c in cases},
         wall_seconds=43200 if full else 300,created_utc=stamp,runner_sha256=digest(batch/'runner.py'),
         source_sha256={str(p.relative_to(batch/'source')):digest(p) for p in (batch/'source').rglob('*') if p.is_file()},
         input_scope=', '.join(datasets)+' complete graphs, parallel SLP only',
         diagnostic_only=not full,smoke_checks=checks,
         note=('Deletion-checkpoint optimized SLP, original top-K selection preserved, 12h per full graph; profiling enabled.' if full else
               'SLP_PROFILE=1, 10-second heartbeat, inclusive phase timers. Diagnostic timeout is intentional, not a new 12h failure.')))
    print(batch,flush=True)


def submit(batch):
    batch=batch.resolve();manifest=json.loads((batch/'manifest.json').read_text())
    jobs_file=batch/'jobs.json';jobs=json.loads(jobs_file.read_text()) if jobs_file.exists() else []
    for case in manifest['cases']:
        key=case['key']
        if any(j['key']==key for j in jobs):continue
        pending=batch/(key+'.submitting.json')
        if pending.exists():raise RuntimeError('Ambiguous submission for '+key)
        assert digest(case['binary'])==case['binary_sha256']
        request=json.loads((PARENT/(key+'.request.json')).read_text())
        request['DisplayName']='ndrs-'+batch.name.split('-')[0]+'-'+case['dataset']+'-'+batch.name[-6:]
        request['JobMaxRunningTimeMinutes']=780 if manifest['wall_seconds']==43200 else 15
        request['UserCommand']=shlex.join(['env','SLP_PROFILE=1','python3',str(batch/'runner.py'),
                                          'worker','--batch',str(batch),'--keys',key])
        save(pending,request)
        proc=subprocess.run([CLI,'pai-dlc','CreateJob','--region',REGION,'--body',json.dumps(request)],
                            capture_output=True,text=True,timeout=120)
        (batch/(key+'.submission.log')).write_text(sanitized(proc.stdout+'\n'+proc.stderr))
        if proc.returncode:raise RuntimeError('Submission failed; inspect log')
        job=dict(key=key,keys=[key],job_id=json.loads(proc.stdout)['JobId'])
        jobs.append(job);save(jobs_file,jobs);pending.rename(batch/(key+'.request.json'))
        print(json.dumps(job),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['prepare','submit'])
    parser.add_argument('batch',type=Path,nargs='?')
    parser.add_argument('--full',action='store_true',help='Optimized full run, 12h budget, separate batch')
    parser.add_argument('--datasets',nargs='+',choices=['CFD','AML','Patents','Wikipedia_Clickstream','XBlock-ETH'],
                        default=['Patents','Wikipedia_Clickstream'])
    args=parser.parse_args()
    if args.action=='prepare':prepare(args.full, args.datasets)
    else:submit(args.batch)
