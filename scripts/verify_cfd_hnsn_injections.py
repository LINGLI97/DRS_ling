"""Independent readback checks for all generated CFD HNSN injections.

Does not import or call the generator and does not run optimization algorithms.
Background byte preservation plus an independent background audit establishes
the validity of the full graph without reparsing every unchanged edge 1006 times.
"""
import argparse
from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    root = args.directory.resolve()
    protocol = json.loads((root / 'protocol.json').read_text())
    background = Path(protocol['background'])
    bg_path = background / 'graph_ndrs_local.txt'
    assert sha(bg_path) == protocol['background_graph_sha256']
    with bg_path.open() as f:
        assert int(next(f)) == -1 and int(next(f)) == 3
        sizes = [int(next(f)) for _ in range(3)]
        count = int(next(f))
        blocks = [''.join(next(f) for _ in range(n)) for n in sizes]
        bg_edges_text = f.read()
    bg_edges = [tuple(map(int, line.split())) for line in bg_edges_text.splitlines()]
    assert len(set(bg_edges)) == len(bg_edges) == count
    left, mid_in, mid_out, right = set(), set(), set(), set()
    for l, u, v in bg_edges:
        assert 0 <= l < 2 and 0 <= u < sizes[l] and 0 <= v < sizes[l + 1]
        if l == 0:
            left.add(u)
            mid_in.add(v)
        else:
            mid_out.add(u)
            right.add(v)
    assert list(map(len, [left, mid_in & mid_out, right])) == sizes
    assert all(math.isfinite(float(w)) and float(w) >= 0 for b in blocks for w in b.splitlines())
    mappings = [{} for _ in sizes]
    with (background / 'reference_node_mapping.csv').open() as f:
        for r in csv.DictReader(f):
            mappings[int(r['layer'])][int(r['reference_id'])] = int(r['ndrs_local_id'])
    amount_blocks = []
    amount_edges = set()
    exported = Path(protocol['weighted_export_source'])
    for layer in range(2):
        source = exported / f'fs{layer + 1}.csv'
        assert sha(source) == protocol['weighted_export_sha256'][layer]
        lines = []
        with source.open() as f:
            for u, v, amount in csv.reader(f):
                u, v = mappings[layer][int(u)], mappings[layer + 1][int(v)]
                assert float(amount) > 0 and math.isfinite(float(amount))
                lines.append(f'{u},{v},{amount}\n')
                amount_edges.add((layer, u, v))
        amount_blocks.append(''.join(lines))
    assert amount_edges == set(bg_edges)
    with (root / 'index.csv').open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 1006 and len({r['case_id'] for r in rows}) == 1006
    assert Counter(r['group'] for r in rows) == {
        'single_target': 110, 'multi_target_fixed': 396, 'multi_target_random': 500}
    checked = []
    single_grid, fixed_grid, random_grid = Counter(), Counter(), Counter()
    for row in rows:
        directory = root / row['path']
        manifest = json.loads((directory / 'manifest.json').read_text())
        labels = json.loads((directory / 'labels.json').read_text())
        graph = directory / 'graph_ndrs_local.txt'
        assert sha(graph) == manifest['graph_sha256'] == row['graph_sha256']
        with graph.open() as f:
            assert int(next(f)) == -1 and int(next(f)) == 3
            actual_sizes = [int(next(f)) for _ in range(3)]
            m = int(next(f))
            added_sizes = [a - b for a, b in zip(actual_sizes, sizes)]
            assert added_sizes == manifest['pattern_sizes']
            assert actual_sizes == manifest['layer_sizes']
            new_weights = []
            for l, b in enumerate(blocks):
                assert f.read(len(b)) == b, (row['case_id'], 'background weights changed')
                values = [float(next(f)) for _ in range(added_sizes[l])]
                assert all(math.isfinite(w) and w >= 0 for w in values)
                new_weights.append(values)
            assert f.read(len(bg_edges_text)) == bg_edges_text, 'background edges changed'
            new_edges = [tuple(map(int, line.split())) for line in f if line.strip()]
        assert new_weights[0] == [0] * added_sizes[0]
        assert new_weights[2] == [0] * added_sizes[2]
        assert new_weights[1] == manifest['middle_weights']
        assert all(0 < w <= 1 for w in new_weights[1])
        expected_edges = {
            (0, sizes[0] + u, sizes[1] + v)
            for u in range(added_sizes[0]) for v in range(added_sizes[1])}
        expected_edges.update((1, sizes[1] + v, sizes[2] + w)
                              for v in range(added_sizes[1]) for w in range(added_sizes[2]))
        assert set(new_edges) == expected_edges and len(new_edges) == len(expected_edges)
        assert m == count + len(new_edges) == manifest['total_edges']
        assert set(map(tuple, labels['injected_edges'])) == expected_edges
        assert set(map(tuple, labels['injected_nodes'])) == {
            (l, v) for l in range(3) for v in range(sizes[l], actual_sizes[l])}
        assert len(labels['injected_nodes']) == sum(added_sizes)
        assert labels['initial_balances'] == [0.0] * added_sizes[1]
        if row['group'] == 'single_target':
            assert added_sizes[0] == added_sizes[2] == 1
            assert added_sizes[1] in [1, 2, 4, 6, 8, 10, 12, 14, 16, 18]
            assert manifest['std'] == 0.1
            single_grid[added_sizes[1], round(manifest['mean'] * 100)] += 1
        else:
            assert added_sizes[1] == 1 and all(1 <= added_sizes[l] <= 6 for l in [0, 2])
            if row['group'] == 'multi_target_fixed':
                assert new_weights[1] == [manifest['fixed_weight']]
                fixed_grid[added_sizes[0], added_sizes[2], round(manifest['fixed_weight'] * 100)] += 1
            else:
                assert manifest['std'] == 0.1
                random_grid[round(manifest['mean'] * 100), manifest['repetition']] += 1
        incoming, outgoing = Counter(), Counter()
        observed_edges = set()
        for layer in range(2):
            path = directory / f'fs{layer + 1}.csv'
            assert sha(path) == manifest['weighted_input_sha256'][layer]
            with path.open() as f:
                assert f.read(len(amount_blocks[layer])) == amount_blocks[layer]
                for u, v, amount in csv.reader(f):
                    u, v, amount = int(u), int(v), float(amount)
                    assert amount > 0 and math.isfinite(amount)
                    edge = (layer, u, v)
                    assert edge in expected_edges and edge not in observed_edges
                    observed_edges.add(edge)
                    if layer == 0:
                        incoming[v] += amount
                    else:
                        outgoing[u] += amount
        assert observed_edges == expected_edges
        for j, weight in enumerate(new_weights[1]):
            v = sizes[1] + j
            assert math.isclose(incoming[v], manifest['total_inflow_per_intermediary'], rel_tol=1e-12)
            assert math.isclose(outgoing[v] / incoming[v], weight, rel_tol=1e-12)
        checked.append(row['case_id'])
        if len(checked) % 100 == 0:
            print(f'Validated {len(checked)}/1006', flush=True)
    assert single_grid == Counter({(k, mu): 1 for k in [1, 2, 4, 6, 8, 10, 12, 14, 16, 18]
                                   for mu in range(50, 101, 5)})
    assert fixed_grid == Counter({(u, w, weight): 1 for u in range(1, 7) for w in range(1, 7)
                                  for weight in range(50, 101, 5)})
    assert random_grid == Counter({(mu, rep): 1 for mu in range(70, 91, 5) for rep in range(100)})
    assert sha(bg_path) == protocol['background_graph_sha256']
    report = dict(passed=True, validated_cases=len(checked),
                  group_counts=dict(Counter(r['group'] for r in rows)),
                  checks=['full background weights and edges preserved in every case',
                          'complete parameter grid and 100 samples per random mean',
                          'background weighted FlowScope inputs preserved in every case',
                          'HNSN pattern topology, labels, node and edge counts',
                          'finite positive amounts and w=o/(i+b) with b=0',
                          'all graph vertices on complete three-layer paths; no isolated nodes',
                          'NDRS and FlowScope edge sets agree',
                          'all graph and weighted-input hashes match manifests'],
                  original_graph_unchanged=True, solver_runs=0,
                  validator=str(Path(__file__).resolve()), validator_sha256=sha(Path(__file__)),
                  protocol_sha256=sha(root / 'protocol.json'))
    with (root / 'validation.json').open('x') as f:
        json.dump(report, f, indent=2)
        f.write('\n')
    print(json.dumps(report, indent=2), flush=True)


if __name__ == '__main__':
    main()
