"""Independently verify serialized AMLSim graph against its source transactions."""
import argparse
from collections import defaultdict
import csv
from decimal import Decimal
import json
import math
from pathlib import Path

ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument('dataset',type=Path)
args = ap.parse_args()
root = args.dataset
conf = json.loads((root/'config.json').read_text())
name,steps = conf['general']['simulation_name'],conf['general']['total_steps']
with (root/'generator'/name/'accounts.csv').open() as f:
    source = {r['ACCOUNT_ID']:r for r in csv.DictReader(f)}
incoming,outgoing = defaultdict(Decimal),defaultdict(Decimal)
expected_edges = set()
with (root/'raw'/name/'tx_log.csv').open() as f:
    for r in csv.DictReader(f):
        u,v,t,amount = r['nameOrig'],r['nameDest'],int(r['step']),Decimal(r['amount'])
        incoming[v] += amount; outgoing[u] += amount
        if amount > 0:
            expected_edges.add((t*3//steps,u,v))
with (root/'node_mapping.csv').open() as f:
    mapping = {(int(r['layer']),int(r['local_id'])):r for r in csv.DictReader(f)}
with (root/'graph_ndrs_local.txt').open() as f:
    assert int(next(f)) == -1
    layers = int(next(f)); assert layers == 4
    sizes = [int(next(f)) for _ in range(layers)]
    edges = int(next(f))
    weights = {(l,i):float(next(f)) for l,size in enumerate(sizes) for i in range(size)}
    assert weights.keys() == mapping.keys()
    for key,weight in weights.items():
        a = mapping[key]['account_id']
        denominator = Decimal(source[a]['INIT_BALANCE']) + (incoming[a] if key[0] else 0)
        assert math.isclose(weight,float(outgoing[a]/denominator),rel_tol=1e-14,abs_tol=1e-15)
        assert int(mapping[key]['is_sar']) == int(source[a]['IS_SAR'].lower()=='true')
    actual_edges = set()
    neighbors = {key:set() for key in mapping}
    forward_edges = defaultdict(list)
    for _ in range(edges):
        l,u,v = map(int,next(f).split())
        a,b = (l,u),(l+1,v)
        assert a in mapping and b in mapping
        actual_edges.add((l,mapping[a]['account_id'],mapping[b]['account_id']))
        neighbors[a].add(b); neighbors[b].add(a)
        forward_edges[a].append(b)
    assert not f.read().strip()
assert len(actual_edges) == edges and actual_edges == expected_edges
assert all(neighbors.values())
path_counts = defaultdict(int,{(0,u):1 for u in range(sizes[0])})
for l in range(layers-1):
    for u in range(sizes[l]):
        for v in forward_edges[l,u]:
            path_counts[v] += path_counts[l,u]
paths = sum(path_counts[3,v] for v in range(sizes[3]))
assert paths > 0
report = dict(passed=True,nodes=sum(sizes),edges=edges,complete_layer_spanning_paths=paths,
              all_positive_transfers_represented=True,weight_formulas_checked=True,
              account_labels_checked=True,isolated_nodes=0,duplicate_edges=0,
              maximum_degree=max(map(len,neighbors.values())))
(root/'validation.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
