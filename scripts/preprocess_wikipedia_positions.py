"""Monthly clickstream -> four position-state layers, with full core neighborhoods."""
import argparse
from array import array
from collections import Counter
import csv
import gzip
import itertools
import json
import math
from pathlib import Path

import numpy as np
from preprocess_aml_usd import digest

ROOT = Path(__file__).resolve().parents[1]
PSEUDO = {'other-empty', 'other-internal', 'other-external', 'other-search', 'other-other'}


def aggregate(u, v, counts, n):
    keys = u.astype(np.int64) * n + v
    order = np.argsort(keys, kind='stable')
    keys, counts = keys[order], counts[order]
    starts = np.r_[0, np.flatnonzero(keys[1:] != keys[:-1]) + 1]
    sums = np.add.reduceat(counts, starts)
    keys = keys[starts]
    return keys // n, keys % n, sums


def position_masks(u, v, n):
    forward, backward = np.zeros((4, n), bool), np.zeros((4, n), bool)
    forward[0] = True
    backward[3] = True
    for i in range(3):
        forward[i + 1, v[forward[i, u]]] = True
    for i in (2, 1, 0):
        backward[i, u[backward[i + 1, v]]] = True
    core = forward & backward
    if not core.any():
        raise ValueError('No complete four-position path')
    keep = core.copy()
    for i in range(3):
        mask = core[i, u] | core[i + 1, v]
        keep[i, u[mask]] = True
        keep[i + 1, v[mask]] = True
    return core, keep


