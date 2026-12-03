"""Fixed-grid synthetic recovery benchmark; all outputs and failures retained."""
import argparse
import contextlib
import csv
import hashlib
import inspect
import json
import math
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
import sys
import time

from benchmark_flowscope_cfd import evaluate, read_graph
from fullgraph_12h import sanitized, validate

ROOT = Path(__file__).resolve().parents[1]
METHODS = {'DPA': 'greedySinglePathsNDRSParallel.exe',
           'SLP': 'SLPNDRSParallel.exe', 'CGP': 'CGPNDRSParallel.exe',
           'CGP-': 'greedyPeelingNDRSParallel.exe', 'MILP': 'altGurobiNDRS.exe'}


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def save(p, data):
    temp = p.with_suffix(p.suffix + '.tmp')
    temp.write_text(json.dumps(data, indent=2, allow_nan=False) + '\n')
    temp.replace(p)


def recovery(predicted, truth):
    tp = len(predicted & truth)
    precision = tp / len(predicted) if predicted else 0.0
    recall = tp / len(truth)
    return dict(predicted=len(predicted), truth=len(truth), tp=tp,
                precision=precision, recall=recall,
                f1=2*precision*recall/(precision+recall) if precision+recall else 0.0,
                exact_match=predicted == truth)


def fs_worker(case, output, code, alpha):
    sys.path.insert(0, str(code))
    import greedy
    source = inspect.getsource(greedy.fastGreedyDecreasing)
    assert source.count('    alpha = 4\n') == 1
    source = source.replace('    alpha = 4\n', f'    alpha = {alpha!r}\n')
    exec(compile(source, '<FlowScope-fixed-alpha>', 'exec'), greedy.__dict__)
    with (output / 'worker.log').open('w') as log, contextlib.redirect_stdout(log):
        matrices = greedy.readData(str(case) + '/')
        t = time.perf_counter()
        picked, score = greedy.fastGreedyDecreasing(*matrices)
        seconds = time.perf_counter() - t
    selected = {(l, int(v)) for l, layer in enumerate(picked) for v in layer}
    incoming = {v: 0.0 for v in picked[1]}
    outgoing = incoming.copy()
    for layer in [0, 1]:
        with (case / f'fs{layer+1}.csv').open() as f:
            for u, v, value in csv.reader(f):
                u, v = int(u), int(v)
                if (layer, u) in selected and (layer+1, v) in selected:
                    if layer == 0:
                        incoming[v] += float(value)
                    else:
                        outgoing[u] += float(value)
    recomputed = sum(min(incoming[v], outgoing[v])-alpha*abs(incoming[v]-outgoing[v])
                     for v in picked[1]) / len(selected) if selected else 0.0
    save(output / 'flow_result.json', dict(selected=sorted(selected), solve_seconds=seconds,
        native_score=float(score), native_recomputed=recomputed,
        native_score_matches=math.isclose(float(score), recomputed, rel_tol=1e-6, abs_tol=1e-6)))


