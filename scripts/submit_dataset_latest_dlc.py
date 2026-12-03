"""Five full-graph jobs: four serial/parallel pairs plus MILP per dataset."""
import argparse
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import time
from fullgraph_12h import ROOT, METHODS, digest, save, sanitized
from submit_ndrs_dlc import CLI, REGION, IMAGE

DATASETS = ('CFD', 'AML', 'Patents', 'Wikipedia_Clickstream', 'XBlock-ETH')
ORDER = ('SLP', 'CGP', 'DPA', 'SNP', 'MILP')
CONFIGS = [(m,v) for m in ORDER for v in (('parallel',) if m=='MILP' else ('serial','parallel'))]


def prepare():
    stamp = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')
    batch = ROOT/'build/ndrs-bench'/('dataset-latest-'+stamp)
    source = batch/'source'
    source.mkdir(parents=True)
    for directory in ('src', 'include'):
        shutil.copytree(ROOT/directory, source/directory)
    shutil.copy2(ROOT/'Makefile', source/'Makefile')
    for src, dst in [('fullgraph_12h.py', 'runner.py'),
                     ('fullgraph_12h.py', 'fullgraph_12h.py'),
                     ('submit_ndrs_dlc.py', 'submit_ndrs_dlc.py'),
                     ('submit_dataset_latest_dlc.py', 'launcher.py')]:
        shutil.copy2(ROOT/'scripts'/src, batch/dst)
    sdk = ROOT/'.deps/gurobi1303/linux64'
    names = {(m,v): METHODS[m]+('Parallel' if v=='parallel' and m!='MILP' else '')+'.exe' for m,v in CONFIGS}
    with (batch/'build.log').open('w') as log:
        subprocess.run(['make', '-j4', 'GUROBI_DIR='+str(sdk),
                        *['build/bin/'+name for name in names.values()]],
                       cwd=source, stdout=log, stderr=subprocess.STDOUT, check=True)
    datasets = {}
    cases = []
    for dataset in DATASETS:
        path = ROOT/'datasets_preprocessed'/dataset/'graph_ndrs_local.txt'
        datasets[dataset] = dict(path=str(path), sha256=digest(path),
                                 bytes=path.stat().st_size, memory_gib=1600)
        for method,variant in CONFIGS:
            binary = source/'build/bin'/names[method,variant]
            cases.append(dict(key=f'{dataset}_{method}_{variant}', dataset=dataset,
                              method=method, variant=variant, threads=16 if variant=='parallel' else 1,
                              binary=str(binary), binary_sha256=digest(binary)))
    manifest = dict(created_utc=stamp, datasets=datasets, cases=cases,
                    wall_seconds=43200, cpu=16, gpu=0, memory_gib=1600,
                    sdk=str(sdk), license=str(ROOT/'gurobi-new.lic'),
                    configuration_order=CONFIGS, expected_jobs=5, expected_configurations=45,
                    input_scope='Five full preprocessed graphs; DBLP excluded',
                    wall_definition='Per-method executable wall time including read/build, solve and output; excludes license wait and validation.',
                    index_size_bytes=None, index_size_reason='No reusable persisted query index.',
                    license_policy='Only one MILP process in this batch holds the shared filesystem flock at a time.',
                    git_head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
                    git_dirty=True,
                    source_sha256={str(p.relative_to(source)):digest(p) for p in source.rglob('*')
                                   if p.is_file() and 'build' not in p.relative_to(source).parts},
                    runner_sha256=digest(batch/'runner.py'), launcher_sha256=digest(batch/'launcher.py'))
    save(batch/'manifest.json',manifest)
    print(batch,flush=True)


