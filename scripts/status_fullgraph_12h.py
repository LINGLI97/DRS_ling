"""Read-only DLC status plus aggregation for a frozen fullgraph_12h batch."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
from submit_ndrs_dlc import CLI, REGION

p=argparse.ArgumentParser();p.add_argument('batch',type=Path);a=p.parse_args()
batch=a.batch.resolve()
jobs=[]
for name in ('smoke_jobs.json','jobs.json'):
    if (batch/name).exists():jobs.extend(json.loads((batch/name).read_text()))

def status(job):
    r=subprocess.run([CLI,'pai-dlc','GetJob','--region',REGION,'--JobId',job['job_id']],
                     capture_output=True,text=True,timeout=60)
    d=json.loads(r.stdout) if r.returncode==0 else {}
    prefix='smoke_' if job['key']=='smoke' else ''
    cases=[]
    for key in job['keys']:
        work=batch/'results'/(prefix+key)
        path=work/'result.json'
        if path.exists():
            result=json.loads(path.read_text())
            cases.append({k:result.get(k) for k in ('key','status','validation_passed','wall_seconds',
                                                  'build_seconds','query_seconds','peak_rss_bytes')})
        else:
            cases.append(dict(key=key,status='validating' if (work/'measurement.json').exists() else
                              'started' if (work/'started.json').exists() else 'not_started'))
    return dict(job_id=job['job_id'],group=job['key'],dlc_status=d.get('Status','query_error'),
                reason=d.get('ReasonMessage'),cases=cases)

with ThreadPoolExecutor(max_workers=4) as pool:
    for row in pool.map(status,jobs):print(json.dumps(row,ensure_ascii=False),flush=True)
subprocess.run([sys.executable,str(batch/'runner.py'),'summary','--batch',str(batch)],check=True)
