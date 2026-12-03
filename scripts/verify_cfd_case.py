"""Independent source readback for a CFD showcase and its solver output."""
import argparse,json,math
from pathlib import Path
from fullgraph_12h import ROOT,validate,digest,save

def read(path):
    tokens=iter(path.read_text().split());assert int(next(tokens))==-1
    k=int(next(tokens));sizes=[int(next(tokens)) for _ in range(k)];m=int(next(tokens))
    w={(l,i):float(next(tokens)) for l in range(k) for i in range(sizes[l])}
    e={(int(next(tokens)),int(next(tokens)),int(next(tokens))) for _ in range(m)}
    assert len(e)==m and next(tokens,None) is None
    return sizes,w,e
p=argparse.ArgumentParser();p.add_argument('run',type=Path);a=p.parse_args()
r=json.loads((a.run/'result.json').read_text())
source=ROOT/'datasets_preprocessed/CFD/graph_ndrs_local.txt';graph=a.run.parent/'graph_ndrs_local.txt'
sz,w,e=read(graph);ss,sw,se=read(source)
mapping={(n['layer'],n['local_id']):(n['layer'],n['parent_local_id']) for n in r['nodes']}
reverse={v:k for k,v in mapping.items()}
assert len(mapping)==sum(sz)
assert all(w[k]==sw[v] for k,v in mapping.items())
expected={(l,reverse[l,u][1],reverse[l+1,v][1]) for l,u,v in se if (l,u) in reverse and (l+1,v) in reverse}
assert e==expected
check=validate(graph,a.run/'solution.txt');assert check['validation_passed']
S={tuple(map(int,s.split())) for s in (a.run/'solution.txt').read_text().splitlines()[4:] if s.strip()}
assert S=={(n['layer'],n['local_id']) for n in r['selected_nodes']}
adj={x:set() for x in w}
for l,u,v in e:adj[l,u].add((l+1,v));adj[l+1,v].add((l,u))
assert all(w[x]==0 and len(adj[x])==1 for x in w if x[0]!=1)
assert all(any(y[0]==0 for y in adj[x]) and any(y[0]==2 for y in adj[x]) for x in w if x[0]==1)
opt=max(w[x]/(len(adj[x])+1) for x in w if x[0]==1)
paths=sum(sum(y in S and y[0]==0 for y in adj[x])*sum(y in S and y[0]==2 for y in adj[x]) for x in S if x[0]==1)
sourceS={mapping[x] for x in S};sourceN=set()
for l,u,v in se:
    if (l,u) in sourceS:sourceN.add((l+1,v))
    if (l+1,v) in sourceS:sourceN.add((l,u))
assert sum(sz)>=80 and 8<=len(S)<=20 and paths>1
assert math.isclose(opt,check['recomputed_objective'],rel_tol=1e-10)
record=dict(weights_match_source_exactly=True,exact_induced_edges_match_source=True,
    source_sha256=digest(source),sample_sha256=digest(graph),solution_sha256=digest(a.run/'solution.txt'),
    input_nodes=sum(sz),input_edges=len(e),selected_nodes=len(S),complete_paths=paths,
    selected_layer_sizes=[sum(x[0]==l for x in S) for l in range(3)],
    zero_weight_endpoints=True,objective=check['recomputed_objective'],analytic_optimum=opt,is_optimal=True,
    proof='Each component has one positive center and zero-weight degree-one leaves. Any feasible choice through center c has numerator w(c) and denominator degree(c)+1. Across components objectives combine as a denominator-weighted average.',
    full_dataset_neighbor_count=len(sourceN),full_dataset_objective=sum(w[x] for x in S)/len(sourceN),
    solver=r['method'],no_postprocessing=True)
save(a.run/'independent_audit.json',record);print(json.dumps(record))
