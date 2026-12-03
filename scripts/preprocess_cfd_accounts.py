"""Build a three-layer account-role CFD graph without changing reference weights."""
import argparse
from collections import Counter, defaultdict
import csv
from decimal import Decimal
import hashlib
import json
import math
from pathlib import Path
import struct


def f32(value):
    return struct.unpack('f', struct.pack('f', float(value)))[0]


def aggregate(rows):
    incoming, outgoing = {}, defaultdict(float)
    pairs = {}
    skipped = []
    for row in rows:
        if not row['account'].strip() or not row['bank'].strip():
            skipped.append(row['trans_id'])
            continue
        middle = str(int(row['account_id']))
        external = (row['bank'].strip(), str(int(row['account'])))
        amount, balance = f32(row['amount']), f32(row['balance'])
        assert math.isfinite(amount) and amount >= 0 and math.isfinite(balance)
        if row['operation'] == 'PREVOD Z UCTU':
            incoming[middle] = incoming[middle] + amount if middle in incoming else balance
            edge = (0, external, middle)
        elif row['operation'] == 'PREVOD NA UCET':
            outgoing[middle] += amount
            edge = (1, middle, external)
        else:
            raise ValueError('Unexpected operation: '+row['operation'])
        if edge not in pairs:
            pairs[edge] = [0, Decimal(0)]
        pairs[edge][0] += 1
        pairs[edge][1] += Decimal(row['amount'])
    retained = {v for v in incoming if incoming[v] > 0 and outgoing[v] > 0}
    pairs = {edge: stats for edge,stats in pairs.items() if edge[2 if edge[0]==0 else 1] in retained}
    weights = {v: float(format(outgoing[v]/incoming[v], '.6g')) for v in retained}
    return pairs, weights, incoming, outgoing, skipped