def verify(graph, ids, maps, core, keep, u, v, weights):
    """Stream exact exported graph; independently recompute reachability on readback."""
    n = keep.shape[1]
    touched = np.zeros_like(keep)
    forward = np.zeros_like(keep)
    backward = np.zeros_like(keep)
    forward[0] = keep[0]
    observed = []
    with graph.open() as f:
        assert int(next(f)) == -1 and int(next(f)) == 4
        assert [int(next(f)) for _ in range(4)] == list(map(len, ids))
        m = int(next(f))
        for nodes in ids:
            for page in nodes:
                w = float(next(f))
                assert math.isfinite(w) and w >= 0 and w == weights[page]
        total = 0
        for i in range(3):
            mask = keep[i, u] & keep[i + 1, v]
            a, b = u[mask], v[mask]
            # Chunk parsing does not construct a second full text copy.
            for start in range(0, len(a), 100000):
                end = min(start + 100000, len(a))
                lines = list(itertools.islice(f, end-start))
                assert len(lines) == end-start
                triples = np.fromstring(''.join(lines), sep=' ', dtype=np.int64).reshape(-1, 3)
                assert triples.shape == (end-start, 3)
                assert np.all(triples[:, 0] == i)
                assert np.array_equal(triples[:, 1], maps[i, a[start:end]])
                assert np.array_equal(triples[:, 2], maps[i+1, b[start:end]])
                x = ids[i][triples[:, 1]]
                y = ids[i+1][triples[:, 2]]
                touched[i, x] = True
                touched[i+1, y] = True
                forward[i+1, y[forward[i, x]]] = True
            observed.append((a, b))
            total += len(a)
        assert m == total and not f.read().strip()
    backward[3] = keep[3]
    for i in (2, 1, 0):
        a, b = observed[i]
        backward[i, a[backward[i+1, b]]] = True
    assert np.array_equal(touched, keep)
    assert np.array_equal(forward & backward, core)
    # Strictly increasing base pair IDs imply unique exported edges at each interface.
    keys = u * n + v
    assert np.all(keys[1:] > keys[:-1])
    return dict(passed=True, isolated_nodes=0, duplicate_edges=0,
                checks=['exact streamed export readback', 'local IDs and weights',
                        'independent forward/backward reachability', 'no isolated states',
                        'unique edges', 'core neighbors preserved'], algorithm_benchmarks_run=False)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input', type=Path, default=ROOT / 'datasets/Wikipedia_Clickstream/clickstream-enwiki-2026-05.tsv.gz')
    p.add_argument('--output', type=Path, default=ROOT / 'datasets_preprocessed/Wikipedia_Clickstream')
    args = p.parse_args()
    if args.output.exists():
        p.error('Output exists: choose a new directory')
    page_ids, titles = {}, []
    us, vs, ns = array('q'), array('q'), array('q')
    records, clicks = Counter(), Counter()
    def pid(title):
        value = page_ids.get(title)
        if value is None:
            value = len(titles)
            titles.append(title)
            page_ids[title] = value
        return value
    with gzip.open(args.input, 'rt', encoding='utf-8', errors='strict') as f:
        for line in f:
            prev, curr, typ, text = line.rstrip('\n').split('\t')
            count = int(text)
            records['raw'] += 1
            clicks['raw'] += count
            if typ not in ('link', 'external', 'other'):
                raise ValueError('Unknown relation type')
            if count <= 0:
                reason = 'excluded_nonpositive'
            elif typ != 'link':
                reason = f'excluded_{typ}'
            elif not prev or not curr or prev in PSEUDO or curr in PSEUDO:
                reason = 'excluded_pseudo_or_missing_title'
            elif prev == curr:
                reason = 'excluded_self_transition'
            else:
                reason = 'accepted_link'
                us.append(pid(prev)); vs.append(pid(curr)); ns.append(count)
            records[reason] += 1
            clicks[reason] += count
    n = len(titles)
    del page_ids
    if not n:
        raise ValueError('No valid page links')
    print('Raw scan complete:', dict(records), 'pages:', n, flush=True)
    u, v, counts = aggregate(np.asarray(us), np.asarray(vs), np.asarray(ns), n)
    del us, vs, ns
    assert int(counts.sum()) == clicks['accepted_link']
    inflow, outflow = np.zeros(n, np.int64), np.zeros(n, np.int64)
    np.add.at(outflow, u, counts)
    np.add.at(inflow, v, counts)
    weights = np.array([math.log1p(int(a)+int(b))/4 for a, b in zip(inflow, outflow)])
    core, keep = position_masks(u, v, n)
    ids = [np.flatnonzero(k) for k in keep]
    maps = np.full((4, n), -1, np.int64)
    for i, pages in enumerate(ids):
        maps[i, pages] = np.arange(len(pages))
    interfaces, interface_clicks = [], []
    represented = np.zeros(len(u), bool)
    for i in range(3):
        mask = keep[i, u] & keep[i+1, v]
        assert np.all(mask[core[i, u] | core[i+1, v]])
        interfaces.append(int(mask.sum()))
        interface_clicks.append(int(counts[mask].sum()))
        represented |= mask
    print('Graph size:', list(map(len, ids)), 'edges:', interfaces, flush=True)
    args.output.mkdir(parents=True, exist_ok=False)
    graph = args.output / 'graph_ndrs_local.txt'
    with graph.open('x') as f:
        f.write('-1\n4\n' + ''.join(f'{len(x)}\n' for x in ids) + f'{sum(interfaces)}\n')
        for pages in ids:
            for page in pages:
                f.write(f'{weights[page]:.17g}\n')
        for i in range(3):
            mask = keep[i, u] & keep[i+1, v]
            for a, b in zip(maps[i, u[mask]], maps[i+1, v[mask]]):
                f.write(f'{i} {a} {b}\n')
    print('Graph exported; writing maps and retained base click counts', flush=True)
    with (args.output / 'pages.csv').open('x', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['page_id', 'title', 'incoming_clicks', 'outgoing_clicks', 'state_weight'])
        writer.writerows((i, title, inflow[i], outflow[i], format(weights[i], '.17g')) for i, title in enumerate(titles))
    for i, pages in enumerate(ids):
        with (args.output / f'nodes_layer_{i}.csv').open('x', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['layer', 'local_id', 'page_id', 'core'])
            writer.writerows((i, j, page, bool(core[i, page])) for j, page in enumerate(pages))
    with gzip.open(args.output / 'base_link_edges.csv.gz', 'wt', encoding='utf-8', compresslevel=1, newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['source_page_id', 'target_page_id', 'monthly_clicks'])
        writer.writerows(zip(u, v, counts))
    print('Verifying exported graph', flush=True)
    validation = verify(graph, ids, maps, core, keep, u, v, weights)
    audit = dict(raw_records=records, raw_clicks=clicks, base_pages=n, base_edges=len(u),
                 duplicate_link_records_aggregated=records['accepted_link']-len(u),
                 expanded_states_before_pruning=4*n, expanded_edges_before_pruning=3*len(u),
                 layer_sizes=list(map(len, ids)), nodes=int(keep.sum()), edges=sum(interfaces),
                 interface_edges=interfaces, interface_clicks_model_copies=interface_clicks,
                 core_by_layer=[int(x.sum()) for x in core], core_nodes=int(core.sum()),
                 context_nodes=int(keep.sum()-core.sum()), isolated_nodes=0,
                 distinct_retained_pages=int(keep.any(axis=0).sum()),
                 distinct_represented_base_edges=int(represented.sum()),
                 distinct_represented_clicks=int(counts[represented].sum()),
                 weight_max=float(weights.max()))
    manifest = dict(input=str(args.input.resolve()), input_sha256=digest(args.input),
                    generator_sha256=digest(Path(__file__)), graph_sha256=digest(graph),
                    semantic_reference='https://meta.wikimedia.org/wiki/Research:Wikipedia_clickstream',
                    month_from_filename='2026-05', language='enwiki',
                    node_identity='(position 0..3, exact UTF-8 page title); IDs assigned in first valid occurrence order',
                    filtering='positive link records, exclude known pseudo titles and self transitions; duplicate pairs summed',
                    layers='four modeled browsing positions, not observed sessions or chronological windows',
                    weight='ln(1+incoming+outgoing valid monthly link clicks)/4, frozen before pruning',
                    pruning='induced G[R union N_G(R)] relative to full position-expanded graph',
                    same_page_multiple_positions_allowed=True,
                    edge_click_counts_used_by_ndrs=False, validation=validation)
    for name, data in [('audit.json', audit), ('manifest.json', manifest), ('validation.json', validation)]:
        (args.output / name).write_text(json.dumps(data, indent=2) + '\n')
    print(json.dumps(audit, indent=2), flush=True)


if __name__ == '__main__':
    main()
