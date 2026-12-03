"""Independent full-source and exhaustive verification of two shortlisted cases."""
from pathlib import Path
from itertools import islice
import json
import math
import argparse
import numpy as np
from fullgraph_12h import save, digest

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'build/case-studies/positive-real-20261121'
def audit(dataset,number,case_dir=None):
    case=case_dir or BASE/dataset/f'case_{number:05d}'
    r=json.loads((case/'result.json').read_text())
    source=ROOT/'datasets_preprocessed'/dataset/'graph_ndrs_local.txt'
    keys=[(x['layer'],x['local_id']) for x in r['nodes']];index={x:i for i,x in enumerate(keys)}
    gids=np.array([x['parent_global_id'] for x in r['nodes']],dtype=np.int64)
    parents={int(g):i for i,g in enumerate(gids)}
    mapped_edges={(index[l,a],index[l+1,b]) for l,a,b in r['edges']}
    matched=set();degrees={i:set() for i in range(len(gids))}
    with source.open() as f:
        assert int(next(f))==-1
        k=int(next(f));sizes=[int(next(f)) for _ in range(k)];m=int(next(f));off=np.r_[0,np.cumsum(sizes)]
        w=np.fromiter(islice(f,int(off[-1])),dtype=float,count=int(off[-1]))
        for i,node in enumerate(r['nodes']):
            assert gids[i]==off[node['layer']]+node['parent_local_id']
            assert w[gids[i]]==node['weight']>0
        percentiles=[]
        for l in range(k):
            values=w[off[l]:off[l+1]]
            threshold=min(n['weight'] for n in r['selected_nodes'] if n['layer']==l)
            percentiles.append(float(np.count_nonzero(values<=threshold)/len(values)))
        mask=np.zeros(len(w),bool);mask[gids]=True
        for start in range(0,m,1000000):
            e=np.loadtxt(f,dtype=np.int32,max_rows=min(1000000,m-start),ndmin=2)
            u=off[e[:,0]]+e[:,1];v=off[e[:,0]+1]+e[:,2]
            keep=mask[u]&mask[v]
            matched.update((parents[int(a)],parents[int(b)]) for a,b in zip(u[keep],v[keep]))
            # Original-neighborhood diagnostics kept separate from sampled-input objective.
            for a,b in zip(u[mask[u]],v[mask[u]]):degrees[parents[int(a)]].add(int(b))
            for a,b in zip(u[mask[v]],v[mask[v]]):degrees[parents[int(b)]].add(int(a))
    assert mapped_edges==matched, 'Not the exact node-induced subgraph'
    n=len(keys);W=[x['weight'] for x in r['nodes']];pred=[set() for _ in keys];succ=[set() for _ in keys]
    for a,b in matched:succ[a].add(b);pred[b].add(a)
    neighbors=[pred[i]|succ[i] for i in range(n)]
    def feasible(S):return all((keys[i][0]==0 or bool(pred[i]&S)) and (keys[i][0]==k-1 or bool(succ[i]&S)) for i in S)
    def value(S):return math.fsum(W[i] for i in S)/len(set().union(*(neighbors[i] for i in S)))
    best=-1;bestsets=[];best_unconstrained=-1;unconstrained=None;count=0
    exhaustive=n<=20
    for bits in range(1,(1<<n) if exhaustive else 1):
        S={i for i in range(n) if bits>>i&1};v=value(S)
        if v>best_unconstrained:best_unconstrained=v;unconstrained=S
        if not feasible(S):continue
        count+=1
        if v>best+1e-12:best=v;bestsets=[sorted(S)]
        elif math.isclose(v,best,abs_tol=1e-12,rel_tol=0):bestsets.append(sorted(S))
    S={index[x['layer'],x['local_id']] for x in r['selected_nodes']}
    assert feasible(S)
    val=value(S);assert math.isclose(val,r['validation']['recomputed_objective'],rel_tol=1e-12)
    complete=[]
    def walk(p):
        if keys[p[-1]][0]==k-1:complete.append(p);return
        for y in sorted(succ[p[-1]]):walk(p+[y])
    for i in range(n):
        if keys[i][0]==0:walk([i])
    bestpath=max(complete,key=lambda p:value(set(p)))
    paths=[p for p in complete if set(p)<=S]
    assert len(paths)==r['complete_paths']
    full_neighbors=set().union(*(degrees[i] for i in S))
    record=dict(source_graph_sha256=digest(source),sample_sha256=digest(case/'graph_ndrs_local.txt'),
        weights_match_source_exactly=True,exact_induced_edges_match_source=True,
        all_input_weights_positive=True,all_output_weights_positive=True,
        selected_nodes=len(S),selected_layer_sizes=r['selected_layer_sizes'],selected_paths=len(paths),
        tested_nonempty_subsets=(1<<n)-1 if exhaustive else 0,feasible_subsets=count if exhaustive else None,exhaustive_optimal_objective=best if exhaustive else None,
        optimal_selected_sets=[[keys[i] for i in s] for s in bestsets],dpa_is_optimal=math.isclose(val,best,abs_tol=1e-12,rel_tol=0) if exhaustive else None,
        input_nodes=n,input_output_node_ratio=n/len(S),
        dpa_objective=val,total_selected_weight=math.fsum(W[i] for i in S),
        best_input_path_objective=value(set(bestpath)),best_input_path=[keys[i] for i in bestpath],
        selected_paths_local=[ [keys[i] for i in p] for p in paths],
        unconstrained_best_objective=best_unconstrained if exhaustive else None,unconstrained_best_set=[keys[i] for i in sorted(unconstrained)] if exhaustive else None,
        unconstrained_best_is_reachable=feasible(unconstrained) if exhaustive else None,
        selected_minimum_weight_percentile_in_each_full_layer=percentiles,
        full_dataset_neighbor_count=len(full_neighbors),full_dataset_objective=math.fsum(W[i] for i in S)/len(full_neighbors),
        reported_objective_scope='The sampled input subgraph, not the full dataset')
    save(case/'independent_audit.json',record)
    print(dataset,json.dumps(record),flush=True)

