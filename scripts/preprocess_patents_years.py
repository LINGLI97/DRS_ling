"""Build four grant-year patent layers without changing historical data."""
import argparse
from collections import Counter
import csv
import json
import math
from pathlib import Path

from preprocess_aml_usd import digest

ROOT = Path(__file__).resolve().parents[1]
BANDS = ((1963, 1974), (1975, 1984), (1985, 1994), (1995, 1999))


def layer(year):
    return next((i for i, (a, b) in enumerate(BANDS) if a <= year <= b), None)


def prune(edges):
    forward = {u for u, v in edges[0]}
    for pairs in edges:
        forward.update(v for u, v in pairs if u in forward)
    backward = {v for u, v in edges[-1]}
    for pairs in reversed(edges):
        backward.update(u for u, v in pairs if v in backward)
    core = forward & backward
    if not core:
        raise ValueError('No complete path: reassess year bands')
    keep = set(core)
    for pairs in edges:
        for u, v in pairs:
            if u in core or v in core:
                keep.update((u, v))
    retained = [{(u, v) for u, v in pairs if u in keep and v in keep} for pairs in edges]
    return core, keep, retained


def verify(graph, layers, meta, expected, core):
    """Read emitted input back, verify local IDs, weights, edges and reachability."""
    observed = [set() for _ in range(3)]
    touched = set()
    with graph.open() as f:
        assert int(next(f)) == -1 and int(next(f)) == 4
        sizes = [int(next(f)) for _ in range(4)]
        assert sizes == list(map(len, layers))
        count = int(next(f))
        for nodes in layers:
            for pid in nodes:
                w = float(next(f))
                assert math.isfinite(w) and w >= 0
                assert w == math.log1p(meta[pid][1])
        for _ in range(count):
            k, a, b = map(int, next(f).split())
            assert 0 <= k < 3 and 0 <= a < sizes[k] and 0 <= b < sizes[k + 1]
            u, v = layers[k][a], layers[k + 1][b]
            assert meta[u][0] < meta[v][0]
            assert (u, v) not in observed[k]
            observed[k].add((u, v))
            touched.update((u, v))
        assert not f.read().strip()
    assert observed == expected
    assert touched == set().union(*map(set, layers))
    new_core, _, _ = prune(observed)
    assert new_core == core
    return dict(passed=True, isolated_nodes=0, duplicate_edges=0,
                checks=['exact readback', 'local IDs', 'chronological adjacent layers',
                        'weights from raw CRECEIVE', 'core reachability unchanged',
                        'all core neighbors preserved before export'],
                algorithm_benchmarks_run=False)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=ROOT / 'datasets/Patents')
    p.add_argument('--output', type=Path, default=ROOT / 'datasets_preprocessed/Patents')
    args = p.parse_args()
    if args.output.exists():
        p.error('Output exists; choose a new directory')
    meta, counts, years = {}, Counter(), Counter()
    attrs, citations = args.source / 'apat63_99.txt', args.source / 'cit-Patents.txt'
    with attrs.open(newline='') as f:
        for r in csv.DictReader(f):
            counts['metadata_rows'] += 1
            pid = int(r['PATENT'])
            if pid in meta:
                raise ValueError('Duplicate patent metadata')
            if not r['GYEAR'] or not r['CRECEIVE']:
                counts['metadata_missing_year_or_citations'] += 1
                continue
            year, cr = int(r['GYEAR']), int(r['CRECEIVE'])
            assert cr >= 0
            meta[pid] = (year, cr, r['CAT'])
            years[year] += 1
            counts['metadata_true_zero_citations'] += cr == 0
    print('Metadata read:', len(meta), 'years:', dict(sorted(years.items())), flush=True)
    edges = [set() for _ in range(3)]
    cross = Counter()
    with citations.open() as f:
        for line in f:
            if not line.strip() or line.startswith('#'):
                continue
            new, old = map(int, line.split())
            counts['raw_edges'] += 1
            if new == old:
                counts['excluded_self'] += 1
                continue
            if new not in meta or old not in meta:
                counts['excluded_missing_metadata'] += 1
                continue
            yo, yn = meta[old][0], meta[new][0]
            if yo > yn:
                counts['excluded_reverse_year'] += 1
                continue
            a, b = layer(yo), layer(yn)
            if a is None or b is None:
                counts['excluded_outside_year_bands'] += 1
                continue
            cross[f'{a}->{b}'] += 1
            if a == b:
                counts['excluded_same_layer'] += 1
            elif b != a + 1:
                counts['excluded_skipping_layers'] += 1
            elif (old, new) in edges[a]:
                counts['excluded_duplicate_adjacent'] += 1
            else:
                edges[a].add((old, new))
    print('Edges scanned:', dict(counts), 'interfaces:', list(map(len, edges)), flush=True)
    core, keep, retained = prune(edges)
    for pairs, final in zip(edges, retained):
        assert all((u, v) in final for u, v in pairs if u in core or v in core)
    layers = [sorted(v for v in keep if layer(meta[v][0]) == i) for i in range(4)]
    index = {v: j for nodes in layers for j, v in enumerate(nodes)}
    assert all(any(v in core for v in nodes) for nodes in layers)
    # Disjoint-set weak component sizes, without building another adjacency list.
    parent = {v: v for v in keep}
    def find(v):
        while v != parent[v]:
            parent[v] = parent[parent[v]]
            v = parent[v]
        return v
    for pairs in retained:
        for u, v in pairs:
            a, b = find(u), find(v)
            parent[a] = b
    components = Counter(find(v) for v in keep)
    args.output.mkdir(parents=True, exist_ok=False)
    graph = args.output / 'graph_ndrs_local.txt'
    with graph.open('x') as f:
        f.write('-1\n4\n' + ''.join(f'{len(s)}\n' for s in layers) + f'{sum(map(len, retained))}\n')
        for nodes in layers:
            for v in nodes:
                f.write(f'{math.log1p(meta[v][1]):.17g}\n')
        for i, pairs in enumerate(retained):
            for u, v in sorted(pairs):
                f.write(f'{i} {index[u]} {index[v]}\n')
    for i, nodes in enumerate(layers):
        with (args.output / f'nodes_layer_{i}.csv').open('x', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['layer', 'local_id', 'patent', 'grant_year', 'creceive', 'category', 'core', 'weight'])
            writer.writerows((i, index[v], v, *meta[v], v in core, format(math.log1p(meta[v][1]), '.17g')) for v in nodes)
    audit = dict(counts=counts, metadata_years=years, year_layer_edge_counts=cross,
                 year_bands=BANDS, prepruning_interface_edges=list(map(len, edges)),
                 layer_sizes=list(map(len, layers)), nodes=len(keep), edges=sum(map(len, retained)),
                 interface_edges=list(map(len, retained)), core_nodes=len(core),
                 core_by_layer=[sum(v in core for v in nodes) for nodes in layers],
                 context_nodes=len(keep-core), components=len(components),
                 largest_component=max(components.values()), isolated_nodes=0,
                 positive_weight_nodes=sum(meta[v][1] > 0 for v in keep))
    validation = verify(graph, layers, meta, retained, core)
    manifest = dict(inputs={str(x.resolve()): digest(x) for x in (attrs, citations)},
                    generator_sha256=digest(Path(__file__)), graph_sha256=digest(graph),
                    year_field='GYEAR (grant year), never APPYEAR', year_bands=BANDS,
                    direction='cited old patent -> citing newer patent; actual citations only',
                    weight='ln(1+CRECEIVE), NBER raw attribute, fixed before filtering; retrospective, not predictive',
                    missing_policy='exclude missing metadata/year/CRECEIVE, never impute as zero',
                    pruning='induced G[R union N_G(R)], relative to year-adjacent graph G',
                    category_used_for_construction=False, validation=validation)
    for name, data in [('audit.json', audit), ('manifest.json', manifest), ('validation.json', validation)]:
        (args.output / name).write_text(json.dumps(data, indent=2) + '\n')
    print(json.dumps(audit, indent=2), flush=True)


if __name__ == '__main__':
    main()
