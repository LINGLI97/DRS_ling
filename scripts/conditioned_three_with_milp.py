"""Three same-node heuristic-screening + selected-500 MILP jobs.

CFD permits equality. AML/XBlock require strict DPA advantage. All evidence is
retained and explicitly labelled outcome-conditioned, not random benchmarking.
"""
import argparse
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
if (HERE/'repro/scripts').exists():sys.path.insert(0,str(HERE/'repro/scripts'))
from fullgraph_12h import digest,save,sanitized

ROOT=Path('/mnt/workspace/ling/DRS_ling')
REF=Path('/mnt/cpfs_A100/ling/DRS_ling/ndrs-bench/subgraphs-all-20261013-134156')
DATASETS=['CFD','AML','XBlock-ETH']
CLI='/etc/dsw/runtime/export_bin/aliyun'
REGION='cn-wulanchabu'


def prepare(batch):
    import dpa_conditioned_resample as screen
    screen.prepare(batch,DATASETS,allow_ties=['CFD'],seed_base=202610150000)
    (batch/'launcher.py').rename(batch/'screen.py')
    for src,name in [(Path(__file__),'launcher.py'),(ROOT/'scripts/audit_dpa_conditioned.py','audit.py'),
                     (ROOT/'scripts/milp_size500_dlc.py','milp_engine.py'),
                     (REF/'fullgraph_12h.py','fullgraph_12h.py'),
                     (REF/'submit_ndrs_dlc.py','submit_ndrs_dlc.py')]:
        shutil.copy2(src,batch/name)
    m=json.loads((batch/'manifest.json').read_text());old=json.loads((REF/'manifest.json').read_text())
    binary=batch/'source/build/bin/altGurobiNDRS.exe'
    assert digest(binary)==old['binaries']['MILP']['sha256']
    m.update(binary=str(binary),binary_sha256=digest(binary),license=old['license'],
             milp_predecessors={'CFD':None,'AML':None,'XBlock-ETH':'CFD'},
             not_before_epoch=time.time()+360,license_handoff_seconds=360,
             workflow='same DLC node: screen four heuristics, audit selected 500, MILP selected 500',
             timing_note='All five methods for each dataset run sequentially on the same node, configured 16 threads.')
    for name in ['launcher.py','screen.py','audit.py','milp_engine.py','fullgraph_12h.py','submit_ndrs_dlc.py']:
        m['scripts_sha256'][name]=digest(batch/name)
    save(batch/'manifest.json',m)


def run_milp(batch,d,m):
    import milp_engine as engine
    selected=json.loads((batch/'selected'/d/'manifest.json').read_text())
    assert json.loads((batch/(d+'.independent_audit.json')).read_text())['passed']
    sub=batch/(d+'_milp');sub.mkdir(exist_ok=True)
    for source,target in [('milp_engine.py','launcher.py'),('fullgraph_12h.py','fullgraph_12h.py'),
                          ('submit_ndrs_dlc.py','submit_ndrs_dlc.py')]:
        if not (sub/target).exists():shutil.copy2(batch/source,sub/target)
        assert digest(sub/target)==digest(batch/source)
    samples=[]
    for r in selected['rows']:
        sid=r['selected_id'];p=batch/'selected'/d/f'sample_{sid:03d}.txt'
        assert digest(p)==r['sha256']
        samples.append(dict(sample_id=sid,candidate_id=r['candidate_id'],path=str(p),
                            sha256=r['sha256'],memory_gib=1600))
    assert len(samples)==500 and {r['sample_id'] for r in samples}==set(range(500))
    not_before=m['not_before_epoch'];pred=m['milp_predecessors'][d]
    if pred:
        gate=batch/(pred+'_milp')/(pred+'.milp_done.json')
        save(batch/(d+'.workflow.json'),dict(state='waiting_milp_license',predecessor=pred))
        while not gate.exists():time.sleep(15)
        done=json.loads(gate.read_text());assert done['completed']
        not_before=max(not_before,done['next_start_epoch'])
    mm={k:m[k] for k in ['sdk','license','binary','binary_sha256','wall_seconds','threads','cpu','gpu','memory_gib']}
    mm.update(samples={d:samples},predecessors={d:None},not_before_epoch=not_before,
              wls_token_minutes=5,license_handoff_seconds=360,solver_logging=True,
              script_sha256={name:digest(sub/name) for name in ['launcher.py','fullgraph_12h.py','submit_ndrs_dlc.py']})
    if (sub/'manifest.json').exists():assert json.loads((sub/'manifest.json').read_text())==mm
    else:save(sub/'manifest.json',mm)
    os.environ['NDRS_GUROBI_LOG']='1'
    save(batch/(d+'.workflow.json'),dict(state='milp',results=str(sub/'results')))
    engine.worker(sub,d)
    screening_host=json.loads((batch/(d+'.host.json')).read_text())
    milp_host=json.loads((sub/(d+'.host.json')).read_text())
    assert screening_host['hostname']==milp_host['hostname'] and screening_host['affinity']==milp_host['affinity']
    save(batch/(d+'.workflow.json'),dict(state='finished',heuristic_samples=500,
         same_node_verified=True,milp_summary=json.loads((sub/(d+'.summary.json')).read_text())))


def worker(batch,d):
    import screen
    os.umask(0o077)
    m=json.loads((batch/'manifest.json').read_text())
    for name,h in m['scripts_sha256'].items():assert digest(batch/name)==h
    save(batch/(d+'.workflow.json'),dict(state='screening',allow_ties=d in m['allow_ties']))
    screen.worker(batch,d)
    subprocess.run([sys.executable,str(batch/'audit.py'),str(batch),'--dataset',d],check=True)
    run_milp(batch,d,m)


def submit(batch):
    jp=batch/'jobs.json';jobs=json.loads(jp.read_text()) if jp.exists() else []
    for d in DATASETS:
        if any(j['dataset']==d for j in jobs):continue
        pending=batch/(d+'.submitting.json');assert not pending.exists(),'ambiguous submission; inspect first'
        req=json.loads((REF/(d+'.request.json')).read_text())
        req['DisplayName']='ndrs-selected500-all-'+d+'-'+batch.name[-6:]
        req['UserCommand']=shlex.join(['python3',str(batch/'launcher.py'),'worker','--batch',str(batch),'--dataset',d])
        req['JobMaxRunningTimeMinutes']=0
        save(pending,req)
        q=subprocess.run([CLI,'pai-dlc','CreateJob','--region',REGION,'--body',json.dumps(req)],capture_output=True,text=True,timeout=120)
        (batch/(d+'.submission.log')).write_text(sanitized(q.stdout+'\n'+q.stderr))
        if q.returncode:raise RuntimeError('submission failed; sanitized log saved')
        j=dict(dataset=d,job_id=json.loads(q.stdout)['JobId']);jobs.append(j);save(jp,jobs)
        pending.rename(batch/(d+'.request.json'));print(json.dumps(j),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['prepare','worker','submit'])
    p.add_argument('--batch',type=Path,required=True);p.add_argument('--dataset',choices=DATASETS)
    a=p.parse_args();b=a.batch.resolve()
    if a.action=='prepare':prepare(b)
    elif a.action=='submit':submit(b)
    else:worker(b,a.dataset)