parser=argparse.ArgumentParser()
parser.add_argument('--base',type=Path,default=BASE)
parser.add_argument('--dataset',choices=['Patents','Wikipedia_Clickstream'])
parser.add_argument('--case',type=int)
parser.add_argument('--case-dir',type=Path)
args=parser.parse_args()
BASE=args.base
if args.dataset:
    if args.case is None and args.case_dir is None:parser.error('--case or --case-dir is required with --dataset')
    audit(args.dataset,args.case,args.case_dir)
    raise SystemExit(0)
for dataset,c in [('Patents',23),('Wikipedia_Clickstream',229)]:audit(dataset,c)
finance={}
for dataset in ['CFD','AML','XBlock-ETH']:
    p=ROOT/'datasets_preprocessed'/dataset/'graph_ndrs_local.txt'
    with p.open() as f:
        assert int(next(f))==-1
        k=int(next(f));sizes=[int(next(f)) for _ in range(k)];m=int(next(f));off=np.r_[0,np.cumsum(sizes)]
        w=np.fromiter(islice(f,int(off[-1])),dtype=float,count=int(off[-1]))
    finance[dataset]=dict(input=str(p),layer_sizes=sizes,
       ranges=[[float(w[off[l]:off[l+1]].min()),float(w[off[l]:off[l+1]].max())] for l in range(k)],
       positive_counts=[int(np.count_nonzero(w[off[l]:off[l+1]]>0)) for l in range(k)],
       possible_nonzero_complete_path=bool(all(np.any(w[off[l]:off[l+1]]>0) for l in range(k))))
save(BASE/'financial_zero_weight_audit.json',finance)
print('financial audit',json.dumps(finance),flush=True)
