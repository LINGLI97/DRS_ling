"""Search original CFD component unions; retain unmodified solver outputs."""
import argparse
from collections import defaultdict
from itertools import islice
import math
import os
from pathlib import Path
import shutil
import subprocess
import numpy as np
from fullgraph_12h import ROOT, digest, save, validate

p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True)
p.add_argument('--runs',type=int,default=100);p.add_argument('--seed',type=int,default=20261122)
p.add_argument('--sample-transfers',action='store_true',help='Sample actual transfer nodes per account; preserve induced edges and original weights')
a=p.parse_args();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
source=ROOT/'datasets_preprocessed/CFD/graph_ndrs_local.txt'
with source.open() as f:
    assert int(next(f))==-1
    k=int(next(f));assert k==3
    sizes=[int(next(f)) for _ in range(k)];m=int(next(f));off=np.r_[0,np.cumsum(sizes)]
    w=np.fromiter(islice(f,int(off[-1])),dtype=float)
    edges=np.loadtxt(f,dtype=np.int64,ndmin=2)
assert len(edges)==m
left=defaultdict(list);right=defaultdict(list)
for l,u,v in edges:
    (left[v] if l==0 else right[u]).append(int(u if l==0 else v))
assert sum(map(len,left.values()))==sizes[0] and sum(map(len,right.values()))==sizes[2]
assert len({x for v in left.values() for x in v})==sizes[0]
assert len({x for v in right.values() for x in v})==sizes[2]
assert np.all(w[:off[1]]==0) and np.all(w[off[2]:]==0)
assert all(left[c] and right[c] and w[off[1]+c]>0 for c in range(sizes[1]))
source_left=left;source_right=right
methods={'DPA':'greedySinglePathsNDRSParallel.exe','CGP':'CGPNDRSParallel.exe','RRP':'RRPNDRSParallel.exe'}
for name,binary in methods.items():shutil.copy2(ROOT/'build/bin'/binary,out/f'{name}.exe')
shutil.copy2(__file__,out/'search_source.py')
save(out/'protocol.json',dict(source=str(source),source_sha256=digest(source),seed=a.seed,
    input='Uniform random middle-account permutations; sample transfer nodes on each side' if a.sample_transfers else 'Uniform random middle-account permutations; include complete components until a sampled minimum size is reached',
    input_minimum_nodes=80,output_nodes=[8,20],outer_weights_zero=True,original_weights=True,
    methods={x:digest(out/f'{x}.exe') for x in methods},threads=16,runs=a.runs,
    objective_scope='Sampled input graph' if a.sample_transfers else 'All source neighbors preserved by retaining complete components',
    sample_transfers=a.sample_transfers,transfer_cap_per_side=16 if a.sample_transfers else None,
    source_structure_verified='1496 disjoint three-layer stars; every outer node has exactly one middle neighbor'))
