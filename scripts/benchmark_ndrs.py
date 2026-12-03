"""Large NDRS CPU benchmark, one isolated DLC worker per dataset.

Success here means a well-formed completed output, not an optimality certificate.
Objective and node-set agreement with serial are recorded independently.
"""
import argparse
import csv
import fcntl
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

METHODS = ('CGPNDRS', 'greedyPeelingNDRS', 'greedySinglePathsNDRS',
           'dynSinglePathNDRS', 'SLPNDRS')


def digest(path):
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b''):
            result.update(block)
    return result.hexdigest()


def parse_result(path, require_complete=True, allow_empty=False):
    with path.open() as stream:
        header = [stream.readline().strip() for _ in range(4)]
        if any(':' not in line for line in header):
            raise ValueError('Truncated or missing result header')
        fields = dict(line.split(':', 1) for line in header)
        nodes = sorted(tuple(map(int, line.split())) for line in stream if line.strip())
    value, seconds = float(fields['ObjectiveValue']), float(fields['TimeElapsed'])
    if not math.isfinite(value) or not math.isfinite(seconds) or seconds < 0:
        raise ValueError('Non-finite objective or invalid timing')
    if len(nodes) != int(fields['NrNodes']) or len(set(nodes)) != len(nodes):
        raise ValueError('Invalid node count / duplicate nodes')
    if (not nodes and not allow_empty) or any(len(node) != 2 or min(node) < 0 for node in nodes):
        raise ValueError('Empty or malformed selection')
    if require_complete and int(fields['CompletedBeforeMaxTime']) != 1:
        raise ValueError('Incomplete result')
    return dict(objective=value, algorithm_s=seconds, nodes=len(nodes),
                nodes_sha256=hashlib.sha256(repr(nodes).encode()).hexdigest())


