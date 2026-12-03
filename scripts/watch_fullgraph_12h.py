"""Persist changes in a long-running DLC batch without touching any worker job."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import signal
import subprocess
import time

from submit_ndrs_dlc import CLI, REGION


def save(path, value):
    tmp = path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n')
    tmp.replace(path)


def inspect(batch):
    jobs = json.loads((batch/'jobs.json').read_text())
    report = []
    for job in jobs:
        try:
            result = subprocess.run([CLI, 'pai-dlc', 'GetJob', '--region', REGION,
                                     '--JobId', job['job_id']], capture_output=True,
                                    text=True, timeout=30)
            state = json.loads(result.stdout).get('Status') if result.returncode == 0 else 'query_error'
        except (subprocess.TimeoutExpired, json.JSONDecodeError):
            state = 'query_error'
        report.append(dict(key=job['key'], job_id=job['job_id'], status=state))
    results = {}
    for case in json.loads((batch/'manifest.json').read_text())['cases']:
        key = case['key']; path = batch/'results'/key/'result.json'
        results[key] = json.loads(path.read_text())['status'] if path.exists() else 'pending'
    return dict(at_utc=datetime.now(timezone.utc).isoformat(),
                job_statuses=dict(Counter(x['status'] for x in report)),
                case_statuses=dict(Counter(results.values())),
                jobs=report, cases=results)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('batch', type=Path)
    p.add_argument('--interval', type=int, default=900)
    a = p.parse_args()
    assert a.interval >= 60
    batch = a.batch.resolve(); stop = False

    def handle(_signum, _frame):
        nonlocal stop
        stop = True

    signal.signal(signal.SIGTERM, handle)
    signal.signal(signal.SIGINT, handle)
    previous = None
    while not stop:
        snap = inspect(batch)
        save(batch/'watch_status.json', snap)
        counts = (snap['job_statuses'], snap['case_statuses'])
        if counts != previous:
            with (batch/'watch_events.jsonl').open('a') as out:
                out.write(json.dumps(dict(at_utc=snap['at_utc'],
                                          job_statuses=snap['job_statuses'],
                                          case_statuses=snap['case_statuses']), ensure_ascii=False)+'\n')
            print(json.dumps(dict(at_utc=snap['at_utc'],
                                  job_statuses=snap['job_statuses'],
                                  case_statuses=snap['case_statuses'])), flush=True)
            previous = counts
        terminal = {'Succeeded', 'Failed', 'Stopped', 'Cancelled'}
        if len(snap['jobs']) == 49 and all(j['status'] in terminal for j in snap['jobs']):
            print('All DLC jobs are terminal; inspect case files for final accounting.', flush=True)
            break
        for _ in range(a.interval):
            if stop: break
            time.sleep(1)


if __name__ == '__main__': main()
