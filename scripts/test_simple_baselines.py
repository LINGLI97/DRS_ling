"""Independent exhaustive-path/prefix oracles and thread determinism checks."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import random
import subprocess
import tempfile
from fullgraph_12h import ROOT, validate


def complete_paths(sizes, edges):
    """Enumerate paths independently of either solver's reachability repair."""
    successors = {(l, v): [] for l, size in enumerate(sizes) for v in range(size)}
    for l, u, v in sorted(edges):
        successors[l, u].append((l+1, v))
    paths = []

    def visit(path):
        if path[-1][0] == len(sizes)-1:
            paths.append(set(path))
        else:
            for v in successors[path[-1]]:
                visit(path+[v])

    for v in range(sizes[0]):
        visit([(0, v)])
    return paths


def oracle(sizes, weights, edges, methods):
    vertices = list(weights)
    paths = complete_paths(sizes, edges)
    assert paths
    neighbors = {v: set() for v in vertices}
    for l, u, v in edges:
        neighbors[l, u].add((l+1, v))
        neighbors[l+1, v].add((l, u))

    def score(chosen):
        neighborhood = set().union(*(neighbors[v] for v in chosen)) if chosen else set()
        return sum(weights[v] for v in sorted(chosen))/len(neighborhood) if chosen else -1

    expected = {}
    if 'BSP' in methods:
        expected['BSP'] = (max(map(score, paths)), paths)
    for method in set(methods) & {'WRP', 'RRP'}:
        priority = {v: (weights[v] if method == 'WRP' else
                        weights[v]/len(neighbors[v]) if neighbors[v] else 0) for v in vertices}
        order = sorted(vertices, key=lambda v: (-priority[v], v))
        prefix = set()
        best, best_set = -1, None
        for v in order:
            prefix.add(v)
            feasible_paths = [p for p in paths if p <= prefix]
            chosen = set().union(*feasible_paths) if feasible_paths else set()
            value = score(chosen)
            if value > best:
                best, best_set = value, chosen
        expected[method] = (best, best_set)
    return expected, score


