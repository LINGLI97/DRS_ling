"""Fresh full-input DPA runs for application-case selection; no paper edits.

Outputs are candidates, never automatically accepted showcases. Every run uses
the cleaned input unchanged and preserves its full solver output and validation.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

from fullgraph_12h import validate

ROOT = Path(__file__).resolve().parents[1]
DATASETS = ('CFD', 'Patents', 'Wikipedia_Clickstream')


def sha256(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(8 * 1024**2), b''):
            h.update(chunk)
    return h.hexdigest()


def save(path, data):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(data, indent=2) + '\n')
    temporary.replace(path)


def run(dataset, root, timeout):
    out = root / dataset
    out.mkdir()
    graph = ROOT / 'datasets_preprocessed' / dataset / 'graph_ndrs_local.txt'
    binary = ROOT / 'build/bin/greedySinglePathsNDRSParallel.exe'
    manifest = json.loads((graph.parent / 'manifest.json').read_text())
    record = dict(dataset=dataset, status='checking_input', input=str(graph),
                  input_sha256=sha256(graph), binary=str(binary),
                  binary_sha256=sha256(binary), threads=16,
                  scope='Full cleaned graph; original edges and weights unchanged',
                  candidate_status='Not yet screened or accepted for the paper')
    assert record['input_sha256'] == manifest['graph_sha256']
    save(out / 'result.json', record)
    command = [str(binary), '-i', str(graph), '-o', str(out / 'solution.txt')]
    env = dict(os.environ, OMP_NUM_THREADS='16', OMP_DYNAMIC='FALSE',
               OMP_PROC_BIND='TRUE', OMP_PLACES='cores', NDRS_BENCH_PHASES='1')
    start = time.time()
    record.update(status='running', started_epoch=start, command=command,
                  timeout_seconds=timeout)
    save(out / 'result.json', record)
    print(f'{dataset}: fresh DPA run started', flush=True)
    try:
        with (out / 'run.log').open('x') as log:
            subprocess.run(command, cwd=out, env=env, stdout=log,
                           stderr=subprocess.STDOUT, timeout=timeout, check=True)
        record.update(status='validating', wall_seconds=time.time()-start)
        save(out / 'result.json', record)
        record['validation'] = validate(graph, out / 'solution.txt')
        assert record['validation']['validation_passed']
        lines = (out / 'solution.txt').read_text().splitlines()
        selected = sorted(tuple(map(int, line.split())) for line in lines[4:] if line.strip())
        record.update(status='completed', selected=selected,
                      solve_seconds=float(lines[1].split(':')[1]))
    except Exception as exc:
        record.update(status='failed', error=f'{type(exc).__name__}: {exc}')
    record['finished_epoch'] = time.time()
    save(out / 'result.json', record)
    print(f'{dataset}: {record["status"]}', flush=True)
    return record


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--timeout', type=int, default=1800)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    save(out / 'protocol.json', dict(datasets=DATASETS, threads_per_run=16,
         purpose='Fresh application showcase search, not runtime comparison',
         reuse_previous_solutions=False, alter_weights=False, alter_edges=False,
         next_step='Check complete paths, full neighborhoods, identities and meaning before plotting'))
    with ThreadPoolExecutor(max_workers=3) as executor:
        results = list(executor.map(lambda name: run(name, out, args.timeout), DATASETS))
    save(out / 'summary.json', results)