def classify_result(code, log, output, solver=False):
    """Distinguish budget exhaustion from malformed output; keep solver incumbents."""
    result = {}
    if solver and output.exists():
        try:
            result.update(parse_result(output, require_complete=False, allow_empty=True))
        except (OSError, ValueError, KeyError, StopIteration):
            pass
    if code == 124:
        status = 'wall_timeout'
    elif solver and ('token.gurobi.com' in log or 'No Gurobi license' in log) and code:
        status = 'license_service_error'
    elif 'bad_alloc' in log:
        status = 'memory_allocation_failure'
    elif code:
        status = 'process_error'
    elif solver and ('Time limit reached' in log or 'Memory limit reached' in log):
        limit = 'solver_time_limit' if 'Time limit reached' in log else 'solver_memory_limit'
        status = limit + ('_with_solution' if result.get('nodes', 0) > 0 else '_no_nonempty_solution')
    elif 'Error code =' in log or 'No Gurobi license' in log:
        status = 'solver_error'
    elif 'No solution found' in log:
        status = 'no_solution'
    else:
        try:
            result.update(parse_result(output))
            status = 'ok'
        except (OSError, ValueError, KeyError, StopIteration) as exc:
            result['detail'] = str(exc)
            status = 'invalid_output'
    result['status'] = status
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--batch', required=True, type=Path)
    parser.add_argument('--dataset', required=True)
    args = parser.parse_args()
    batch = args.batch.resolve()
    manifest = json.loads((batch / 'manifest.json').read_text())
    spec = manifest['datasets'][args.dataset]
    out = batch / 'results' / args.dataset
    out.mkdir(parents=True, exist_ok=False)
    # Copies are frozen when submitting, so workers never race over live build files.
    source = batch / 'source'
    work = out / 'work'
    (work / 'output/logs').mkdir(parents=True)
    sdk = Path(manifest['sdk'])
    env = dict(os.environ, CUDA_VISIBLE_DEVICES='', OMP_DYNAMIC='FALSE',
               OMP_PROC_BIND='close', OMP_PLACES='cores', OMP_WAIT_POLICY='PASSIVE',
               LD_LIBRARY_PATH=str(sdk / 'lib') + ':' + os.environ.get('LD_LIBRARY_PATH', ''),
               GRB_LICENSE_FILE=manifest['license'])
    binaries = out / 'bin'
    binaries.mkdir()
    objects = out / 'obj'
    objects.mkdir()
    selected = {r['method'] for r in spec.get('retry_runs', [])}
    names = ([m + suffix for m in METHODS for suffix in ('', 'Parallel')] + ['altGurobiNDRS'])
    if selected:
        names = [n for n in names if n.removesuffix('Parallel') in selected]
    flags = ['-std=c++17', '-O3', '-pthread', '-fopenmp', '-fomit-frame-pointer', '-funroll-loops', '-msse3']
    with (out / 'build.log').open('w') as log:
        for cpp in sorted((source / 'src').glob('*.cpp')):
            subprocess.run(['g++', *flags, '-I' + str(sdk / 'include'), '-c', str(cpp),
                            '-o', str(objects / (cpp.stem + '.o'))], check=True, stdout=log, stderr=log)
        for name in names:
            subprocess.run(['g++', *flags, '-I' + str(sdk / 'include'), str(source / 'src/mains' / (name + '.cpp')),
                            *map(str, sorted(objects.glob('*.o'))), '-L' + str(sdk / 'lib'),
                            '-Wl,-rpath,' + str(sdk / 'lib'), '-lgurobi_c++', '-lgurobi130',
                            '-o', str(binaries / name)], check=True, stdout=log, stderr=log)
    # The native solver limit is also set in the isolated snapshot at submission.
    soft_memory_gb = int((spec['memory_gib'] - 32) * 0.85 * 1024 ** 3 / 1e9)
    (work / 'gurobi.env').write_text(f'Threads 16\nSoftMemLimit {soft_memory_gb}\n')
    graph = Path(spec['path'])
    meta = dict(dataset=spec, input_sha256=digest(graph), host=platform.node(),
                platform=platform.platform(), cpuinfo=Path('/proc/cpuinfo').read_text(),
                affinity=sorted(os.sched_getaffinity(0)), gpu_requested=0,
                compiler=subprocess.check_output(['g++', '--version'], text=True),
                source_sha256={str(p.relative_to(source)): digest(p)
                               for root in ('src', 'include', 'scripts') for p in (source / root).rglob('*') if p.is_file()},
                cpu_limit=16, memory_gib=spec['memory_gib'])
    (out / 'metadata.json').write_text(json.dumps(meta, indent=2))
    fields = ['dataset', 'method', 'variant', 'threads', 'repeat', 'status', 'returncode',
              'wall_s', 'algorithm_s', 'rss_kb', 'objective', 'nodes', 'nodes_sha256',
              'objective_matches_serial', 'nodes_match_serial', 'detail', 'parent_reference', 'last_phase']
    rows, references, failed = [], {}, {}
    if manifest.get('parent_batch'):
        with (Path(manifest['parent_batch']) / 'results' / spec['parent_dataset'] / 'runs.csv').open() as stream:
            for old in csv.DictReader(stream):
                if old['variant'] == 'serial' and old['status'] == 'ok':
                    references.setdefault(old['method'], dict(objective=float(old['objective']), nodes_sha256=old['nodes_sha256'], parent=True))
    requested = {(r['method'], r['variant'], int(r['threads']), int(r['repeat'])) for r in spec.get('retry_runs', [])}
    variants = [(m, 'serial', 1) for m in METHODS]
    variants += [(m, 'parallel', t) for m in METHODS for t in (1, 2, 4, 8, 16)]
    with (out / 'runs.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        def save(row):
            writer.writerow(row)
            stream.flush()
            rows.append(row)
            print(json.dumps(row), flush=True)

        for repeat in range(manifest['repeats']):
            order = variants.copy()
            if repeat:
                random.Random(20261005 + repeat).shuffle(order)
            # Solver jobs across datasets may need separate WLS sessions; log failures explicitly.
            if repeat == manifest['repeats'] - 1:
                order.append(('altGurobiNDRS', 'solver', 16))
            for method, variant, threads in order:
                if requested and (method, variant, threads, repeat) not in requested:
                    continue
                row = dict(dataset=args.dataset, method=method, variant=variant, threads=threads, repeat=repeat)
                key = (method, variant, threads)
                if key in failed:
                    row.update(status='skipped_after_failure', detail=failed[key])
                    save(row)
                    continue
                prefix = out / f'{method}_{variant}_{threads}_{repeat}'
                output = prefix.with_suffix('.txt')
                memory = prefix.with_suffix('.rss')
                exe = binaries / (method + ('Parallel' if variant == 'parallel' else ''))
                run_env = dict(env, OMP_NUM_THREADS=str(threads),
                               BENCH_MEMORY_GIB=str(spec['memory_gib'] - 16))
                limit = manifest['solver_wall_limit_s'] if variant == 'solver' else manifest['timeout_s']
                command = [sys.executable, str(source / 'scripts/measure_cpu.py'), str(memory), str(limit),
                           str(exe), '-i', str(graph), '-o', str(output)]
                if method == 'SLPNDRS':
                    command += ['-k', '5']
                start = time.perf_counter()
                (out / 'current.json').write_text(json.dumps(dict(**row, state='waiting' if variant == 'solver' else 'running', limit_s=limit)))
                with (batch / 'solver.lock').open('a') as lock:
                    if variant == 'solver':
                        print('Waiting for shared Gurobi license slot', flush=True)
                        fcntl.flock(lock, fcntl.LOCK_EX)
                    # License wait is excluded from the measured wall time.
                    start = time.perf_counter()
                    (out / 'current.json').write_text(json.dumps(dict(**row, state='running', started_unix=time.time(), limit_s=limit)))
                    with prefix.with_suffix('.log').open('w') as log:
                        proc = subprocess.run(command, cwd=work, env=run_env, stdout=log, stderr=subprocess.STDOUT)
                row.update(returncode=proc.returncode, wall_s=time.perf_counter() - start)
                if memory.exists():
                    row['rss_kb'] = memory.read_text().strip()
                log_text = prefix.with_suffix('.log').read_text(errors='replace')
                row.update(classify_result(proc.returncode, log_text, output, solver=variant == 'solver'))
                phases = [line for line in log_text.splitlines() if line.startswith('BENCH_PHASE ')]
                if phases:
                    row['last_phase'] = phases[-1]
                if row['status'] == 'ok':
                    if variant == 'serial':
                        references[method] = row.copy()
                    ref = references.get(method)
                    if ref is not None:
                        row['objective_matches_serial'] = math.isclose(row['objective'], ref['objective'], rel_tol=1e-5, abs_tol=1e-6)
                        row['nodes_match_serial'] = row['nodes_sha256'] == ref['nodes_sha256']
                        row['parent_reference'] = bool(ref.get('parent', False))
                if row['status'] != 'ok':
                    failed[key] = row['status']
                save(row)
    summary = []
    for method, variant, threads in variants:
        group = [r for r in rows if (r['method'], r['variant'], r['threads']) == (method, variant, threads) and r['status'] == 'ok']
        base = [r for r in rows if r['method'] == method and r['variant'] == 'serial' and r['status'] == 'ok']
        if not group:
            continue
        record = dict(method=method, variant=variant, threads=threads, completed=len(group),
                      wall_s=statistics.median(r['wall_s'] for r in group),
                      algorithm_s=statistics.median(r['algorithm_s'] for r in group),
                      max_rss_kb=max(int(r['rss_kb']) for r in group),
                      objective_consistent=all(r.get('objective_matches_serial') is True for r in group) if base else None)
        if base:
            record['wall_speedup'] = statistics.median(r['wall_s'] for r in base) / record['wall_s']
            record['algorithm_speedup'] = statistics.median(r['algorithm_s'] for r in base) / record['algorithm_s'] if record['algorithm_s'] else None
        summary.append(record)
    (out / 'summary.json').write_text(json.dumps(summary, indent=2))
    (out / 'current.json').write_text(json.dumps({'state': 'finished'}))
    (out / 'DONE').touch()


if __name__ == '__main__':
    main()