def read_graph(path):
    tokens = iter(path.read_text().split())
    assert int(next(tokens)) == -1 and int(next(tokens)) == 3
    sizes = [int(next(tokens)) for _ in range(3)]
    m = int(next(tokens))
    weights = {(l,i):float(next(tokens)) for l,size in enumerate(sizes) for i in range(size)}
    edges = [tuple(int(next(tokens)) for _ in range(3)) for _ in range(m)]
    assert next(tokens,None) is None and len(set(edges)) == m
    adj = {v:set() for v in weights}
    for l,u,v in edges:
        a,b=(l,u),(l+1,v)
        assert a in adj and b in adj
        adj[a].add(b); adj[b].add(a)
    assert all(adj.values()) and all(math.isfinite(w) and w>=0 for w in weights.values())
    assert all(any(u[0]==0 for u in adj[v]) and any(u[0]==2 for u in adj[v]) for v in weights if v[0]==1)
    remaining=set(weights); comps=[]
    while remaining:
        start=remaining.pop(); stack=[start]; count=0
        while stack:
            v=stack.pop();count+=1
            for u in adj[v]:
                if u in remaining: remaining.remove(u);stack.append(u)
        comps.append(count)
    return sizes,weights,edges,adj,comps


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--source',type=Path,default=Path('datasets_preprocessed/CFD/reference/trans_filtered.csv'))
    ap.add_argument('--reference',type=Path,default=Path('datasets_preprocessed/CFD/graph_ndrs_local.txt'))
    ap.add_argument('--output',type=Path,default=Path('datasets_preprocessed/CFD_accounts_20261126'))
    args=ap.parse_args()
    with args.source.open() as f:
        rows=list(csv.DictReader(f,delimiter=';'))
    pairs,weights,incoming,outgoing,skipped=aggregate(rows)
    layers=[sorted({e[1] for e in pairs if e[0]==0}),sorted(weights,key=int),sorted({e[2] for e in pairs if e[0]==1})]
    maps=[{v:i for i,v in enumerate(layer)} for layer in layers]
    edges=sorted((l,maps[l][u],maps[l+1][v],count,amount) for (l,u,v),(count,amount) in pairs.items())
    old_sizes,old_w,old_edges,_,_=read_graph(args.reference)
    assert Counter(weights.values())==Counter(w for (l,i),w in old_w.items() if l==1), 'Reference weights differ'
    assert sum(e[3] for e in edges)==len(old_edges), 'Retained transactions differ'
    assert [sum(e[3] for e in edges if e[0]==l) for l in (0,1)] == [sum(e[0]==l for e in old_edges) for l in (0,1)]
    args.output.mkdir(parents=True,exist_ok=False)
    graph=args.output/'graph_ndrs_local.txt'
    with graph.open('x') as f:
        f.write('-1\n3\n'+''.join(f'{len(layer)}\n' for layer in layers)+f'{len(edges)}\n')
        for l,layer in enumerate(layers):
            for v in layer: f.write(f'{weights[v] if l==1 else 0:.17g}\n')
        for l,u,v,_,_ in edges: f.write(f'{l} {u} {v}\n')
    with (args.output/'node_mapping.csv').open('x',newline='') as f:
        writer=csv.writer(f);writer.writerow(['layer','local_id','namespace','bank_code','account_number','weight','moneyIn','moneyOut'])
        for l,layer in enumerate(layers):
            for i,v in enumerate(layer):
                writer.writerow([l,i,'internal' if l==1 else 'external','' if l==1 else v[0],v if l==1 else v[1],weights[v] if l==1 else 0,incoming[v] if l==1 else '',outgoing[v] if l==1 else ''])
    with (args.output/'edge_attributes.csv').open('x',newline='') as f:
        writer=csv.writer(f);writer.writerow(['source_layer','source_local_id','target_local_id','transfer_count','total_amount'])
        writer.writerows(edges)
    with (args.output/'transaction_mapping.csv').open('x',newline='') as f:
        writer=csv.writer(f);writer.writerow(['trans_id','source_layer','source_local_id','target_local_id'])
        for row in rows:
            if not row['account'].strip() or not row['bank'].strip():continue
            mid=str(int(row['account_id']));ext=(row['bank'].strip(),str(int(row['account'])))
            if mid not in weights:continue
            l=0 if row['operation']=='PREVOD Z UCTU' else 1
            writer.writerow([row['trans_id'],l,maps[0][ext] if l==0 else maps[1][mid],maps[1][mid] if l==0 else maps[2][ext]])
    sizes,w,parsed,adj,comps=read_graph(graph)
    assert parsed==[e[:3] for e in edges]
    manifest=dict(source=str(args.source.resolve()),source_sha256=hashlib.sha256(args.source.read_bytes()).hexdigest(),
        graph_sha256=hashlib.sha256(graph.read_bytes()).hexdigest(),generator_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        layers=sizes,nodes=sum(sizes),edges=len(edges),interface_edges=[sum(e[0]==l for e in edges) for l in (0,1)],
        original_layers=old_sizes,original_edges=len(old_edges),retained_transfers=sum(e[3] for e in edges),
        raw_rows=len(rows),missing_counterparty_rows=skipped,components=len(comps),largest_component_nodes=max(comps),
        shared_source_accounts=sum(len(adj[(0,i)])>1 for i in range(sizes[0])),
        shared_target_accounts=sum(len(adj[(2,i)])>1 for i in range(sizes[2])),
        external_accounts_in_both_roles=len(set(layers[0])&set(layers[2])),
        all_nodes_on_complete_paths=True,no_isolated_nodes=True,no_parallel_edges=True,reference_weight_multiset_matches=True,
        weight_ranges=[[min(w[(l,i)] for i in range(s)),max(w[(l,i)] for i in range(s))] for l,s in enumerate(sizes)],
        identity='External identity = (bank, account); internal identity = account_id in a separate namespace. Nodes are layer-specific account roles.',
        weights='V0 and V2 zero. V1 preserves reference file order, float32 monetary parsing, first incoming balance initialization, and six-significant-digit output.',
        edge_attributes='Repeated transfers aggregated by account pair. Amounts summed with decimal arithmetic; algorithm edges remain unweighted.',
        scope='New standalone dataset. No old data, experiments, or manuscript figures replaced.')
    (args.output/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps(manifest,indent=2))


if __name__=='__main__':main()
