"""Run the official three-layer FlowScope on CFD and rescore its output as NDRS.

The export-only instrumented reference generator must have been run first.
Only print/long/xrange syntax is converted in the separate Python 3 copy.
No public-account identity checks or changes to the input graph are performed.
"""
import argparse
import csv
import hashlib
import inspect
import json
import math
import platform
import subprocess
import sys
import time
from pathlib import Path


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_graph(path):
    with path.open() as stream:
        assert int(next(stream)) == -1
        layers = int(next(stream))
        assert layers == 3
        sizes = [int(next(stream)) for _ in range(layers)]
        edge_count = int(next(stream))
        weights = [[float(next(stream)) for _ in range(n)] for n in sizes]
        edges = [tuple(map(int, line.split())) for line in stream if line.strip()]
    assert len(edges) == edge_count == len(set(edges))
    return sizes, weights, edges


def evaluate(selected, weights, edges):
    """Use full-input adjacency for N(S), and selected adjacency for feasibility."""
    neighborhood = set()
    for layer, u, v in edges:
        a, b = (layer, u), (layer + 1, v)
        if a in selected:
            neighborhood.add(b)
        if b in selected:
            neighborhood.add(a)
    forward = {v for v in selected if v[0] == 0}
    for layer in range(2):
        for l, u, v in edges:
            if l == layer and (l, u) in forward and (l + 1, v) in selected:
                forward.add((l + 1, v))
    backward = {v for v in selected if v[0] == 2}
    for layer in reversed(range(2)):
        for l, u, v in edges:
            if l == layer and (l + 1, v) in backward and (l, u) in selected:
                backward.add((l, u))
    reachable = forward & backward
    weight_sum = sum(weights[l][v] for l, v in selected)
    return {
        'selected_nodes': len(selected),
        'selected_by_layer': [sum(l == j for l, v in selected) for j in range(3)],
        'weight_sum': weight_sum,
        'neighborhood_nodes': len(neighborhood),
        'ndrs_objective': weight_sum / len(neighborhood) if neighborhood else None,
        'ndrs_feasible': bool(selected) and selected == reachable,
        'vertices_outside_complete_paths': len(selected - reachable),
    }, reachable


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', type=Path, required=True)
    parser.add_argument('--dataset', type=Path, default=Path('datasets_preprocessed/CFD'))
    parser.add_argument('--upstream', type=Path, default=Path('build/third_party/FlowScope'))
    parser.add_argument('--alpha', type=float, default=4.0)
    parser.add_argument('--output-dir', type=Path,
                        help='Separate result directory; does not alter original inputs/results.')
    args = parser.parse_args()
    if not math.isfinite(args.alpha) or args.alpha < 0:
        parser.error('--alpha must be finite and nonnegative')
    run, dataset = args.run_dir.resolve(), args.dataset.resolve()
    output = args.output_dir.resolve() if args.output_dir else run
    result_path = output / 'comparison.json'
    if result_path.exists():
        raise FileExistsError(result_path)
    output.mkdir(parents=True, exist_ok=True)
    assert sha256(run / 'graph_bankClean') == sha256(dataset / 'reference/graph_bankClean')
    sizes, weights, edges = read_graph(dataset / 'graph_ndrs_local.txt')
    maps = [{} for _ in sizes]
    with (dataset / 'reference_node_mapping.csv').open() as stream:
        for row in csv.DictReader(stream):
            maps[int(row['layer'])][int(row['reference_id'])] = int(row['ndrs_local_id'])
    mapped_edges = []
    amounts = []
    for layer in range(2):
        values = []
        with (run / f'fs{layer + 1}.csv').open() as stream:
            for row in csv.reader(stream):
                u, v, value = int(row[0]), int(row[1]), float(row[2])
                assert value > 0
                mapped_edges.append((layer, maps[layer][u], maps[layer + 1][v]))
                values.append((u, v, value))
        amounts.append(values)
    assert len(mapped_edges) == len(edges) and set(mapped_edges) == set(edges)
    initial_in = [0.0] * sizes[1]
    initial_out = [0.0] * sizes[1]
    for u, v, amount in amounts[0]:
        initial_in[maps[1][v]] += amount
    for u, v, amount in amounts[1]:
        initial_out[maps[1][u]] += amount
    initial_priorities = [min(i, o) - args.alpha * abs(i - o)
                          for i, o in zip(initial_in, initial_out)]
    diagnostics = {
        'negative_initial_middle_priorities': sum(x < 0 for x in initial_priorities),
        'positive_initial_middle_priorities': sum(x > 0 for x in initial_priorities),
        'largest_initial_middle_priority': max(initial_priorities),
        'largest_in_out_balance_ratio': max(min(i, o) / max(i, o)
                                           for i, o in zip(initial_in, initial_out)),
        'positive_priority_requires_balance_ratio_above': args.alpha / (1 + args.alpha),
    }
    print('Validated: reference graph hash, every edge, and NDRS node mapping.', flush=True)
    sys.path.insert(0, str(run / 'FlowScope-AMC-py3'))
    import greedy
    # Expose the upstream hard-coded parameter without modifying its algorithm.
    function_source = inspect.getsource(greedy.fastGreedyDecreasing)
    assert function_source.count('    alpha = 4\n') == 1
    effective_source = function_source.replace('    alpha = 4\n',
                                               f'    alpha = {args.alpha!r}\n')
    exec(compile(effective_source, '<FlowScope-alpha-parameter>', 'exec'), greedy.__dict__)
    matrices = greedy.readData(str(run) + '/')
    assert [matrices[0].shape[0], matrices[0].shape[1], matrices[1].shape[1]] == sizes
    started = time.perf_counter()
    layer_sets, native_score = greedy.fastGreedyDecreasing(*matrices)
    elapsed = time.perf_counter() - started
    selected = {(l, maps[l][v]) for l, values in enumerate(layer_sets) for v in values}
    evaluation, reachable = evaluate(selected, weights, edges)
    # Independently evaluate the FlowScope objective, without trusting its counters.
    incoming = {v: 0.0 for v in layer_sets[1]}
    outgoing = incoming.copy()
    for u, v, amount in amounts[0]:
        if u in layer_sets[0] and v in layer_sets[1]:
            incoming[v] += amount
    for u, v, amount in amounts[1]:
        if u in layer_sets[1] and v in layer_sets[2]:
            outgoing[u] += amount
    native_recomputed = sum(min(incoming[v], outgoing[v]) - args.alpha * abs(incoming[v] - outgoing[v])
                            for v in layer_sets[1]) / len(selected)
    snapshot = Path('/mnt/workspace/ling/DRS_latex/exp_plot/icde/fullgraph_subgraphs/fullgraph_snapshot.json')
    baselines = [{k: row.get(k) for k in ['method', 'variant', 'recomputed_objective',
                  'selected_nodes', 'neighbor_nodes', 'optimality_proved']}
                 for row in json.loads(snapshot.read_text())['rows'] if row['dataset'] == 'CFD']
    result = {
        'upstream_url': 'https://github.com/csqjxiao/FlowScope',
        'upstream_commit': subprocess.check_output(['git', '-C', str(args.upstream), 'rev-parse', 'HEAD'], text=True).strip(),
        'python': platform.python_version(),
        'compatibility': 'lib2to3 print/long/xrange; only hard-coded alpha replaced in memory; algorithm otherwise unchanged.',
        'effective_function_sha256': hashlib.sha256(effective_source.encode()).hexdigest(),
        'alpha': args.alpha, 'blocks': 1,
        'initial_flow_diagnostics': diagnostics,
        'graph_sha256': sha256(dataset / 'graph_ndrs_local.txt'),
        'reference_output_sha256': sha256(run / 'graph_bankClean'),
        'weighted_input_sha256': [sha256(run / f'fs{i}.csv') for i in [1, 2]],
        'input_edges_verified': len(edges),
        'solve_seconds_local': elapsed,
        'flowscope_reported_objective': float(native_score),
        'flowscope_independently_recomputed_objective': native_recomputed,
        'flowscope_ndrs': evaluation,
        'selected_ndrs_ids_by_layer': [sorted(v for l, v in selected if l == j) for j in range(3)],
        'baseline_snapshot': str(snapshot),
        'baselines': baselines,
    }
    if selected != reachable:
        result['pruned_output_ndrs'] = evaluate(reachable, weights, edges)[0]
    result_path.write_text(json.dumps(result, indent=2) + '\n')
    for layer in range(3):
        with (output / f'selected_layer_{layer}.csv').open('x') as stream:
            writer = csv.writer(stream)
            writer.writerow(['ndrs_local_id'])
            writer.writerows((v,) for l, v in sorted(selected) if l == layer)
    print(json.dumps({k: result[k] for k in ['solve_seconds_local', 'flowscope_reported_objective',
                     'flowscope_independently_recomputed_objective', 'flowscope_ndrs']}, indent=2))
    print('Saved:', result_path)


if __name__ == '__main__':
    main()
