"""Local RRP timing/solution regression; saves a new directory, never submits jobs."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import random
import statistics
import subprocess
import time
from fullgraph_12h import digest, validate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--reference-binary', type=Path, required=True)
    parser.add_argument('--graph', type=Path, action='append', required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--threads', type=int, nargs='+', default=[1, 2, 4, 8, 16])
    parser.add_argument('--repeats', type=int, default=3)
    args = parser.parse_args()
    assert args.repeats > 0 and all(p > 0 for p in args.threads)
    args.output_dir.mkdir(parents=True, exist_ok=False)
    # All configurations share one CPU allocation; native OpenMP chooses the
    # requested number of workers inside it. Idle workers sleep during repair.
    affinity = sorted(os.sched_getaffinity(0))[:max(args.threads)]
    os.sched_setaffinity(0, affinity)
    controls = dict(OMP_DYNAMIC='FALSE', OMP_PROC_BIND='close', OMP_PLACES='cores',
                    OMP_WAIT_POLICY='PASSIVE', NDRS_BENCH_PHASES='1')
    manifest = dict(created_utc=datetime.now(timezone.utc).isoformat(), host=platform.node(),
                    cpu_affinity=affinity, environment=controls, repeats=args.repeats,
                    threads=args.threads,
                    binary=dict(path=str(args.binary.resolve()), sha256=digest(args.binary)),
                    reference_binary=dict(path=str(args.reference_binary.resolve()), sha256=digest(args.reference_binary)),
                    graphs=[dict(path=str(g.resolve()), sha256=digest(g), bytes=g.stat().st_size) for g in args.graph],
                    timing='Executable TimeElapsed measures solve including algorithm preparation, excluding input parsing and output writing.',
                    interpretation='Local implementation regression only; not a replacement for historical paper experiment series.')
    (args.output_dir/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    records = []
    rng = random.Random(20261119)
    for graph_index, graph in enumerate(args.graph):
        dataset = graph.parent.name
        with graph.open() as source:
            seed = int(next(source)); layers = int(next(source))
            sizes = [int(next(source)) for _ in range(layers)]
            edges = int(next(source))
        reference_signature = None
        configurations = [('reference', 1, 0)] + [('parallel', p, r)
                          for r in range(args.repeats) for p in args.threads]
        tail = configurations[1:]
        rng.shuffle(tail)
        configurations[1:] = tail
        for variant, threads, repeat in configurations:
            key = f'{graph_index:02d}_{dataset}_{variant}_t{threads}_r{repeat}'
            output = args.output_dir/(key+'.txt')
            binary = args.reference_binary if variant == 'reference' else args.binary
            start = time.perf_counter()
            completed = subprocess.run([str(binary.resolve()), '-i', str(graph.resolve()), '-o', str(output.resolve())],
                                       env=dict(os.environ, **controls, OMP_NUM_THREADS=str(threads)),
                                       capture_output=True, check=True, timeout=600)
            wall = time.perf_counter()-start
            (args.output_dir/(key+'.log')).write_bytes(completed.stdout+completed.stderr)
            lines = output.read_text().splitlines()
            header = dict(line.split(':', 1) for line in lines[:4])
            signature = '\n'.join(lines[:1]+lines[2:])
            if variant == 'reference':
                reference_signature = signature
            assert signature == reference_signature, (dataset, variant, threads, 'serial solution changed')
            checked = validate(graph, output)
            assert checked['validation_passed'], (key, checked)
            phases = {}
            for line in completed.stderr.decode().splitlines():
                if line.startswith('NDRS_PHASE '):
                    _, phase, seconds, rss = line.split()
                    phases[phase] = dict(seconds=float(seconds), rss_bytes=int(rss))
            solve = float(header['TimeElapsed'])
            if 'query_start' in phases and 'query_end' in phases:
                solve = phases['query_end']['seconds']-phases['query_start']['seconds']
            record = dict(dataset=dataset, variant=variant, threads=threads, repeat=repeat,
                          nodes=sum(sizes), edges=edges, layers=layers, solve_seconds=solve,
                          wall_seconds=wall, phases=phases, validation=checked,
                          matches_prechange_serial=True, output=str(output))
            records.append(record)
            (args.output_dir/(key+'.json')).write_text(json.dumps(record, indent=2)+'\n')
            print(f'{key}: solve={solve:.6f}s; exact serial match; independent validation passed', flush=True)
    summary = []
    for graph in args.graph:
        dataset = graph.parent.name
        group = [r for r in records if r['dataset'] == dataset]
        serial = statistics.median(r['solve_seconds'] for r in group if r['variant'] == 'parallel' and r['threads'] == 1)
        for threads in args.threads:
            times = [r['solve_seconds'] for r in group if r['variant'] == 'parallel' and r['threads'] == threads]
            median = statistics.median(times)
            summary.append(dict(dataset=dataset, threads=threads, solve_seconds=times,
                                median_solve_seconds=median, speedup_vs_new_one_thread=serial/median))
    report = dict(passed=True, configurations=len(records), summary=summary, records=records)
    (args.output_dir/'summary.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == '__main__':
    main()