def run_one(case, output, method, protocol, env):
    output.mkdir(parents=True, exist_ok=False)
    if method == 'MILP':
        (output / 'gurobi.env').write_text('Threads 16\nTimeLimit 43200\n')
    started = time.time()
    graph = case / 'graph_ndrs_local.txt'
    manifest = json.loads((case / 'manifest.json').read_text())
    assert sha(graph) == manifest['graph_sha256']
    if method == 'FL':
        for i in [1, 2]:
            assert sha(case / f'fs{i}.csv') == manifest['weighted_input_sha256'][i-1]
        command = [sys.executable, str(Path(__file__).resolve()), '--fs-worker',
                   '--dataset', str(case), '--output', str(output),
                   '--flow-code', protocol['frozen_flow_code'], '--alpha', str(protocol['alpha'])]
    else:
        binary = Path(protocol['frozen_bin']) / METHODS[method]
        assert sha(binary) == protocol['binary_sha256'][method]
        command = [str(binary), '-i', str(graph), '-o', str(output / 'solution.txt')]
    try:
        proc = subprocess.run(command, cwd=output, env=env, capture_output=True,
                              text=True, timeout=protocol['timeout_seconds'])
        log = sanitized(proc.stdout + proc.stderr)
        (output / 'process.log').write_text(log)
        if proc.returncode:
            raise RuntimeError(f'exit code {proc.returncode}; see process.log')
        wall = time.time() - started
        extras = {}
        if method == 'FL':
            flow = json.loads((output / 'flow_result.json').read_text())
            selected = set(map(tuple, flow.pop('selected')))
            solve_seconds = flow.pop('solve_seconds')
            extras.update(flow)
        else:
            check = validate(graph, output / 'solution.txt')
            assert check['validation_passed'], check
            selected = {tuple(map(int, s.split())) for s in
                        (output / 'solution.txt').read_text().splitlines()[4:] if s.strip()}
            phases = {m[1]: float(m[2]) for m in re.finditer(
                r'NDRS_PHASE (\w+) ([\d.e+-]+)', log)}
            solve_seconds = phases.get('query_end', math.nan) - phases.get('query_start', math.nan)
            if not math.isfinite(solve_seconds):
                solve_seconds = None
            if method == 'MILP':
                status = re.search(r'NDRS_SOLVER_STATUS=(\d+) SOLUTIONS=(\d+)', log)
                extras['solver_status'] = int(status[1]) if status else None
                extras['optimality_proved'] = bool(status and int(status[1]) == 2)
        sizes, weights, edges = read_graph(graph)
        assert all(0 <= l < 3 and 0 <= v < sizes[l] for l, v in selected)
        ndrs, _ = evaluate(selected, weights, edges)
        if method != 'FL':
            assert ndrs['ndrs_feasible']
        truth = json.loads((case / 'labels.json').read_text())
        chosen_edges = {(l, u, v) for l, u, v in edges
                        if (l, u) in selected and (l+1, v) in selected}
        record = dict(status='completed', method=method, case_id=manifest['case_id'],
            group=manifest['group'], wall_seconds=wall, solve_seconds=solve_seconds,
            ndrs=ndrs, middle=recovery({v for l, v in selected if l == 1},
                                      {v for l, v in truth['intermediary_nodes']}),
            nodes=recovery(selected, set(map(tuple, truth['injected_nodes']))),
            edges=recovery(chosen_edges, set(map(tuple, truth['injected_edges']))),
            selected=sorted(selected), graph_sha256=manifest['graph_sha256'], **extras)
    except subprocess.TimeoutExpired as exc:
        text = (exc.stdout or b'') + (exc.stderr or b'')
        if isinstance(text, bytes):
            text = text.decode(errors='replace')
        (output / 'process.log').write_text(sanitized(text))
        record = dict(status='timeout', method=method, case_id=manifest['case_id'],
                      group=manifest['group'], wall_seconds=time.time()-started)
    except Exception as exc:
        record = dict(status='failed', method=method, case_id=manifest['case_id'],
                      group=manifest['group'], error=str(exc), wall_seconds=time.time()-started)
    save(output / 'result.json', record)
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--flow-code', type=Path, default=ROOT / 'build/flowscope_cfd_20261103/FlowScope-AMC-py3')
    parser.add_argument('--alpha', type=float, default=0.1)
    parser.add_argument('--fs-worker', action='store_true')
    args = parser.parse_args()
    if args.fs_worker:
        fs_worker(args.dataset, args.output, args.flow_code, args.alpha)
        return
    import fcntl
    args.output.mkdir(parents=True, exist_ok=True)
    root, dataset = args.output.resolve(), args.dataset.resolve()
    lock = (root / 'runner.lock').open('w')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    cpus = sorted(os.sched_getaffinity(0))[:16]
    assert len(cpus) == 16
    os.sched_setaffinity(0, cpus)
    protocol_path = root / 'protocol.json'
    if protocol_path.exists():
        protocol = json.loads(protocol_path.read_text())
        assert protocol['dataset'] == str(dataset) and protocol['alpha'] == args.alpha
        assert protocol['runner_sha256'] == sha(Path(__file__))
    else:
        assert json.loads((dataset / 'validation.json').read_text())['passed']
        binaries = root / 'bin'
        binaries.mkdir()
        for binary in METHODS.values():
            shutil.copy2(ROOT / 'build/bin' / binary, binaries / binary)
        code = root / 'FlowScope-AMC-py3'
        shutil.copytree(args.flow_code, code, ignore=shutil.ignore_patterns('__pycache__'))
        protocol = dict(dataset=str(dataset), dataset_protocol_sha256=sha(dataset/'protocol.json'),
            index_sha256=sha(dataset/'index.csv'), runner_sha256=sha(Path(__file__)),
            frozen_bin=str(binaries), frozen_flow_code=str(code),
            binary_sha256={m:sha(binaries/b) for m,b in METHODS.items()},
            flow_code_sha256={str(p.relative_to(code)):sha(p) for p in code.rglob('*.py')},
            alpha=args.alpha, threads=16, cpus=cpus, timeout_seconds=43200,
            methods=['DPA','SLP','CGP','CGP-','FL','MILP'],
            primary_metric='macro mean intermediary-account recovery F1 and exact intermediary-set match rate',
            secondary_metrics='intermediary precision/recall, raw selected-node and induced-edge recovery; no postprocessing',
            label_semantics='synthetic injection membership only; original CFD accounts are unlabelled background, not confirmed non-fraud',
            failures='retain all failures/timeouts; include them as zero recovery in all-case aggregate, also report completed-case statistics',
            ordering='fixed shuffled case order (seed 20261104); four heuristics and FL for every case, then all MILP cases',
            scope='1006 fixed cases; no label-based resampling or best-parameter selection',
            timing='same host, sequential methods, 16 CPU affinity; native FlowScope is not rewritten into a parallel algorithm',
            detection_note='middle-account match does not imply full transaction-pattern recovery; report both')
        save(protocol_path, protocol)
    assert sha(dataset/'index.csv') == protocol['index_sha256']
    assert sha(dataset/'protocol.json') == protocol['dataset_protocol_sha256']
    (root / 'gurobi.env').write_text('Threads 16\nTimeLimit 43200\n')
    env = dict(os.environ, CUDA_VISIBLE_DEVICES='', OMP_NUM_THREADS='16', OMP_DYNAMIC='FALSE',
               OMP_PROC_BIND='TRUE', OMP_PLACES='cores', OPENBLAS_NUM_THREADS='16',
               NDRS_BENCH_PHASES='1', NDRS_SOLVER_TIME_LIMIT='43200',
               NDRS_BENCH_WALL_SECONDS='43200', NDRS_GUROBI_LOG='1',
               GRB_LICENSE_FILE=str(ROOT/'gurobi.lic'),
               LD_LIBRARY_PATH=str(ROOT/'.deps/gurobi1303/linux64/lib')+':'+os.environ.get('LD_LIBRARY_PATH',''))
    with (dataset/'index.csv').open() as f:
        cases = list(csv.DictReader(f))
    random.Random(20261104).shuffle(cases)
    queue = [(r, m) for r in cases for m in ['DPA','SLP','CGP','CGP-','FL']]
    queue += [(r,'MILP') for r in cases]
    consecutive_failures = 0
    for position, (row, method) in enumerate(queue):
        output = root/'results'/row['case_id']/method
        if (output/'result.json').exists():
            continue
        if output.exists():
            raise RuntimeError(f'Unfinished output exists: {output}; inspect process state before recovery')
        save(root/'progress.json', dict(status='running', pid=os.getpid(), position=position,
            total=len(queue), current_case=row['case_id'], current_method=method, started_at=time.time()))
        output.parent.mkdir(parents=True, exist_ok=True)
        record = run_one(dataset/row['path'], output, method, protocol, env)
        with (root/'results.jsonl').open('a') as f:
            f.write(json.dumps({k:v for k,v in record.items() if k != 'selected'})+'\n')
        print(position+1, '/', len(queue), row['case_id'], method,
              record['status'], record.get('middle',{}), flush=True)
        consecutive_failures = consecutive_failures+1 if record['status']=='failed' else 0
        if consecutive_failures >= 3:
            raise RuntimeError('Three consecutive failures; inspect logs before continuing')
    save(root/'progress.json', dict(status='completed', total=len(queue), finished_at=time.time()))


if __name__ == '__main__':
    main()
