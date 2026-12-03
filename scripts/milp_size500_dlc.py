"""Five single-node MILP jobs, two WLS lanes, isolated 500-node sample batch."""
import argparse
import collections
import json
import os
import shlex
import shutil
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from fullgraph_12h import digest, save, sanitized, execute
from submit_ndrs_dlc import CLI, REGION

ROOT = Path('/mnt/cpfs_A100/ling/DRS_ling')
OLD = ROOT/'ndrs-bench/subgraphs-all-20261013-015426'
SAMPLES = ROOT/'datasets_preprocessed/samples_size500_20261013'
DIAGNOSTIC = ROOT/'ndrs-bench/milp-patents045-log-20261013'
DATASETS = ['CFD','AML','Patents','Wikipedia_Clickstream','XBlock-ETH']
OLD_JOBS = {'Patents':'dlc1f5v6rv4mkfdi','Wikipedia_Clickstream':'dlc1f5v6rvc03loq','XBlock-ETH':'dlc1ffus5nyha33s'}
PREDECESSORS = {'CFD':None,'AML':None,'Patents':'CFD','Wikipedia_Clickstream':'AML','XBlock-ETH':'Patents'}


def prepare(batch):
    stopped = {}
    for d,j in OLD_JOBS.items():
        q = subprocess.run([CLI,'pai-dlc','GetJob','--region',REGION,'--JobId',j],capture_output=True,text=True,check=True)
        status = json.loads(q.stdout)['Status']
        assert status in ['Stopped','Succeeded','Failed'], (d,status)
        stopped[d] = status
    batch.mkdir(parents=True,exist_ok=False)
    old = json.loads((OLD/'manifest.json').read_text())
    shutil.copytree(DIAGNOSTIC/'source',batch/'source')
    for source,name in [(Path(__file__),'launcher.py'),(OLD/'fullgraph_12h.py','fullgraph_12h.py'),
                        (OLD/'submit_ndrs_dlc.py','submit_ndrs_dlc.py')]:
        shutil.copy2(source,batch/name)
    shutil.copytree(SAMPLES,batch/'inputs')
    binary = batch/'source/build/bin/altGurobiNDRS.exe'
    diagnostic = json.loads((DIAGNOSTIC/'manifest.json').read_text())
    assert digest(binary) == diagnostic['cases'][0]['binary_sha256']
    samples = {}
    for d in DATASETS:
        data = json.loads((batch/'inputs'/d/'manifest.json').read_text())
        assert data['target']==500 and data['count']==500
        assert {r['sample_id'] for r in data['rows']}==set(range(500))
        samples[d] = []
        for r in data['rows']:
            path = batch/'inputs'/d/f'sample_{r["sample_id"]:03d}.txt'
            assert digest(path)==r['sha256']
            assert digest(path.with_suffix('.mapping.csv'))==r['mapping_sha256']
            samples[d].append(dict(r,path=str(path),memory_gib=1600))
    now = time.time()
    manifest = dict(created_utc=datetime.now(timezone.utc).isoformat(),samples=samples,
                    sdk=old['sdk'],license=old['license'],wall_seconds=43200,wls_token_minutes=5,
                    cpu=16,gpu=0,memory_gib=1600,threads=16,expected_cases=2500,
                    predecessors=PREDECESSORS,license_handoff_seconds=360,not_before_epoch=now+360,
                    binary=str(binary),binary_sha256=digest(binary),
                    script_sha256={n:digest(batch/n) for n in ['launcher.py','fullgraph_12h.py','submit_ndrs_dlc.py']},
                    source_sha256={str(p.relative_to(batch/'source')):digest(p) for d in ['src','include'] for p in (batch/'source'/d).rglob('*') if p.is_file()},
                    solver_logging=True,old_jobs_confirmed_stopped=stopped,
                    note='MILP only; 500 subgraphs per dataset, target 500 nodes. Same optimized model as old batch, logging enabled. Two static license lanes, six-minute cooldown. No old results mixed in.')
    save(batch/'manifest.json',manifest)
    event = dict(event='user_authorized_switch_to_size500',utc=manifest['created_utc'],new_batch=str(batch),old_jobs=stopped)
    save(OLD/'switch_to_size500.json',event)
    for d,status in stopped.items():
        if status=='Succeeded':continue
        p=OLD/(d+'.progress.json');previous=json.loads(p.read_text())
        record=dict(state='cancelled_by_user',reason='Switch to size500 MILP batch',previous_progress=previous,new_batch=str(batch),utc=manifest['created_utc'])
        if previous.get('state')=='executing':
            case_dir=OLD/'results'/f'{d}_sample_{previous["sample_id"]:03d}_MILP_parallel'
            if case_dir.exists() and not (case_dir/'result.json').exists():save(case_dir/'cancellation.json',record)
        save(p,record)
    print('PREPARED',batch,flush=True)


def case(m,d,s):
    return dict(key=f'{d}_sample_{s["sample_id"]:03d}_MILP_parallel',dataset=d,sample_id=s['sample_id'],
                method='MILP',variant='parallel',threads=16,binary=m['binary'],binary_sha256=m['binary_sha256'])


