"""Independent saved-file checks for the USD BFS dataset."""
import argparse
from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path


def main():
    p = argparse.ArgumentParser()
    p.add_argument('directory', type=Path)
    args = p.parse_args()
    root = args.directory
    graph = root / 'graph_ndrs_local.txt'
    tokens = iter(graph.read_text().split())
    assert int(next(tokens)) == -1
    k = int(next(tokens))
    assert k == 4
    sizes = [int(next(tokens)) for _ in range(k)]
    m = int(next(tokens))
    weights = {(l,i):float(next(tokens)) for l in range(k) for i in range(sizes[l])}
    edges = [tuple(int(next(tokens)) for _ in range(3)) for _ in range(m)]
    assert next(tokens,None) is None and len(set(edges)) == m
    degree = Counter()
    fwd = {(0,i) for i in range(sizes[0])}
    bwd = {(3,i) for i in range(sizes[3])}
    by_layer = [[] for _ in range(3)]
    for l,u,v in edges:
        assert 0 <= l < 3 and 0 <= u < sizes[l] and 0 <= v < sizes[l+1]
        degree[(l,u)] += 1
        degree[(l+1,v)] += 1
        by_layer[l].append((u,v))
    for l in range(3):
        fwd.update((l+1,v) for u,v in by_layer[l] if (l,u) in fwd)
    for l in range(2,-1,-1):
        bwd.update((l,u) for u,v in by_layer[l] if (l+1,v) in bwd)
    core = fwd & bwd
    assert core and all(degree[v]>0 for v in weights)
    assert all(math.isfinite(w) and 0 <= w <= 1 for w in weights.values())
    incoming, outgoing = Counter(), Counter()
    attribute_edges = set()
    with (root/'edge_attributes.csv').open() as f:
        for r in csv.DictReader(f):
            l,u,v = [int(r[x]) for x in ('layer','src_local','dst_local')]
            attribute_edges.add((l,u,v))
            incoming[(l+1,v)] += int(r['received_usd_cents'])
            outgoing[(l,u)] += int(r['paid_usd_cents'])
    assert attribute_edges == set(edges)
    identities = set()
    for l in range(4):
        with (root/f'nodes_layer_{l}.csv').open() as f:
            rows = list(csv.DictReader(f))
        assert len(rows) == sizes[l]
        for i,r in enumerate(rows):
            assert int(r['layer']) == l and int(r['local_id']) == i
            key = (r['bank'],r['account'])
            assert key not in identities
            identities.add(key)
            node=(l,i)
            assert (r['core']=='True') == (node in core)
            a,b=int(r['in_received_cents']),int(r['out_paid_cents'])
            expected=min(a,b)/max(a,b) if a and b else 0
            assert math.isclose(weights[node],expected,rel_tol=1e-12,abs_tol=1e-14)
            if node in core:
                assert incoming[node] == a and outgoing[node] == b
    result=dict(passed=True,graph_sha256=hashlib.sha256(graph.read_bytes()).hexdigest(),
                layers=sizes,nodes=len(weights),edges=m,core_nodes=len(core),
                format_valid=True,no_isolated_nodes=True,complete_path_exists=True,
                distinct_bank_account_identities=True,weight_formula_verified=True,
                core_flow_preserved_after_pruning=True,
                note='Independent readback and mapping checks; algorithm benchmarks not run')
    path=root/'validation.json'
    with path.open('x') as f:json.dump(result,f,indent=2)
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    main()
