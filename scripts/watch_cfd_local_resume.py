"""Wait for a local continuation, then retry transient WLS TLS failures twice.

Failed attempts are archived, never discarded. Other errors are not retried.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
from datetime import datetime, timezone
from resume_cfd_injections_dlc import BATCH, RUNNER
from fullgraph_12h import save


def main(key):
    root = BATCH / key
    launch = json.loads((root / 'local_launch.json').read_text())
    os.sched_setaffinity(0, launch['cpu_affinity'])
    pid = launch['pid']
    # Never overlap with the original runner or archive its active output.
    while Path(f'/proc/{pid}').exists():
        time.sleep(30)
    for attempt in range(1, 3):
        records = [json.loads(s) for s in (root / 'results.jsonl').read_text().splitlines() if s]
        retry = []
        for r in records:
            if r['method'] != 'MILP' or r['status'] != 'failed':
                continue
            folder = root / 'results' / r['case_id'] / 'MILP'
            log = (folder / 'process.log').read_text()
            if "certificate subject name" in log and 'token.gurobi.com' in log:
                assert not folder.is_symlink()
                retry.append(r['case_id'])
        if not retry:
            break
        archive = root / ('tls_failed_attempts_' + str(attempt))
        archive.mkdir(exist_ok=False)
        shutil.copy2(root / 'results.jsonl', archive / 'results_before_retry.jsonl')
        for case in retry:
            (root / 'results' / case / 'MILP').rename(archive / case)
        retained = [r for r in records if not (r['method'] == 'MILP' and r['case_id'] in retry)]
        temp = root / 'results.jsonl.retry.tmp'
        temp.write_text(''.join(json.dumps(r) + '\n' for r in retained))
        temp.replace(root / 'results.jsonl')
        protocol = json.loads((root / 'protocol.json').read_text())
        save(root / 'local_retry_status.json', dict(attempt=attempt, cases=retry, state='retrying'))
        with (root / 'local_runner.log').open('ab', buffering=0) as log:
            subprocess.run(['python3', '-u', str(RUNNER), '--dataset', protocol['dataset'],
                            '--output', str(root)], stdout=log, stderr=subprocess.STDOUT)
    records = [json.loads(s) for s in (root / 'results.jsonl').read_text().splitlines() if s]
    milp = [r for r in records if r['method'] == 'MILP']
    save(root / 'local_completion.json', dict(milp_recorded=len(milp),
        milp_completed=sum(r['status'] == 'completed' for r in milp),
        milp_proven=sum(bool(r.get('optimality_proved')) for r in milp),
        utc=datetime.now(timezone.utc).isoformat()))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('key', choices=['original', 'seed20261105'])
    main(p.parse_args().key)
