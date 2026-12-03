"""Audit AML transaction labels and evaluate one returned subgraph per method.

Labels are evaluation-only. Aggregated-edge transaction multiplicities are
retained: predicting an edge predicts every original transaction on that edge.
FlowScope alpha is fixed from CFD; no AML label-based parameter selection.
"""
import argparse
import csv
import hashlib
import inspect
import json
import math
import subprocess
import sys
import time
from pathlib import Path


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(4 * 1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def save_json(path, value):
    with path.open('x') as f:
        json.dump(value, f, indent=2, allow_nan=False)
        f.write('\n')


def read_graph(path):
    with path.open() as f:
        assert int(next(f)) == -1
        k = int(next(f))
        sizes = [int(next(f)) for _ in range(k)]
        m = int(next(f))
        weights = [[float(next(f)) for _ in range(n)] for n in sizes]
        edges = [tuple(map(int, line.split())) for line in f if line.strip()]
    assert len(edges) == m == len(set(edges))
    return sizes, weights, edges


def evaluate(selected, sizes, weights, edges, attributes):
    assert all(0 <= l < len(sizes) and 0 <= v < sizes[l] for l, v in selected)
    neighborhood = set()
    chosen_edges = []
    for l, u, v in edges:
        a, b = (l, u), (l + 1, v)
        if a in selected:
            neighborhood.add(b)
        if b in selected:
            neighborhood.add(a)
        if a in selected and b in selected:
            chosen_edges.append((l, u, v))
    forward = {v for v in selected if v[0] == 0}
    backward = {v for v in selected if v[0] == len(sizes) - 1}
    for layer in range(len(sizes) - 1):
        for l, u, v in chosen_edges:
            if l == layer and (l, u) in forward:
                forward.add((l + 1, v))
    for layer in reversed(range(len(sizes) - 1)):
        for l, u, v in chosen_edges:
            if l == layer and (l + 1, v) in backward:
                backward.add((l, u))
    core = forward & backward
    predicted = sum(attributes[e]['transactions'] for e in chosen_edges)
    tp = sum(attributes[e]['positive_transactions_for_evaluation_only'] for e in chosen_edges)
    positives = sum(a['positive_transactions_for_evaluation_only'] for a in attributes.values())
    total = sum(a['transactions'] for a in attributes.values())
    precision = tp / predicted if predicted else 0.0
    recall = tp / positives
    weight = sum(weights[l][v] for l, v in selected)
    result = dict(selected_nodes=len(selected), selected_by_layer=[sum(l == j for l, v in selected) for j in range(len(sizes))],
                  selected_edges=len(chosen_edges), predicted_transactions=predicted,
                  true_positive_transactions=tp, false_positive_transactions=predicted - tp,
                  false_negative_transactions=positives - tp,
                  true_negative_transactions=total - positives - (predicted - tp),
                  precision=precision, recall=recall,
                  f1=2 * precision * recall / (precision + recall) if precision + recall else 0.0,
                  positive_edges_hit=sum(attributes[e]['positive_transactions_for_evaluation_only'] > 0 for e in chosen_edges),
                  weight_sum=weight, neighborhood_nodes=len(neighborhood),
                  ndrs_objective=weight / len(neighborhood) if neighborhood else None,
                  ndrs_feasible=bool(selected) and selected == core,
                  vertices_outside_complete_paths=len(selected - core))
    return result, chosen_edges, core


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--dataset', type=Path, default=Path('datasets_preprocessed/AML'))
    parser.add_argument('--snapshot', type=Path, default=Path('/mnt/workspace/ling/DRS_latex/exp_plot/icde/fullgraph_subgraphs/fullgraph_snapshot.json'))
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    if (out / 'label_audit.json').exists():
        raise FileExistsError('Use a new output directory to preserve previous evaluation.')
    dataset = args.dataset.resolve()
    manifest = json.loads((dataset / 'manifest.json').read_text())
    assert digest(dataset / 'graph_ndrs_local.txt') == manifest['graph_sha256']
    sizes, weights, edges = read_graph(dataset / 'graph_ndrs_local.txt')
    with (dataset / 'edge_attributes.csv').open() as f:
        attrs = {(int(r['layer']), int(r['src_local']), int(r['dst_local'])):
                 {key: int(value) for key, value in r.items()} for r in csv.DictReader(f)}
    assert set(attrs) == set(edges)
    assert all(a['paid_usd_cents'] == a['received_usd_cents'] > 0 for a in attrs.values())
    assert all(0 <= a['positive_transactions_for_evaluation_only'] <= a['transactions'] for a in attrs.values())
    identities = {}
    marked_core = set()
    for l in range(len(sizes)):
        with (dataset / f'nodes_layer_{l}.csv').open() as f:
            for r in csv.DictReader(f):
                key = (r['bank'], r['account'])
                assert key not in identities
                identities[key] = (l, int(r['local_id']))
                if r['core'] == 'True':
                    marked_core.add(identities[key])
    label_audit = dict(graph_sha256=manifest['graph_sha256'], labels_used_for_graph_construction=False,
        retained_transactions=sum(a['transactions'] for a in attrs.values()),
        retained_positive_transactions=sum(a['positive_transactions_for_evaluation_only'] for a in attrs.values()),
        retained_edges=len(attrs), retained_positive_edges=sum(a['positive_transactions_for_evaluation_only'] > 0 for a in attrs.values()),
        positives_on_edges_inside_reachable_core=sum(a['positive_transactions_for_evaluation_only'] for (l,u,v),a in attrs.items()
                 if (l,u) in marked_core and (l+1,v) in marked_core),
        metric_unit='original transaction; all transactions of an induced selected edge are predicted positive',
        recall_denominator='all 809 labeled-positive transactions retained in this preprocessed graph',
        protocol='one returned subgraph per method; no matched transaction budget or top-K peeling')
    print('LABEL COUNTS:', json.dumps(label_audit), flush=True)
    # Audit labels against the original rows, independently of preprocessing.
    observed = {key: [0, 0] for key in attrs}
    raw_count = raw_positive = 0
    raw_path = Path(manifest['input'])
    with raw_path.open() as f:
        reader = csv.reader(f)
        header = next(reader)
        assert header[-1] == 'Is Laundering'
        for r in reader:
            raw_count += 1
            label = int(r[10])
            assert label in (0, 1)
            raw_positive += label
            if raw_count % 1000000 == 0:
                print('Audited original transactions:', raw_count, flush=True)
            if r[6] != 'US Dollar' or r[8] != 'US Dollar':
                continue
            u = identities.get((r[1].strip(), r[2].strip()))
            v = identities.get((r[3].strip(), r[4].strip()))
            if u is None or v is None or v[0] != u[0] + 1:
                continue
            e = (u[0], u[1], v[1])
            if e in observed and float(r[5]) > 0 and float(r[7]) > 0:
                observed[e][0] += 1
                observed[e][1] += label
    for e, (count, positives) in observed.items():
        assert count == attrs[e]['transactions'], (e, count)
        assert positives == attrs[e]['positive_transactions_for_evaluation_only'], (e, positives)
    label_audit.update(raw_transactions=raw_count, raw_positive_transactions=raw_positive,
                       raw_label='Is Laundering', raw_label_values=[0,1],
                       all_edge_transaction_counts_and_labels_match_raw=True,
                       edge_attributes_sha256=digest(dataset / 'edge_attributes.csv'))
    save_json(out / 'label_audit.json', label_audit)
    print('Original-label audit PASSED.', flush=True)
    snapshot = json.loads(args.snapshot.read_text())
    rows = []
    for row in snapshot['rows']:
        if row['dataset'] != 'AML' or row['variant'] != 'parallel':
            continue
        solution = Path(snapshot['batch']) / 'results' / row['key'] / 'solution.txt'
        selected = set()
        for line in solution.read_text().splitlines():
            if ':' not in line and line.strip():
                selected.add(tuple(map(int, line.split())))
        evaluation, chosen_edges, core = evaluate(selected, sizes, weights, edges, attrs)
        assert evaluation['ndrs_feasible']
        assert math.isclose(evaluation['ndrs_objective'], row['recomputed_objective'], rel_tol=1e-12)
        assert evaluation['selected_nodes'] == row['selected_nodes']
        name = 'CGP-' if row['method'] == 'SNP' else row['method']
        record = dict(method=name, source_solution=str(solution), solution_sha256=digest(solution),
                      evaluation=evaluation, selected_by_layer=[sorted(v for l,v in selected if l==j) for j in range(len(sizes))])
        save_json(out / f'{name}_evaluation.json', record)
        rows.append(dict(method=name, **evaluation))
        print('EVALUATED:', name, json.dumps(evaluation), flush=True)
    # Evaluate the four-layer public implementation with a fixed alpha=0.1.
    # Payment and receiving amounts agree on every retained edge, verified above.
    data = out / 'flowscope_input'
    data.mkdir()
    for l in range(3):
        with (data / f'fs{l+1}.csv').open('x', newline='') as f:
            writer = csv.writer(f)
            for (layer,u,v),a in sorted(attrs.items()):
                if layer == l:
                    writer.writerow([u,v,a['paid_usd_cents']/100])
    sys.path.insert(0, str(out / 'FlowScope-AM1M2C-py3'))
    import greedy
    function_source = inspect.getsource(greedy.fastGreedyDecreasing)
    assert function_source.count('    alpha = 4\n') == 1
    effective = function_source.replace('    alpha = 4\n', '    alpha = 0.1\n')
    exec(compile(effective, '<FlowScope-alpha=0.1>', 'exec'), greedy.__dict__)
    matrices = greedy.readData(str(data) + '/')
    assert [matrices[0].shape[0], matrices[0].shape[1], matrices[1].shape[1], matrices[2].shape[1]] == sizes
    started = time.perf_counter()
    layer_sets, native = greedy.fastGreedyDecreasing(*matrices)
    seconds = time.perf_counter() - started
    selected = {(l,v) for l,layer in enumerate(layer_sets) for v in layer}
    evaluation, chosen_edges, core = evaluate(selected, sizes, weights, edges, attrs)
    record = dict(method='FlowScope', alpha=0.1, alpha_selection='fixed from prior CFD experiment; AML labels not used',
                  upstream_commit=subprocess.check_output(['git','-C','build/third_party/FlowScope','rev-parse','HEAD'],text=True).strip(),
                  compatibility='print/long/xrange conversion and NumPy print threshold; alpha=0.1; peeling unchanged',
                  effective_function_sha256=hashlib.sha256(effective.encode()).hexdigest(),
                  local_solve_seconds=seconds, native_reported=float(native) if math.isfinite(native) else str(native),
                  evaluation=evaluation, selected_by_layer=[sorted(s) for s in layer_sets])
    if selected != core:
        record['reachable_subset_diagnostic_only'] = evaluate(core,sizes,weights,edges,attrs)[0]
    save_json(out / 'FlowScope_evaluation.json', record)
    rows.append(dict(method='FlowScope (alpha=0.1)', **evaluation))
    summary = dict(label_audit=label_audit, rows=rows,
                   note='Top-1 returned subgraph only; no timing comparison across machines; no paper changes.')
    save_json(out / 'summary.json', summary)
    fields = [key for key in rows[0] if key != 'selected_by_layer']
    with (out / 'summary.csv').open('x', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(rows)
    print('RESULTS:', json.dumps(rows, indent=2), flush=True)


if __name__ == '__main__':
    main()
