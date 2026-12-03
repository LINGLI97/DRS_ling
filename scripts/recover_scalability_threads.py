"""Recover failed WLS thread job with verified TLS and tiny-model preflight.

No certificate verification bypass, license change, or algorithm change.
"""
import argparse
import copy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import socket
import ssl
import subprocess
import sys
import time

from fullgraph_12h import digest, execute, save, sanitized


def prepare(old, new):
    os.umask(0o077)
    new.mkdir(parents=True,exist_ok=False)
    m=json.loads((old/'manifest.json').read_text())
    for name in m['scripts_sha256']:
        assert digest(old/name)==m['scripts_sha256'][name]
        shutil.copy2(old/name,new/name)
    shutil.copy2(Path(__file__),new/'recovery.py')
    shutil.copy2(old/'input_plan.json',new/'input_plan.json')
    m['cases']=[c for c in m['cases'] if c['dimension']=='threads']
    assert len(m['cases'])==5 and all(c['method']=='MILP' and c['repeat']==0 for c in m['cases'])
    m.update(expected_jobs=1,expected_cases=5,predecessors={'threads':None},
             created_utc=datetime.now(timezone.utc).isoformat(),recovery_of=str(old),
             recovery_script_sha256=digest(new/'recovery.py'))
    save(new/'manifest.json',m)
    save(new/'schedule_checks.json',dict(passed=True,expected_cases=5,run_repeats=1,
         same_frozen_binary=True,preflight_required=True))
    gate=old/'threads.milp_done.json'
    assert not gate.exists(), 'Existing completion gate must not be overwritten'
    previous_gate=str(gate.readlink()) if gate.is_symlink() else None
    temp_gate=old/'threads.milp_done.json.replacement'
    assert not temp_gate.exists() and not temp_gate.is_symlink()
    temp_gate.symlink_to(new/'threads.milp_done.json')
    temp_gate.replace(gate)
    save(old/'threads_recovery.json',dict(replacement=str(new),original_job='dlc1w3ri8bztrsrx',
        original_status='Failed',reason='TLS hostname mismatch; preserve failed attempts',
        edge_gate=str(gate),previous_gate=previous_gate,ssl_verification_disabled=False))
    print('prepared',new)


def worker(batch):
    os.umask(0o077)
    m=json.loads((batch/'manifest.json').read_text())
    assert digest(batch/'recovery.py')==m['recovery_script_sha256']
    report=dict(hostname=socket.gethostname(),attempts=[])
    for attempt in range(3):
        try:
            ips=sorted({r[4][0] for r in socket.getaddrinfo('token.gurobi.com',443,type=socket.SOCK_STREAM)})
            with socket.create_connection(('token.gurobi.com',443),timeout=15) as s:
                with ssl.create_default_context().wrap_socket(s,server_hostname='token.gurobi.com') as tls:
                    report.update(tls_verified=True,ips=ips,peer=tls.getpeername(),
                                  certificate_names=tls.getpeercert().get('subjectAltName'))
            break
        except Exception as e:
            report['attempts'].append(dict(error=str(e),utc=datetime.now(timezone.utc).isoformat()))
            save(batch/'tls_preflight.json',report)
            if attempt==2:raise
            time.sleep(30)
    save(batch/'tls_preflight.json',report)
    # Two vertices and one edge: validates real WLS authorization, not scalability.
    graph=batch/'license_smoke_graph.txt'
    graph.write_text('-1\n2\n1\n1\n1\n1\n1\n0 0 0\n')
    sm=copy.deepcopy(m);sm['wall_seconds']=90
    sm['datasets']={'license_smoke':dict(path=str(graph),sha256=digest(graph),memory_gib=4)}
    c=copy.deepcopy(m['cases'][0]);c.update(key='license_smoke',dataset='license_smoke',graph_key='license_smoke',threads=1)
    os.environ['NDRS_GUROBI_LOG']='1'
    execute(batch,sm,c)
    r=json.loads((batch/'results/license_smoke/result.json').read_text())
    assert r['status']=='finished' and r['validation_passed'] and r.get('optimality_proved'), 'WLS smoke failed; inspect sanitized log'
    save(batch/'preflight_passed.json',dict(passed=True,utc=datetime.now(timezone.utc).isoformat(),
         tls_verified=True,tiny_milp_proven=True,not_a_benchmark_measurement=True))
    # Let the preflight token expire before launching the benchmark lane.
    save(batch/'recovery_progress.json',dict(state='license_cooldown',seconds=360))
    time.sleep(360)
    os.execv(sys.executable,[sys.executable,str(batch/'launcher.py'),'worker','--batch',str(batch),'--dimension','threads'])


def submit(old,new):
    import shlex
    assert not (new/'job.json').exists() and not (new/'submitting.json').exists()
    req=json.loads((old/'threads.request.json').read_text())
    req['DisplayName']='ndrs-scalability-threads-wls-recovery'
    req['UserCommand']=shlex.join(['python3',str(new/'recovery.py'),'worker','--batch',str(new)])
    save(new/'submitting.json',req)
    q=subprocess.run(['/etc/dsw/runtime/export_bin/aliyun','pai-dlc','CreateJob','--region','cn-wulanchabu',
                      '--body',json.dumps(req)],capture_output=True,text=True,timeout=120)
    (new/'submission.log').write_text(sanitized(q.stdout+'\n'+q.stderr))
    if q.returncode:raise RuntimeError('Check sanitized submission.log')
    job=dict(dimension='threads',job_id=json.loads(q.stdout)['JobId'])
    save(new/'job.json',job);save(new/'jobs.json',[job])
    (new/'submitting.json').rename(new/'threads.request.json')
    print(json.dumps(job))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['prepare','submit','worker'])
    p.add_argument('--old',type=Path)
    p.add_argument('--batch',type=Path,required=True)
    a=p.parse_args()
    if a.action=='prepare':prepare(a.old,a.batch)
    elif a.action=='submit':submit(a.old,a.batch)
    else:worker(a.batch)