def cases(trials):
    rng = random.Random(20261104)
    for trial in range(trials):
        k = rng.randint(2, 5)
        sizes = [rng.randint(1, 4) for _ in range(k)]
        # Dyadic fractions are exact in the input float and in these small sums.
        divisor = 8 if trial % 3 == 0 else 1
        weights = {(l, v): (0 if trial % 5 == 0 else rng.randint(0, 40)/divisor)
                   for l in range(k) for v in range(sizes[l])}
        edges = {(l, u, v) for l in range(k-1) for u in range(sizes[l])
                 for v in range(sizes[l+1]) if (u == v == 0) or rng.random() < .3}
        yield f'random_{trial:03d}', sizes, weights, edges
    # Boundary sizes cover unequal blocks and unpaired merge runs. Only four
    # paths survive the dead ends, keeping exhaustive per-prefix repair cheap.
    for n in [2047, 2048, 2049, 4095, 4096, 4097, 8193, 32769]:
        sizes = [n//3, n//3, n-2*(n//3)]
        weights = {(l, v): rng.randint(0, 64)/4 for l in range(3) for v in range(sizes[l])}
        edges = {(0, v, v) for v in range(sizes[0])} | {(1, v, v) for v in range(4)}
        yield f'sort_boundary_{n}', sizes, weights, edges
    for name, weight in [('zero_plateau', 0), ('equal_ratio_plateau', 1)]:
        sizes = [3, 3]
        weights = {(l, v): weight for l in range(2) for v in range(3)}
        yield name, sizes, weights, {(0, v, v) for v in range(3)}


def run(binary, graph, output, threads):
    completed = subprocess.run([str(binary), '-i', str(graph), '-o', str(output)],
                               env=dict(os.environ, OMP_NUM_THREADS=str(threads), OMP_DYNAMIC='FALSE'),
                               capture_output=True, timeout=60)
    if completed.returncode:
        raise RuntimeError(f'{binary} failed with {threads} threads (exit {completed.returncode}):\n'
                           +completed.stderr.decode(errors='replace'))
    lines = output.read_text().splitlines()
    # Runtime is the only intentionally variable output field.
    signature = '\n'.join(lines[:1]+lines[2:])
    chosen = {tuple(map(int, line.split())) for line in lines[4:] if line.strip()}
    return signature, chosen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--methods', nargs='+', choices=['BSP', 'WRP', 'RRP'], default=['BSP', 'WRP', 'RRP'])
    parser.add_argument('--threads', nargs='+', type=int, default=[1, 2, 4, 8, 16])
    parser.add_argument('--binary-dir', type=Path, default=ROOT/'build/bin')
    parser.add_argument('--reference-binary', type=Path, help='Frozen pre-change RRP executable')
    parser.add_argument('--trials', type=int, default=80)
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    assert args.trials >= 0 and all(p > 0 for p in args.threads)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f')
    report_path = args.report or ROOT/'build'/f'simple_baselines_validation_{stamp}.json'
    if report_path.exists():
        raise FileExistsError(f'Refusing to replace earlier results: {report_path}')
    checks = reference_checks = 0
    tested_cases = []
    with tempfile.TemporaryDirectory(prefix='ndrs-simple-baselines-') as tmp:
        tmp = Path(tmp)
        for name, sizes, weights, edges in cases(args.trials):
            expected, score = oracle(sizes, weights, edges, args.methods)
            graph = tmp/'graph.txt'
            graph.write_text('\n'.join(map(str, [-1, len(sizes), *sizes, len(edges), *weights.values()]))+'\n'+
                             ''.join(f'{l} {u} {v}\n' for l, u, v in sorted(edges)))
            reference = None
            if args.reference_binary and 'RRP' in args.methods:
                reference, _ = run(args.reference_binary, graph, tmp/'reference.txt', 1)
                reference_checks += 1
            for method in args.methods:
                first = None
                for threads in args.threads:
                    output = tmp/'solution.txt'
                    signature, chosen = run(args.binary_dir/f'{method}NDRSParallel.exe', graph, output, threads)
                    checked = validate(graph, output)
                    assert checked['validation_passed'], (name, method, threads, checked)
                    assert math.isclose(score(chosen), expected[method][0], rel_tol=1e-12, abs_tol=1e-10), (name, method)
                    assert (chosen in expected[method][1] if method == 'BSP' else chosen == expected[method][1]), (name, method, 'wrong selected nodes')
                    if first is None:
                        first = signature
                    assert first == signature, (name, method, threads, 'thread-dependent output')
                    if method == 'RRP' and reference is not None:
                        assert reference == signature, (name, threads, 'pre-change serial output changed')
                    checks += 1
            tested_cases.append(dict(name=name, nodes=sum(sizes), edges=len(edges)))
            if len(tested_cases) % 20 == 0:
                print(f'{len(tested_cases)} graphs / {checks} solver checks passed', flush=True)
        report = dict(passed=True, graphs=len(tested_cases), solver_checks=checks,
                      threads=args.threads, methods=args.methods, reference_checks=reference_checks,
                      includes=['zero and fractional weights', 'ranking and objective ties', 'isolated nodes',
                                'dead branches', '2-5 layers', 'unequal merge blocks', '16 sorting blocks'],
                      oracles=['all complete paths', 'all prefixes with exhaustive path-union repair',
                               'independent input-neighborhood/feasibility validation'],
                      cases=tested_cases,
                      binaries={m: dict(path=str(args.binary_dir/f'{m}NDRSParallel.exe'),
                                        sha256=hashlib.sha256((args.binary_dir/f'{m}NDRSParallel.exe').read_bytes()).hexdigest())
                                for m in args.methods})
        if args.reference_binary:
            report['reference_binary'] = dict(path=str(args.reference_binary),
                                              sha256=hashlib.sha256(args.reference_binary.read_bytes()).hexdigest())
        report_path.parent.mkdir(parents=True, exist_ok=True)
        with report_path.open('x') as output:
            json.dump(report, output, indent=2)
            output.write('\n')
        print(json.dumps({k: v for k, v in report.items() if k not in ['cases', 'binaries']}), flush=True)
        print(report_path, flush=True)


if __name__ == '__main__':
    main()
