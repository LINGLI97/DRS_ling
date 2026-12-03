"""XBlock positive transfers -> three chronological windows / four address states."""
import argparse
from array import array
from collections import Counter
import csv
from datetime import datetime, timezone
import itertools
import json
import math
from pathlib import Path
import pickle

import networkx as nx
import numpy as np
from preprocess_aml_usd import digest

ROOT = Path(__file__).resolve().parents[1]


class RestrictedUnpickler(pickle.Unpickler):
    def find_class(self, module, name):
        if (module, name) == ('networkx.classes.multidigraph', 'MultiDiGraph'):
            return nx.MultiDiGraph
        if (module, name) == ('builtins', 'dict'):
            return dict
        raise ValueError(f'Unsupported pickle global: {module}.{name}')


def weight(incoming, outgoing):
    low, high = min(incoming, outgoing), max(incoming, outgoing)
    return math.log1p(low) * low / high if low > 0 else 0.0


def build(u, v, amounts, times, n):
    ordered = np.sort(times)
    cuts = [int(ordered[len(times)//3]), int(ordered[2*len(times)//3])]
    if cuts[0] >= cuts[1]:
        raise ValueError('Insufficient distinct times for three windows')
    windows = np.searchsorted(cuts, times, side='right')
    edges, amounts_by_window, transactions, time_ranges = [], [], [], []
    incoming, outgoing = np.zeros((4, n)), np.zeros((4, n))
    for i in range(3):
        mask = windows == i
        if not mask.any():
            raise ValueError('Empty time window')
        keys, values, ts = u[mask]*n+v[mask], amounts[mask], times[mask]
        order = np.argsort(keys, kind='stable')
        keys, values, ts = keys[order], values[order], ts[order]
        starts = np.r_[0, np.flatnonzero(keys[1:] != keys[:-1])+1]
        sums = np.add.reduceat(values, starts)
        counts = np.diff(np.r_[starts, len(keys)])
        lo, hi = np.minimum.reduceat(ts, starts), np.maximum.reduceat(ts, starts)
        keys = keys[starts]
        a, b = keys//n, keys % n
        assert np.isfinite(sums).all() and (sums > 0).all()
        np.add.at(outgoing[i], a, sums)
        np.add.at(incoming[i+1], b, sums)
        edges.append((a, b)); amounts_by_window.append(sums)
        transactions.append(counts); time_ranges.append((lo, hi))
    forward, backward = np.zeros((4, n), bool), np.zeros((4, n), bool)
    forward[0] = True; backward[3] = True
    for i, (a, b) in enumerate(edges):
        forward[i+1, b[forward[i, a]]] = True
    for i in (2, 1, 0):
        a, b = edges[i]
        backward[i, a[backward[i+1, b]]] = True
    core = forward & backward
    if not core.any():
        raise ValueError('No complete temporal path; reassess windows explicitly')
    keep = core.copy()
    for i, (a, b) in enumerate(edges):
        mask = core[i, a] | core[i+1, b]
        keep[i, a[mask]] = True; keep[i+1, b[mask]] = True
    weights = np.zeros((4, n))
    for i in (1, 2):
        low, high = np.minimum(incoming[i], outgoing[i]), np.maximum(incoming[i], outgoing[i])
        mask = low > 0
        weights[i, mask] = np.log1p(low[mask]) * (low[mask]/high[mask])
    return cuts, windows, edges, amounts_by_window, transactions, time_ranges, incoming, outgoing, weights, core, keep


def verify(graph, ids, maps, edges, keep, core, weights):
    touched, forward, backward = np.zeros_like(keep), np.zeros_like(keep), np.zeros_like(keep)
    forward[0] = keep[0]; backward[3] = keep[3]
    observed = []
    with graph.open() as f:
        assert int(next(f)) == -1 and int(next(f)) == 4
        assert [int(next(f)) for _ in range(4)] == list(map(len, ids))
        expected_count = int(next(f)); total = 0
        for i, nodes in enumerate(ids):
            for page in nodes:
                w = float(next(f))
                assert math.isfinite(w) and w >= 0 and w == weights[i, page]
        for i, (u, v) in enumerate(edges):
            mask = keep[i, u] & keep[i+1, v]
            a, b = u[mask], v[mask]
            keys = a*keep.shape[1]+b
            assert np.all(keys[1:] > keys[:-1])
            for start in range(0, len(a), 100000):
                end = min(start+100000, len(a))
                lines = list(itertools.islice(f, end-start))
                assert len(lines) == end-start
                data = np.fromstring(''.join(lines), dtype=np.int64, sep=' ').reshape(-1, 3)
                assert data.shape == (end-start, 3) and np.all(data[:, 0] == i)
                assert np.array_equal(data[:, 1], maps[i, a[start:end]])
                assert np.array_equal(data[:, 2], maps[i+1, b[start:end]])
                x, y = ids[i][data[:, 1]], ids[i+1][data[:, 2]]
                touched[i, x] = True; touched[i+1, y] = True
                forward[i+1, y[forward[i, x]]] = True
            observed.append((a, b)); total += len(a)
        assert total == expected_count and not f.read().strip()
    for i in (2, 1, 0):
        a, b = observed[i]
        backward[i, a[backward[i+1, b]]] = True
    assert np.array_equal(touched, keep) and np.array_equal(forward & backward, core)
    return dict(passed=True, isolated_nodes=0, duplicate_edges=0,
                checks=['exact export readback', 'local numbering', 'finite nonnegative weights',
                        'forward/backward full paths', 'core neighbors and amounts preserved',
                        'nonoverlapping time windows', 'weight formula independently recomputed'],
                algorithm_benchmarks_run=False)


def utc(value):
    return datetime.fromtimestamp(int(value), timezone.utc).isoformat()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input', type=Path, default=ROOT / 'datasets/XBlock-ETH/MulDiGraph.pkl')
    p.add_argument('--output', type=Path, default=ROOT / 'datasets_preprocessed/XBlock-ETH')
    args = p.parse_args()
    if args.output.exists():
        p.error('Output exists; choose a new directory')
    with args.input.open('rb') as f:
        graph = RestrictedUnpickler(f).load()
    addresses = list(graph.nodes)
    # Address identity is the 20-byte hexadecimal address, never a phishing label.
    if any(not isinstance(a, str) or len(a) != 42 or not a.startswith('0x') for a in addresses):
        raise ValueError('Unexpected address format')
    for a in addresses:
        int(a[2:], 16)
    normalized = [a.lower() for a in addresses]
    if len(set(normalized)) != len(normalized):
        raise ValueError('Case aliases need explicit address merging')
    index = {a: i for i, a in enumerate(addresses)}
    labels = [graph.nodes[a].get('isp') for a in addresses]
    raw_nodes, raw_edges = graph.number_of_nodes(), graph.number_of_edges()
    print('Loaded raw graph:', raw_nodes, raw_edges, flush=True)
    us, vs, ts, values = array('q'), array('q'), array('q'), array('d')
    counters, years = Counter(), Counter()
    for a, b, data in graph.edges(data=True):
        counters['raw_transactions'] += 1
        amount, timestamp = data.get('amount'), data.get('timestamp')
        if amount is None or timestamp is None:
            counters['excluded_missing_amount_or_time'] += 1; continue
        amount, timestamp = float(amount), float(timestamp)
        if not math.isfinite(amount) or not math.isfinite(timestamp):
            counters['excluded_nonfinite_amount_or_time'] += 1; continue
        if timestamp != int(timestamp) or not 1438269973 <= timestamp < 1577836800:
            raise ValueError('Unexpected timestamp: expected Unix seconds in source era')
        years[datetime.fromtimestamp(timestamp, timezone.utc).year] += 1
        if amount <= 0:
            counters['excluded_zero_amount' if amount == 0 else 'excluded_negative_amount'] += 1; continue
        if a == b:
            counters['excluded_positive_self_transfer'] += 1; continue
        us.append(index[a]); vs.append(index[b]); ts.append(int(timestamp)); values.append(amount)
        counters['accepted_positive_nonself'] += 1
    del graph, index
    print('Filtered transactions:', dict(counters), flush=True)
    u, v, times, amounts = np.asarray(us), np.asarray(vs), np.asarray(ts), np.asarray(values)
    cuts, windows, edges, sums, counts, ranges, incoming, outgoing, weights, core, keep = build(u, v, amounts, times, raw_nodes)
    ids = [np.flatnonzero(x) for x in keep]
    maps = np.full((4, raw_nodes), -1, np.int64)
    masks, retained_transactions = [], []
    for i, nodes in enumerate(ids):
        maps[i, nodes] = np.arange(len(nodes))
    for i, (a, b) in enumerate(edges):
        mask = keep[i, a] & keep[i+1, b]
        assert np.all(mask[core[i, a] | core[i+1, b]])
        masks.append(mask)
        retained_transactions.append(int(counts[i][mask].sum()))
        lo, hi = ranges[i]
        if i: assert np.all(lo >= cuts[i-1])
        if i < 2: assert np.all(hi < cuts[i])
    # Check formula with scalar math, independently of vectorized construction.
    for i in (1, 2):
        assert all(math.isclose(weights[i, a], weight(incoming[i, a], outgoing[i, a]),
                                rel_tol=1e-14, abs_tol=1e-14) for a in ids[i])
    interfaces = [int(x.sum()) for x in masks]
    print('Final layers:', list(map(len, ids)), 'interfaces:', interfaces, flush=True)
    args.output.mkdir(parents=True, exist_ok=False)
    target = args.output / 'graph_ndrs_local.txt'
    with target.open('x') as f:
        f.write('-1\n4\n' + ''.join(f'{len(x)}\n' for x in ids) + f'{sum(interfaces)}\n')
        for i, nodes in enumerate(ids):
            for a in nodes: f.write(f'{weights[i,a]:.17g}\n')
        for i, (a, b) in enumerate(edges):
            for x, y in zip(maps[i, a[masks[i]]], maps[i+1, b[masks[i]]]):
                f.write(f'{i} {x} {y}\n')
    for i, nodes in enumerate(ids):
        with (args.output / f'nodes_layer_{i}.csv').open('x', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['layer', 'local_id', 'address', 'core', 'incoming_raw_amount', 'outgoing_raw_amount', 'weight', 'isp_evaluation_only'])
            writer.writerows((i, j, normalized[a], bool(core[i,a]), format(incoming[i,a], '.17g'),
                              format(outgoing[i,a], '.17g'), format(weights[i,a], '.17g'), labels[a]) for j, a in enumerate(nodes))
    with (args.output / 'edge_attributes.csv').open('x', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['layer', 'source_local', 'target_local', 'raw_amount', 'transactions', 'min_timestamp', 'max_timestamp'])
        for i, (a, b) in enumerate(edges):
            lo, hi = ranges[i]
            writer.writerows((i, maps[i,a[j]], maps[i+1,b[j]], format(sums[i][j], '.17g'), counts[i][j], lo[j], hi[j])
                             for j in np.flatnonzero(masks[i]))
    validation = verify(target, ids, maps, edges, keep, core, weights)
    unique = keep.any(axis=0)
    audit = dict(raw_nodes=raw_nodes, raw_edges=raw_edges, counters=counters, raw_year_counts=years,
                 accepted_time_range_utc=[utc(times.min()), utc(times.max())],
                 cuts_unix_seconds=cuts, cuts_utc=list(map(utc,cuts)),
                 window_transaction_counts=[int((windows==i).sum()) for i in range(3)],
                 prepruning_interface_edges=[len(a) for a,b in edges],
                 layer_sizes=list(map(len,ids)), nodes=int(keep.sum()), edges=sum(interfaces),
                 interface_edges=interfaces, core_by_layer=[int(x.sum()) for x in core],
                 core_nodes=int(core.sum()), context_nodes=int(keep.sum()-core.sum()),
                 distinct_retained_addresses=int(unique.sum()), retained_transactions_by_window=retained_transactions,
                 retained_transactions=sum(retained_transactions), isolated_nodes=0,
                 raw_positive_labels=sum(x==1 for x in labels),
                 retained_positive_labels_unique=sum(labels[a]==1 for a in np.flatnonzero(unique)),
                 accepted_amount_sum=float(amounts.sum()), retained_amount_sum=float(sum(s[m].sum() for s,m in zip(sums,masks))),
                 amount_min=float(amounts.min()), amount_max=float(amounts.max()), weight_max=float(weights.max()))
    manifest = dict(input=str(args.input.resolve()), input_sha256=digest(args.input),
                    generator_sha256=digest(Path(__file__)), graph_sha256=digest(target),
                    pickle_globals_allowlist=['networkx.classes.multidigraph.MultiDiGraph', 'builtins.dict'],
                    timestamp='integer Unix seconds, UTC', cuts=cuts,
                    windows='cut points at floor(N/3) and floor(2N/3) sorted accepted transaction times; [start,c1),[c1,c2),[c2,end]; ties kept together',
                    identity='(window boundary state 0..3, lowercase hexadecimal address)',
                    weight='middle layers ln(1+min(I,O)/a0)*min(I,O)/max(I,O); endpoints and zero flow states 0; a0=1 ETH; frozen before pruning',
                    amount_unit='ETH, same-dataset research corroboration: https://www.mlgworkshop.org/2022/papers/MLG22_paper_8513.pdf section 4.3.1; no numeric conversion; a0=1 ETH; publisher README itself omits unit',
                    amount_precision='original float64, deterministic pair summation; no claim of exact wei precision',
                    pruning='G[R union N_G(R)] induced graph, preserving all core neighbors',
                    labels_used_for_construction=False, same_address_multiple_states_allowed=True,
                    limitations=['source network sampled around phishing labels', 'not transaction-level funds provenance',
                                 'window choice restricts admissible temporal paths', 'ETH denomination supported by same-dataset research, not transaction-level chain verification'],
                    validation=validation)
    for name, data in [('audit.json',audit),('manifest.json',manifest),('validation.json',validation)]:
        (args.output/name).write_text(json.dumps(data,indent=2)+'\n')
    print(json.dumps(audit,indent=2),flush=True)


if __name__ == '__main__':
    main()
