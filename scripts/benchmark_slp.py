"""CPU-only paired SLP benchmark. Run from any directory; Python stdlib only."""
import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import random
import statistics
import subprocess
import sys
import time


ROOT = Path(__file__).resolve().parents[1]


def read_solution(path):
    lines = path.read_text().splitlines()
    fields = dict(line.split(':', 1) for line in lines[:4])
    value = float(fields['ObjectiveValue'])
    nodes = sorted(tuple(map(int, line.split())) for line in lines[4:] if line.strip())
    if not math.isfinite(value) or len(nodes) != int(fields['NrNodes']):
        raise ValueError('Invalid solution')
    if fields['CompletedBeforeMaxTime'].strip() != '1':
        raise ValueError('Incomplete solution')
    signature = hashlib.sha256(repr(nodes).encode()).hexdigest()
    return value, float(fields['TimeElapsed']), signature


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--repeats', type=int, default=3)
    parser.add_argument('--timeout', type=int, default=90)
    parser.add_argument('--inputs', nargs='*')
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    bindir = args.out / 'bin'
    bindir.mkdir()
    # Build both on the worker with identical flags, without unrelated Gurobi code.
    for name in ('SLPNDRS', 'SLPNDRSParallel'):
        subprocess.run(['g++', '-std=c++17', '-O3', '-fopenmp', '-pthread',
                        '-fomit-frame-pointer', '-funroll-loops', '-msse3',
                        str(ROOT / 'src/mains' / (name + '.cpp')),
                        '-o', str(bindir / name)], check=True)
    inputs = [ROOT / p for p in args.inputs] if args.inputs else [
        ROOT / 'datasets/example/graph0000.txt',
        *[sorted((ROOT / 'datasets/datasets' / name / (name + '_sample')).glob('*'))[0]
          for name in ('AML', 'CFD', 'Patents', 'Wikipedia_Clickstream', 'XBlock-ETH', 'dblp')],
        ROOT / 'datasets/CFD/cfd_tripartite_pertx_ndrs_local.txt',
        ROOT / 'datasets/syn/varyV/graph_V0050000.txt',
    ]
    metadata = {'host': platform.node(), 'platform': platform.platform(),
                'affinity': sorted(os.sched_getaffinity(0)), 'gpu_requested': 0,
                'compiler': subprocess.check_output(['g++', '--version'], text=True),
                'sources': {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                            for p in (ROOT / 'src/mains').glob('SLPNDRS*.cpp')},
                'inputs': {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs}}
    (args.out / 'metadata.json').write_text(json.dumps(metadata, indent=2))
    variants = [('serial', 1)] + [('parallel', t) for t in (1, 2, 4, 8, 16)]
    rows = []
    fields = ['input', 'variant', 'threads', 'repeat', 'status', 'wall_s', 'algorithm_s',
              'objective', 'nodes_sha256', 'rss_kb', 'matches_serial']
    with (args.out / 'runs.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for index, path in enumerate(inputs):
            reference = None
            for repeat in range(args.repeats):
                order = variants.copy()
                if repeat:
                    random.Random(2026 + repeat).shuffle(order)
                for variant, threads in order:
                    prefix = args.out / f'{index}_{variant}_{threads}_{repeat}'
                    out = prefix.with_suffix('.txt')
                    memory = prefix.with_suffix('.rss')
                    env = dict(os.environ, CUDA_VISIBLE_DEVICES='', OMP_NUM_THREADS=str(threads),
                               OMP_DYNAMIC='FALSE', OMP_PROC_BIND='close', OMP_PLACES='cores',
                               OMP_WAIT_POLICY='PASSIVE')
                    exe = bindir / ('SLPNDRS' if variant == 'serial' else 'SLPNDRSParallel')
                    command = [sys.executable, str(ROOT / 'scripts/measure_cpu.py'),
                               str(memory), str(args.timeout), str(exe),
                               '-i', str(path), '-o', str(out), '-k', '5']
                    start = time.perf_counter()
                    with prefix.with_suffix('.log').open('w') as log:
                        proc = subprocess.run(command, env=env, stdout=log, stderr=subprocess.STDOUT)
                    row = dict(input=str(path.relative_to(ROOT)), variant=variant, threads=threads,
                               repeat=repeat, status=f'exit_{proc.returncode}',
                               wall_s=time.perf_counter() - start)
                    if memory.exists():
                        row['rss_kb'] = memory.read_text().strip().splitlines()[-1]
                    if proc.returncode == 0:
                        try:
                            value, elapsed, signature = read_solution(out)
                            if variant == 'serial' and reference is None:
                                reference = (value, signature)
                            match = reference is not None and signature == reference[1] and math.isclose(value, reference[0], rel_tol=1e-9, abs_tol=1e-9)
                            row.update(status='ok', objective=value, algorithm_s=elapsed,
                                       nodes_sha256=signature, matches_serial=match)
                            if reference is not None and not match:
                                raise RuntimeError(f'Solution mismatch: {prefix}')
                        except (ValueError, KeyError, FileNotFoundError) as exc:
                            row['status'] = 'invalid_output'
                    elif proc.returncode in (124, 137):
                        row['status'] = 'timeout'
                    writer.writerow(row)
                    stream.flush()
                    rows.append(row)
                    print(json.dumps(row), flush=True)
    summary = []
    for path in inputs:
        name = str(path.relative_to(ROOT))
        base = [r for r in rows if r['input'] == name and r['variant'] == 'serial' and r['status'] == 'ok']
        for variant, threads in variants:
            group = [r for r in rows if r['input'] == name and r['variant'] == variant and r['threads'] == threads and r['status'] == 'ok']
            if not group or not base:
                continue
            wall = statistics.median(r['wall_s'] for r in group)
            alg = statistics.median(r['algorithm_s'] for r in group)
            summary.append(dict(input=name, variant=variant, threads=threads, completed=len(group),
                                wall_s=wall, algorithm_s=alg,
                                wall_speedup=statistics.median(r['wall_s'] for r in base) / wall,
                                algorithm_speedup=statistics.median(r['algorithm_s'] for r in base) / alg if alg else None))
    (args.out / 'summary.json').write_text(json.dumps(summary, indent=2))
    (args.out / 'DONE').touch()


if __name__ == '__main__':
    main()
