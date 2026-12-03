"""Bank-qualified USD account graph, four BFS layers, NDRS-safe pruning."""
import argparse
from collections import Counter, defaultdict, deque
import csv
from decimal import Decimal
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(8 * 1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def cents(value):
    x = Decimal(value)
    if not x.is_finite() or x <= 0:
        return None
    scaled = x * 100
    if scaled != scaled.to_integral_value():
        raise ValueError('USD amount has sub-cent precision; specify policy before proceeding')
    return int(scaled)


def layer_graph(aggregates):
    nodes = {v for pair in aggregates for v in pair}
    outgoing = defaultdict(list)
    indegree = Counter()
    for u, v in aggregates:
        outgoing[u].append(v)
        indegree[v] += 1
    roots = sorted(v for v in nodes if indegree[v] == 0)
    depth = {v: 0 for v in roots}
    q = deque(roots)
    while q:
        u = q.popleft()
        if depth[u] == 3:
            continue
        for v in outgoing[u]:
            if v not in depth:
                depth[v] = depth[u] + 1
                q.append(v)
    adjacent = {e: a for e, a in aggregates.items()
                if e[0] in depth and e[1] in depth and depth[e[1]] == depth[e[0]] + 1}
    # All discovered nodes have a path from a root; reverse traversal finds core.
    core = {v for v, l in depth.items() if l == 3}
    for l in (2, 1, 0):
        core.update(u for u, v in adjacent if depth[u] == l and v in core)
    if not core or any(not any(depth[v] == l for v in core) for l in range(4)):
        raise ValueError('No complete four-layer path')
    keep = set(core)
    inflow, outflow = Counter(), Counter()
    for (u, v), (paid, received, count, positives) in adjacent.items():
        outflow[u] += paid
        inflow[v] += received
        if u in core or v in core:
            keep.update((u, v))
    weights = {v: min(inflow[v], outflow[v]) / max(inflow[v], outflow[v])
               if inflow[v] and outflow[v] else 0.0 for v in depth}
    retained = {e: a for e, a in adjacent.items() if e[0] in keep and e[1] in keep}
    for u, v in adjacent:
        if u in core or v in core:
            assert (u, v) in retained
    return nodes, depth, adjacent, core, keep, retained, inflow, outflow, weights


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input', type=Path, default=ROOT / 'datasets/AML/HI-Small_Trans.csv')
    p.add_argument('--output', type=Path, default=ROOT / 'datasets_preprocessed/AML')
    args = p.parse_args()
    if args.output.exists():
        p.error('Output exists; choose a new path, never overwrite')
    counters, labels = Counter(), Counter()
    aggregates = {}
    raw_min = raw_max = kept_min = kept_max = None
    with args.input.open(newline='') as f:
        rows = csv.reader(f)
        header = next(rows)
        assert header == ['Timestamp', 'From Bank', 'Account', 'To Bank', 'Account',
                          'Amount Received', 'Receiving Currency', 'Amount Paid',
                          'Payment Currency', 'Payment Format', 'Is Laundering']
        for r in rows:
            if len(r) != 11:
                raise ValueError('Malformed transaction record')
            counters['raw_transactions'] += 1
            raw_min, raw_max = min(raw_min or r[0], r[0]), max(raw_max or r[0], r[0])
            label = int(r[10])
            assert label in (0, 1)
            labels['raw_positive_transactions'] += label
            if r[6] != 'US Dollar' or r[8] != 'US Dollar':
                counters['excluded_not_both_usd'] += 1
                continue
            if not all(r[i].strip() for i in (1, 2, 3, 4)):
                counters['excluded_missing_identity'] += 1
                continue
            u, v = (r[1].strip(), r[2].strip()), (r[3].strip(), r[4].strip())
            if u == v:
                counters['excluded_self_transfer'] += 1
                continue
            paid, received = cents(r[7]), cents(r[5])
            if paid is None or received is None:
                counters['excluded_invalid_or_nonpositive_amount'] += 1
                continue
            a = aggregates.setdefault((u, v), [0, 0, 0, 0])
            a[0] += paid
            a[1] += received
            a[2] += 1
            a[3] += label
            counters['accepted_usd_transactions'] += 1
            labels['accepted_positive_transactions'] += label
            kept_min, kept_max = min(kept_min or r[0], r[0]), max(kept_max or r[0], r[0])
    print('Raw scan complete:', dict(counters), flush=True)
    nodes, depth, adjacent, core, keep, retained, inflow, outflow, weights = layer_graph(aggregates)
    layers = [sorted(v for v in keep if depth[v] == l) for l in range(4)]
    index = {v: i for layer in layers for i, v in enumerate(layer)}
    adjacency = {v: set() for v in keep}
    for u, v in retained:
        adjacency[u].add(v)
        adjacency[v].add(u)
    assert all(adjacency.values())
    todo = set(keep)
    components = []
    while todo:
        stack = [todo.pop()]
        size = 0
        while stack:
            size += 1
            for v in adjacency[stack.pop()]:
                if v in todo:
                    todo.remove(v)
                    stack.append(v)
        components.append(size)
    args.output.mkdir(parents=True, exist_ok=False)
    graph = args.output / 'graph_ndrs_local.txt'
    with graph.open('x') as f:
        f.write('-1\n4\n' + ''.join(f'{len(layer)}\n' for layer in layers) + f'{len(retained)}\n')
        for layer in layers:
            for v in layer:
                f.write(f'{weights[v]:.17g}\n')
        for u, v in sorted(retained):
            f.write(f'{depth[u]} {index[u]} {index[v]}\n')
    for l, layer in enumerate(layers):
        with (args.output / f'nodes_layer_{l}.csv').open('x', newline='') as f:
            w = csv.writer(f)
            w.writerow(['layer', 'local_id', 'bank', 'account', 'core', 'in_received_cents', 'out_paid_cents', 'weight'])
            w.writerows((l, index[v], *v, v in core, inflow[v], outflow[v], format(weights[v], '.17g')) for v in layer)
    with (args.output / 'edge_attributes.csv').open('x', newline='') as f:
        w = csv.writer(f)
        w.writerow(['layer', 'src_local', 'dst_local', 'paid_usd_cents', 'received_usd_cents', 'transactions', 'positive_transactions_for_evaluation_only'])
        w.writerows((depth[u], index[u], index[v], *retained[(u, v)]) for u, v in sorted(retained))
    audit = dict(counters=counters, label_counts=labels, usd_network_nodes=len(nodes), usd_network_edges=len(aggregates),
                 bfs_discovered_nodes=len(depth), bfs_layer_sizes=[sum(l == i for l in depth.values()) for i in range(4)],
                 bfs_uncovered_nodes=len(nodes)-len(depth), adjacent_layer_edges=len(adjacent),
                 discarded_nonadjacent_or_uncovered_edges=len(aggregates)-len(adjacent),
                 nodes=len(keep), edges=len(retained), layer_sizes=list(map(len, layers)),
                 interface_edges=[sum(depth[u] == l for u, v in retained) for l in range(3)],
                 core_nodes=len(core), context_nodes=len(keep-core), core_by_layer=[sum(depth[v] == l for v in core) for l in range(4)],
                 components=len(components), largest_component=max(components), isolated_nodes=0,
                 retained_transactions=sum(a[2] for a in retained.values()),
                 retained_positive_transactions=sum(a[3] for a in retained.values()),
                 weight_max=max(weights[v] for v in keep), positive_weight_nodes=sum(weights[v] > 0 for v in keep))
    manifest = dict(input=str(args.input.resolve()), input_sha256=digest(args.input), generator_sha256=digest(Path(__file__)),
                    graph_sha256=digest(graph), raw_dates=[raw_min, raw_max], accepted_dates=[kept_min, kept_max],
                    account_identity='bank code string + account string; leading zeroes preserved',
                    currency='Payment Currency and Receiving Currency both US Dollar',
                    edge_amounts='separate paid and received totals, exact integer cents',
                    layers='multi-source shortest BFS depth 0..3 from zero-indegree accounts in USD nonself graph',
                    weights='min(I_received,O_paid)/max(I_received,O_paid), zero if either flow zero; computed on full adjacent-layer graph before pruning',
                    pruning='induced R union N(R); all candidate neighbors preserved',
                    labels_used_for_construction=False, temporal_path_guarantee=False,
                    validation='structure asserted; independent readback pending')
    for name, value in [('audit.json', audit), ('manifest.json', manifest)]:
        (args.output / name).write_text(json.dumps(value, indent=2))
    print(json.dumps(audit, indent=2), flush=True)


if __name__ == '__main__':
    main()
