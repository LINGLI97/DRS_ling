"""Resume two fixed CFD cohorts on CPU-only DLC; preserve original results."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import socket
import subprocess
from datetime import datetime, timezone

from simple_baselines_dlc import request, submit_once
from fullgraph_12h import save

ROOT = Path('/mnt/workspace/ling/DRS_ling')
BATCH = Path('/mnt/spark/ling/DRS_ling/ndrs-bench/cfd-injection-resume-20261113')
SOURCES = {'original': 'cfd_hnsn_injection_benchmark_20261103',
           'seed20261105': 'cfd_hnsn_injection_benchmark_seed20261105'}
RUNNER = ROOT / 'scripts/run_cfd_injection_benchmark.py'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(key):
    out = BATCH / key
    if (out / 'resume_manifest.json').exists():
        return
    source = ROOT / 'build' / SOURCES[key]
    protocol = json.loads((source / 'protocol.json').read_text())
    assert digest(RUNNER) == protocol['runner_sha256']
    dataset = Path(protocol['dataset'])
    cases = list(csv.DictReader((dataset / 'index.csv').open()))
    assert len(cases) == 1006
    retained = []
    missing = []
    out.mkdir(parents=True, exist_ok=True)
    for case in cases:
        case_id = case['case_id']
        for method in protocol['methods']:
            old = source / 'results' / case_id / method
            result = old / 'result.json'
            if result.exists():
                r = json.loads(result.read_text())
                assert r['status'] == 'completed'
                if method == 'MILP':
                    assert r['optimality_proved']
                dest = out / 'results' / case_id / method
                dest.parent.mkdir(parents=True, exist_ok=True)
                if not dest.exists():
                    dest.symlink_to(old, target_is_directory=True)
                retained.append(dict(case_id=case_id, method=method, sha256=digest(result)))
            else:
                assert method == 'MILP'
                missing.append(case_id)
    assert len(missing) == (143 if key == 'original' else 259)
    shutil.copy2(source / 'protocol.json', out / 'protocol.json')
    shutil.copy2(source / 'results.jsonl', out / 'results.jsonl')
    save(out / 'resume_manifest.json', dict(source=str(source), output=str(out),
        retained=retained, missing_milp=missing, cpu=16, memory_gib=32, gpu=0,
        per_case_limit_seconds=43200, runner_sha256=digest(RUNNER),
        created_utc=datetime.now(timezone.utc).isoformat(),
        note='Original partial directories are untouched. Completed results are read-only references; new results go to Spark NAS. DLC timings are from a different node than the original DSW runs.'))


def run(key):
    out = BATCH / key
    m = json.loads((out / 'resume_manifest.json').read_text())
    assert digest(RUNNER) == m['runner_sha256']
    save(out / 'resume_host.json', dict(host=socket.gethostname(),
        available_cpus=sorted(os.sched_getaffinity(0)),
        started_utc=datetime.now(timezone.utc).isoformat(), cpu_request=16, memory_gib=32))
    protocol = json.loads((out / 'protocol.json').read_text())
    with (out / 'resume_runner.log').open('a', buffering=1) as log:
        p = subprocess.run(['python3', str(RUNNER), '--dataset', protocol['dataset'],
                            '--output', str(out)], stdout=log, stderr=subprocess.STDOUT)
    save(out / 'resume_exit.json', dict(returncode=p.returncode, utc=datetime.now(timezone.utc).isoformat()))
    raise SystemExit(p.returncode)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['submit', 'run'])
    parser.add_argument('--key', choices=list(SOURCES))
    args = parser.parse_args()
    if args.action == 'run':
        run(args.key)
    else:
        for key in SOURCES:
            prepare(key)
            command = shlex.join(['python3', str(Path(__file__).resolve()), 'run', '--key', key])
            req = request('ndrs-cfd-milp-resume-' + key + '-20261113', command,
                          cpu=16, memory='32Gi')
            submit_once(BATCH, key, req)