def summarize(batch,d):
    rows=[json.loads(p.read_text()) for p in (batch/'results').glob(d+'_sample_*_MILP_parallel/result.json')]
    save(batch/(d+'.summary.json'),dict(expected=500,ended=len(rows),validated=sum(bool(r.get('validation_passed')) for r in rows),
                                      proven=sum(bool(r.get('optimality_proved')) for r in rows),statuses=dict(collections.Counter(r['status'] for r in rows))))


def worker(batch,d):
    os.umask(0o077)
    m=json.loads((batch/'manifest.json').read_text())
    for n,h in m['script_sha256'].items():assert digest(batch/n)==h
    cpus=sorted(os.sched_getaffinity(0))[:16];assert len(cpus)==16
    os.sched_setaffinity(0,cpus)
    host=dict(hostname=socket.gethostname(),affinity=cpus,utc=datetime.now(timezone.utc).isoformat())
    hp=batch/(d+'.host.json')
    if hp.exists():assert json.loads(hp.read_text())['hostname']==host['hostname'],'Do not mix nodes'
    else:save(hp,host)
    predecessor=m['predecessors'][d]
    save(batch/(d+'.progress.json'),dict(state='waiting_license',predecessor=predecessor,not_before_epoch=m['not_before_epoch']))
    not_before=m['not_before_epoch']
    if predecessor:
        gate=batch/(predecessor+'.milp_done.json')
        while not gate.exists():time.sleep(15)
        done=json.loads(gate.read_text());assert done['completed']
        not_before=max(not_before,done['next_start_epoch'])
    while time.time()<not_before:time.sleep(max(.01,min(15,not_before-time.time())))
    for s in sorted(m['samples'][d],key=lambda r:r['sample_id']):
        c=case(m,d,s);p=batch/'results'/c['key']/'result.json'
        if p.exists():continue
        for attempt in range(3):
            save(batch/(d+'.progress.json'),dict(state='executing',sample_id=s['sample_id'],method='MILP',utc=datetime.now(timezone.utc).isoformat()))
            subprocess.run([sys.executable,str(batch/'launcher.py'),'one','--batch',str(batch),'--dataset',d,'--sample',str(s['sample_id'])],check=True)
            r=json.loads(p.read_text())
            if r.get('diagnostic')!='license_service_check_log':break
            if attempt==2:raise RuntimeError('Repeated WLS failure')
            archive=batch/'license_retries';archive.mkdir(exist_ok=True)
            p.parent.rename(archive/(c['key']+f'_attempt{attempt+1}'))
            save(batch/(d+'.progress.json'),dict(state='license_retry_cooldown',sample_id=s['sample_id']))
            time.sleep(360)
        summarize(batch,d)
    save(batch/(d+'.milp_done.json'),dict(completed=True,next_start_epoch=time.time()+360))
    save(batch/(d+'.progress.json'),dict(state='finished',samples=500,configurations=500))


def submit(batch):
    m=json.loads((batch/'manifest.json').read_text())
    jp=batch/'jobs.json';jobs=json.loads(jp.read_text()) if jp.exists() else []
    for d in DATASETS:
        if any(j['dataset']==d for j in jobs):continue
        pending=batch/(d+'.submitting.json');assert not pending.exists(),'Ambiguous previous submission'
        req=json.loads((OLD/(d+'.request.json')).read_text())
        req['DisplayName']='ndrs-size500-milp-'+d+'-'+batch.name[-6:]
        req['UserCommand']=shlex.join(['python3',str(batch/'launcher.py'),'worker','--batch',str(batch),'--dataset',d])
        req['JobMaxRunningTimeMinutes']=0
        save(pending,req)
        q=subprocess.run([CLI,'pai-dlc','CreateJob','--region',REGION,'--body',json.dumps(req)],capture_output=True,text=True,timeout=120)
        (batch/(d+'.submission.log')).write_text(sanitized(q.stdout+'\n'+q.stderr))
        if q.returncode:raise RuntimeError('Submission failed; inspect log')
        job=dict(dataset=d,job_id=json.loads(q.stdout)['JobId']);jobs.append(job);save(jp,jobs)
        pending.rename(batch/(d+'.request.json'));print(json.dumps(job),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['prepare','submit','worker','one'])
    p.add_argument('--batch',type=Path,required=True);p.add_argument('--dataset',choices=DATASETS);p.add_argument('--sample',type=int)
    a=p.parse_args();b=a.batch.resolve()
    if a.action=='prepare':prepare(b)
    elif a.action=='submit':submit(b)
    elif a.action=='worker':worker(b,a.dataset)
    else:
        os.umask(0o077);m=json.loads((b/'manifest.json').read_text())
        s=next(s for s in m['samples'][a.dataset] if s['sample_id']==a.sample)
        m['datasets']={a.dataset:s};execute(b,m,case(m,a.dataset,s))
