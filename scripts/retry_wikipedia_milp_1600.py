"""Retry the memory-limited Wikipedia MILP, after the existing MILP finishes."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import time

from fullgraph_12h import ROOT, digest, save, sanitized
from submit_ndrs_dlc import CLI, REGION

KEY = 'Wikipedia_Clickstream_MILP_parallel'


def prepare(parent):
    parent = parent.resolve()
    old = json.loads((parent/'manifest.json').read_text())
    result = json.loads((parent/'results'/KEY/'result.json').read_text())
    assert result['solver_status'] == 17 and not result['validation_passed']
    case = dict(next(c for c in old['cases'] if c['key'] == KEY))
    spec = dict(old['datasets'][case['dataset']], memory_gib=1600)
    assert digest(spec['path']) == spec['sha256']
    assert digest(case['binary']) == case['binary_sha256']
    stamp = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')
    batch = ROOT/'build/ndrs-bench'/('wiki-milp1600-'+stamp)
    batch.mkdir(parents=True, exist_ok=False)
    shutil.copy2(ROOT/'scripts/fullgraph_12h.py', batch/'runner.py')
    shutil.copy2(Path(__file__), batch/'launcher.py')
    # Launcher imports these helpers when executed inside the DLC image.
    shutil.copy2(ROOT/'scripts/fullgraph_12h.py', batch/'fullgraph_12h.py')
    shutil.copy2(ROOT/'scripts/submit_ndrs_dlc.py', batch/'submit_ndrs_dlc.py')
    binary = batch/Path(case['binary']).name
    shutil.copy2(case['binary'], binary)
    case['binary'] = str(binary)
    gate = parent/'results/XBlock-ETH_MILP_parallel/result.json'
    save(batch/'manifest.json', dict(old, created_utc=stamp, cases=[case],
         datasets={case['dataset']: spec}, retry_of=str(parent),
         runner_sha256=digest(batch/'runner.py'), input_scope='Wikipedia full graph only',
         wait_for_result=str(gate),
         retry_reason='Gurobi MEM_LIMIT (17), no nonempty solution; increase memory to 1600 GiB',
         resource_note='16 CPU, GPU=0, 1600 GiB; 43200-second solve budget unchanged; wait for XBlock before opening WLS session'))
    print(batch, flush=True)


def submit(batch):
    batch = batch.resolve()
    if (batch/'jobs.json').exists():
        print((batch/'jobs.json').read_text()); return
    pending = batch/'submitting.json'
    if pending.exists():
        raise RuntimeError('Ambiguous prior submission; inspect DLC before retrying')
    manifest = json.loads((batch/'manifest.json').read_text())
    parent = Path(manifest['retry_of'])
    request = json.loads((parent/'MILP_sequential.request.json').read_text())
    request['DisplayName'] = 'ndrs-wiki-milp1600-'+batch.name[-6:]
    request['JobSpecs'][0]['ResourceConfig'] = {'CPU':'16', 'GPU':'0', 'Memory':'1600Gi'}
    # Includes up to 13h dependency wait, 12h solve and validation overhead.
    request['JobMaxRunningTimeMinutes'] = 1560
    request['UserCommand'] = shlex.join(['python3', str(batch/'launcher.py'), 'worker', str(batch)])
    save(pending, request)
    proc = subprocess.run([CLI, 'pai-dlc', 'CreateJob', '--region', REGION,
                           '--body', json.dumps(request)], capture_output=True, text=True, timeout=120)
    (batch/'submission.log').write_text(sanitized(proc.stdout+'\n'+proc.stderr))
    if proc.returncode:
        raise RuntimeError('Submission failed; inspect submission.log')
    jobs = [dict(key=KEY, keys=[KEY], job_id=json.loads(proc.stdout)['JobId'])]
    save(batch/'jobs.json', jobs)
    pending.rename(batch/'request.json')
    print(json.dumps(jobs), flush=True)


def worker(batch):
    batch = batch.resolve()
    manifest = json.loads((batch/'manifest.json').read_text())
    gate = Path(manifest['wait_for_result'])
    deadline = time.monotonic()+13*3600
    print('Waiting for existing XBlock MILP final result before using WLS', flush=True)
    while not gate.exists():
        if time.monotonic() > deadline:
            raise RuntimeError('Dependency did not finish; no solver launched')
        time.sleep(30)
    subprocess.run([sys.executable, str(batch/'runner.py'), 'worker', '--batch', str(batch),
                    '--keys', KEY], check=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('prepare', 'submit', 'worker'))
    parser.add_argument('path', type=Path)
    args = parser.parse_args()
    {'prepare': prepare, 'submit': submit, 'worker': worker}[args.action](args.path)
