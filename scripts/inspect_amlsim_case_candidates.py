"""Read-only structural inventory to choose natural case-study inputs."""
import csv
import json
from pathlib import Path
from collections import Counter

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'datasets_preprocessed/AMLSim_20261202'
OUT=ROOT/'build/ndrs-bench/amlsim-case-candidates-20261203'
OUT.mkdir(parents=True,exist_ok=True)
with (DATA/'node_mapping.csv').open() as f:
    rows={(int(r['layer']),int(r['local_id'])):r for r in csv.DictReader(f)}
adj={v:set() for v in rows}; edges=[]
with (DATA/'graph_ndrs_local.txt').open() as f:
    assert int(next(f))==-1
    k=int(next(f)); sizes=[int(next(f)) for _ in range(k)]; m=int(next(f))
    for _ in rows: next(f)
    for _ in range(m):
        l,u,v=map(int,next(f).split()); a,b=(l,u),(l+1,v)
        adj[a].add(b); adj[b].add(a); edges.append((a,b))
remaining=set(rows); components=[]
while remaining:
    seed=min(remaining); remaining.remove(seed); seen={seed}; stack=[seed]
    while stack:
        for v in adj[stack.pop()]:
            if v in remaining: remaining.remove(v); seen.add(v); stack.append(v)
    components.append(seen)
stats=[]
for i,c in enumerate(components):
    core={v for v in c if rows[v]['on_complete_path']=='1'}
    stats.append(dict(id=i,nodes=len(c),edges=sum(len(adj[v]) for v in c)//2,
        layer_sizes=[sum(v[0]==l for v in c) for l in range(4)],
        core_nodes=len(core),sar_nodes=sum(rows[v]['is_sar']=='1' for v in c),
        distinct_accounts=len({rows[v]['account_id'] for v in c}),
        weight=sum(float(rows[v]['weight']) for v in core)))
eligible=[s for s in stats if 8<=s['nodes']<=1000 and s['core_nodes']>=8]
selected=[]
for line in (DATA/'smoke_checks/DPA.txt').read_text().splitlines()[4:]:
    if line.strip(): selected.append(rows[tuple(map(int,line.split()))])
report=dict(component_count=len(components),component_sizes=Counter(len(c) for c in components),
    eligible_components=eligible,dpa_solution_accounts=selected)
(OUT/'structure.json').write_text(json.dumps(report,indent=2)+'\n')
(OUT/'components.json').write_text(json.dumps([sorted(c) for c in components])+'\n')
print(json.dumps(report,indent=2))