rng=np.random.default_rng(a.seed);summary=[]
for i in range(a.runs):
    left={};right={}
    centers=[];n=0;target=int(rng.choice([80,100,150,300,600,1200]))
    for c in rng.permutation(sizes[1]):
        for dst,src in [(left,source_left),(right,source_right)]:
            count=int(rng.integers(min(4,len(src[c])),min(16,len(src[c]))+1)) if a.sample_transfers else len(src[c])
            dst[c]=sorted(map(int,rng.choice(src[c],count,replace=False))) if a.sample_transfers else src[c]
        centers.append(int(c));n+=1+len(left[c])+len(right[c])
        if n>=target:break
    groups=[sorted(x for c in centers for x in left[c]),sorted(centers),sorted(x for c in centers for x in right[c])]
    maps=[{x:j for j,x in enumerate(g)} for g in groups]
    es=[(0,maps[0][x],maps[1][c]) for c in centers for x in left[c]]+[(1,maps[1][c],maps[2][x]) for c in centers for x in right[c]]
    chosen_centers=set(centers)
    exact={(int(l),maps[l][int(u)],maps[l+1][int(v)]) for l,u,v in edges if int(u) in maps[l] and int(v) in maps[l+1]}
    assert set(es)==exact
    case=out/f'case_{i:05d}';case.mkdir();graph=case/'graph_ndrs_local.txt'
    with graph.open('x') as f:
        f.write('\n'.join(map(str,[-1,k,*map(len,groups),len(es)]))+'\n')
        for l,g in enumerate(groups):np.savetxt(f,w[off[l]+np.array(g)],fmt='%.17g')
        np.savetxt(f,es,fmt='%d')
    records=[dict(layer=l,local_id=j,parent_local_id=x,parent_global_id=int(off[l]+x),weight=float(w[off[l]+x]),
        metadata=dict(role=['incoming transfer','middle account','outgoing transfer'][l],source_local_id=x)) for l,g in enumerate(groups) for j,x in enumerate(g)]
    optimum=max(float(w[off[1]+c])/(1+len(left[c])+len(right[c])) for c in centers)
    for method in methods:
        run=case/method;run.mkdir();sol=run/'solution.txt'
        with (run/'run.log').open('x') as log:
            subprocess.run([str(out/f'{method}.exe'),'-i',str(graph),'-o',str(sol)],check=True,timeout=60,
                stdout=log,stderr=subprocess.STDOUT,env=dict(os.environ,OMP_NUM_THREADS='16',OMP_DYNAMIC='FALSE',OMP_WAIT_POLICY='PASSIVE'))
        check=validate(graph,sol);assert check['validation_passed']
        lines=sol.read_text().splitlines();S={tuple(map(int,s.split())) for s in lines[4:] if s.strip()}
        selected=[x for x in records if (x['layer'],x['local_id']) in S]
        paths=sum(sum((0,maps[0][u]) in S for u in left[c])*sum((2,maps[2][v]) in S for v in right[c]) for c in centers if (1,maps[1][c]) in S)
        middle=[x for x in selected if x['layer']==1]
        result=dict(method=method,k=k,input_nodes=n,input_edges=len(es),input_layer_sizes=list(map(len,groups)),
            input_weight_ranges=[[float(min(w[off[l]+np.array(g)])),float(max(w[off[l]+np.array(g)]))] for l,g in enumerate(groups)],
            nodes=records,edges=es,selected_nodes=selected,selected_layer_sizes=[sum(x[0]==l for x in S) for l in range(k)],
            selected_edges=[e for e in es if (e[0],e[1]) in S and (e[0]+1,e[2]) in S],complete_paths=paths,
            validation=check,total_selected_weight=math.fsum(x['weight'] for x in selected),solve_seconds=float(lines[1].split(':')[1]),
            analytic_optimum=optimum,is_optimal=math.isclose(check['recomputed_objective'],optimum,rel_tol=1e-10),
            middle_weight_percentile=float(min(np.mean(w[off[1]:off[2]]<=x['weight']) for x in middle)),
            input_output_node_ratio=n/len(S),structural_pass=8<=len(S)<=20 and paths>1 and len(middle)==1,
            output_source=f'Unmodified {method} output',weights_match_source_exactly=True,exact_induced_edges_match_source=True,
            full_neighborhood_preserved=not a.sample_transfers,graph_sha256=digest(graph))
        save(run/'result.json',result)
        summary.append(dict(case=case.name,method=method,input_nodes=n,output_nodes=len(S),paths=paths,
            weight=result['total_selected_weight'],percentile=result['middle_weight_percentile'],objective=check['recomputed_objective'],passed=result['structural_pass']))
    save(out/'summary.json',summary)
    if i%10==0:print('inputs',i+1,'passing outputs',sum(r['passed'] for r in summary),flush=True)
save(out/'completed.json',dict(inputs=a.runs,solver_runs=len(summary),passing_outputs=sum(r['passed'] for r in summary)))
print('FINISHED',out,flush=True)
