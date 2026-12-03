"""Independent readback, component enumeration and executable smoke checks."""
import argparse
import hashlib
import itertools
import json
import math
import os
from pathlib import Path
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('graph', type=Path)
    parser.add_argument('--bin', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--star-reference', action='store_true', help='Prove optimum analytically for disjoint three-layer stars')
    parser.add_argument('--methods', nargs='+', choices=['CGPNDRS', 'greedyPeelingNDRS', 'greedySinglePathsNDRS', 'SLPNDRS'],
                        default=['CGPNDRS', 'greedyPeelingNDRS', 'greedySinglePathsNDRS', 'SLPNDRS'])
    args = parser.parse_args()
    graph = args.graph.resolve()
    tokens = iter(graph.read_text().split())
    assert int(next(tokens)) == -1
    k = int(next(tokens))
    assert k == 3
    sizes = [int(next(tokens)) for _ in range(k)]
    m = int(next(tokens))
    weights = {(l, v): float(next(tokens)) for l in range(k) for v in range(sizes[l])}
    edges = []
    for _ in range(m):
        l, u, v = (int(next(tokens)) for _ in range(3))
        assert 0 <= l < k - 1 and 0 <= u < sizes[l] and 0 <= v < sizes[l + 1]
        edges.append(((l, u), (l + 1, v)))
    assert next(tokens, None) is None
    assert len(set(edges)) == m
    assert all(math.isfinite(w) and w >= 0 for w in weights.values())
    adjacency = {v: set() for v in weights}
    for u, v in edges:
        adjacency[u].add(v)
        adjacency[v].add(u)
    assert all(adjacency.values())

    def feasible(s):
        if not s:
            return False
        f = {v for v in s if v[0] == 0}
        b = {v for v in s if v[0] == k - 1}
        for l in range(1, k):
            f.update(v for v in s if v[0] == l and any(u in f and u[0] == l - 1 for u in adjacency[v]))
        for l in range(k - 2, -1, -1):
            b.update(v for v in s if v[0] == l and any(u in b and u[0] == l + 1 for u in adjacency[v]))
        return s <= f & b

    def objective(s):
        neighbors = set().union(*(adjacency[v] for v in s))
        return sum(weights[v] for v in s) / len(neighbors)

    remaining = set(weights)
    components = []
    while remaining:
        stack = [remaining.pop()]
        component = set(stack)
        while stack:
            for v in adjacency[stack.pop()]:
                if v in remaining:
                    remaining.remove(v)
                    component.add(v)
                    stack.append(v)
        components.append(component)
    best = 0.0
    if args.star_reference:
        for component in components:
            centers = [v for v in component if v[0] == 1]
            assert len(centers) == 1
            center = centers[0]
            assert adjacency[center] == component - {center}
            assert all(len(adjacency[v]) == 1 and weights[v] == 0 for v in component if v != center)
            left = next(v for v in component if v[0] == 0)
            right = next(v for v in component if v[0] == 2)
            best = max(best, objective({left, center, right}))
    else:
        assert max(map(len, components)) <= 20, 'Enumeration only for small components'
        for component in components:
            for size in range(1, len(component) + 1):
                for chosen in itertools.combinations(component, size):
                    s = set(chosen)
                    if feasible(s):
                        best = max(best, objective(s))
    assert best > 0
    # With disjoint weak components, numerator and denominator add, so the
    # best component optimum is the full-graph optimum (weighted-average bound).
    args.output.mkdir(parents=True, exist_ok=False)
    records = []
    env = dict(os.environ)
    project = Path(__file__).resolve().parents[1]
    env['LD_LIBRARY_PATH'] = str(project / '.deps/gurobi1303/linux64/lib') + ':' + env.get('LD_LIBRARY_PATH', '')
    env['OMP_DYNAMIC'] = 'FALSE'
    for method in args.methods:
        reference = None
        for suffix, threads in [('', 1), ('Parallel', 1), ('Parallel', 4)]:
            binary = (args.bin / (method + suffix + '.exe')).resolve()
            tag = method + (suffix or 'Serial') + '_' + str(threads)
            out = (args.output / (tag + '.txt')).resolve()
            env['OMP_NUM_THREADS'] = str(threads)
            r = subprocess.run([str(binary), '-i', str(graph), '-o', str(out)],
                               env=env, capture_output=True, text=True, timeout=60)
            (args.output / (tag + '.log')).write_text(r.stdout + r.stderr)
            assert r.returncode == 0, tag
            lines = out.read_text().splitlines()
            header = dict(x.split(':', 1) for x in lines[:4])
            selected = [tuple(map(int, x.split())) for x in lines[4:] if x.strip()]
            s = set(selected)
            valid = len(s) == len(selected) == int(header['NrNodes']) and s <= weights.keys() and feasible(s)
            recomputed = objective(s) if valid else None
            reported = float(header['ObjectiveValue'])
            consistent = valid and math.isclose(recomputed, reported, rel_tol=1e-5, abs_tol=1e-8)
            if not suffix:
                reference = recomputed
            records.append(dict(method=method, variant=suffix or 'Serial', threads=threads,
                                feasible=valid, reported=reported, recomputed=recomputed,
                                reported_matches=consistent, nodes=len(s),
                                serial_matches=valid and reference is not None and math.isclose(recomputed, reference, rel_tol=1e-6, abs_tol=1e-9),
                                quality_ratio=recomputed / best if valid else None,
                                executable_sha256=hashlib.sha256(binary.read_bytes()).hexdigest()))
    result = dict(graph_sha256=hashlib.sha256(graph.read_bytes()).hexdigest(),
                  format_valid=True, no_isolated_nodes=True, layers=sizes, edges=m,
                  components=len(components), max_component_size=max(map(len, components)),
                  complete_path_exists=True, exact_optimum=best,
                  reference_method='disjoint three-layer stars' if args.star_reference else 'component enumeration',
                  records=records, note='Local smoke checks, not formal timing benchmarks; existing binary hashes recorded')
    (args.output / 'verification.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