def worker(batch, dataset):
    manifest=json.loads((batch/'manifest.json').read_text())
    assert digest(batch/'runner.py')==manifest['runner_sha256']
    failures=[]
    for method,variant in manifest['configuration_order']:
        key=f'{dataset}_{method}_{variant}'
        status_path=batch/(dataset+'.progress.json')
        def run():
            save(status_path,dict(dataset=dataset,method=method,variant=variant,state='executing',utc=datetime.now(timezone.utc).isoformat()))
            rc=subprocess.run([sys.executable,str(batch/'runner.py'),'one','--batch',str(batch),'--keys',key]).returncode
            if rc:failures.append(dict(key=key,returncode=rc))
        if method=='MILP':
            save(status_path,dict(dataset=dataset,method=method,state='waiting_license',utc=datetime.now(timezone.utc).isoformat()))
            # NAS-shared advisory lock: released automatically even if worker is killed.
            # No solver child is launched before the lock is held.
            with (batch/'milp-session.lock').open('a') as lock:
                fcntl.flock(lock,fcntl.LOCK_EX)
                run()
        else:run()
    save(batch/(dataset+'.progress.json'),dict(dataset=dataset,state='finished',worker_failures=failures))
    if failures:raise SystemExit(1)


def smoke(batch):
    manifest=json.loads((batch/'manifest.json').read_text())
    # Local sample checks do not create any additional DLC jobs.
    for method,variant in CONFIGS:
        key=f'CFD_{method}_{variant}'
        subprocess.run([sys.executable,str(batch/'runner.py'),'one','--batch',str(batch),
                        '--keys',key,'--smoke'],check=True)
        row=json.loads((batch/'results'/('smoke_'+key)/'result.json').read_text())
        assert row['validation_passed'],(method,row.get('status'))
    save(batch/'smoke_passed.json',dict(configurations=CONFIGS,validated=True))


def submit(batch):
    manifest=json.loads((batch/'manifest.json').read_text())
    assert json.loads((batch/'smoke_passed.json').read_text())['validated']
    assert digest(batch/'launcher.py')==manifest['launcher_sha256']
    assert digest(batch/'runner.py')==manifest['runner_sha256']
    for case in manifest['cases']:
        assert digest(case['binary'])==case['binary_sha256']
    jobs_path=batch/'jobs.json'
    jobs=json.loads(jobs_path.read_text()) if jobs_path.exists() else []
    for dataset in DATASETS:
        if any(j['key']==dataset for j in jobs):continue
        pending=batch/(dataset+'.submitting.json')
        if pending.exists():raise RuntimeError('Ambiguous prior submission: '+dataset)
        command=shlex.join(['python3',str(batch/'launcher.py'),'worker','--batch',str(batch),'--dataset',dataset])
        request=dict(DisplayName='ndrs-latest-'+dataset+'-'+manifest['created_utc'],
                     WorkspaceId='217493',ResourceId='quotaqpjg92lxy7y',JobType='PyTorchJob',
                     # 108h work + up to 48h license wait + validation overhead.
                     JobMaxRunningTimeMinutes=10080,
                     Settings={'Tags':{'meta-model':'Others','meta-train-stage':'PostTrain-RL',
                                       'meta-teacher-direction':'General','meta-job-type':'Exp-ValidateInfra'}},
                     DataSources=[{'DataSourceId':'d-lied4wkdyq29g7sf1h','DataSourceVersion':'v3','MountPath':'/mnt/workspace'}],
                     JobSpecs=[{'Type':'Worker','PodCount':1,'Image':IMAGE,
                                'ResourceConfig':{'CPU':'16','GPU':'0','Memory':'1600Gi'}}],
                     UserCommand=command)
        save(pending,request)
        p=subprocess.run([CLI,'pai-dlc','CreateJob','--region',REGION,'--body',json.dumps(request)],
                         capture_output=True,text=True,timeout=120)
        (batch/(dataset+'.submission.log')).write_text(sanitized(p.stdout+p.stderr))
        if p.returncode:raise RuntimeError('Submission failed: '+dataset)
        job=dict(key=dataset,keys=[c['key'] for c in manifest['cases'] if c['dataset']==dataset],
                 job_id=json.loads(p.stdout)['JobId'])
        jobs.append(job);save(jobs_path,jobs)
        pending.rename(batch/(dataset+'.request.json'))
        print(json.dumps(job),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['prepare','smoke','submit','worker'])
    parser.add_argument('--batch',type=Path)
    parser.add_argument('--dataset',choices=DATASETS)
    args=parser.parse_args()
    if args.action=='prepare':prepare()
    elif args.action=='worker':worker(args.batch.resolve(),args.dataset)
    elif args.action=='smoke':smoke(args.batch.resolve())
    else:submit(args.batch.resolve())
