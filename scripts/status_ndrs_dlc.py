"""Inspect all jobs in a batch and count persisted results (read-only)."""
import argparse
import collections
import csv
import json
from pathlib import Path
import subprocess
from concurrent.futures import ThreadPoolExecutor

parser = argparse.ArgumentParser()
parser.add_argument('batch', type=Path)
args = parser.parse_args()
jobs = json.loads((args.batch / 'jobs.json').read_text())


def inspect(job):
    proc = subprocess.run(['/etc/dsw/runtime/export_bin/aliyun', 'pai-dlc', 'GetJob',
                           '--region', 'cn-wulanchabu', '--JobId', job['job_id']],
                          capture_output=True, text=True)
    status = json.loads(proc.stdout).get('Status') if proc.returncode == 0 else 'query_error'
    path = args.batch / 'results' / job['dataset'] / 'runs.csv'
    with path.open() if path.exists() else open('/dev/null') as stream:
        rows = list(csv.DictReader(stream))
    counts = dict(collections.Counter(r.get('status') for r in rows))
    mismatches = sum(r.get('objective_matches_serial') == 'False' for r in rows)
    return dict(**job, status=status, completed_rows=len(rows), outcomes=counts,
                objective_mismatches=mismatches)


with ThreadPoolExecutor(max_workers=4) as pool:
    for item in pool.map(inspect, jobs):
        print(json.dumps(item), flush=True)
