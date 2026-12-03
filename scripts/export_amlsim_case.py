"""Export, independently check and draw the discovered local MILP case."""
import csv
import json
import math
import os
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'build/amlsim_gurobi_deps'))
sys.path.insert(0,str(ROOT/'build/amlsim_plot_deps'))
import gurobipy as gp
from gurobipy import GRB
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch
DATA=ROOT/'datasets_preprocessed/AMLSim_20261202'
CASE=ROOT/'build/ndrs-bench/amlsim-local-case-search-v2-20261203/candidate_021'
OUT=CASE/'showcase'
OUT.mkdir(exist_ok=False)
result=json.loads((CASE/'result.json').read_text())
nodes=set(map(tuple,json.loads((CASE/'input_nodes.json').read_text())))
chosen=set(map(tuple,result['selected']))
with (DATA/'node_mapping.csv').open() as f:
    mapping={(int(r['layer']),int(r['local_id'])):r for r in csv.DictReader(f)}
with (DATA/'edge_attributes.csv').open() as f:
    edges=[]
    for r in csv.DictReader(f):
        l=int(r['source_layer']); u=(l,int(r['source_local_id'])); v=(l+1,int(r['target_local_id']))
        if u in nodes and v in nodes: edges.append((u,v,r))
layers=[sorted(v for v in nodes if v[0]==l) for l in range(4)]
local={v:(l,i) for l,layer in enumerate(layers) for i,v in enumerate(layer)}
with (OUT/'graph_ndrs_local.txt').open('x') as f:
    f.write('-1\n4\n'+''.join(f'{len(layer)}\n' for layer in layers)+f'{len(edges)}\n')
    for layer in layers:
        for v in layer: f.write(mapping[v]['weight']+'\n')
    for u,v,r in edges: f.write(f'{u[0]} {local[u][1]} {local[v][1]}\n')
with (OUT/'nodes.csv').open('x',newline='') as f:
    w=csv.writer(f); w.writerow(['layer','local_id','full_graph_local_id','account_id','initial_balance','total_in','total_out','weight','is_sar','selected'])
    for v in sorted(nodes):
        r=mapping[v]; w.writerow([v[0],local[v][1],v[1],r['account_id'],r['initial_balance'],r['total_in'],r['total_out'],r['weight'],r['is_sar'],int(v in chosen)])
selected_edges=[(u,v,r) for u,v,r in edges if u in chosen and v in chosen]
with (OUT/'selected_transfers.csv').open('x',newline='') as f:
    fields=['source_account','target_account']+list(edges[0][2])
    w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
    for u,v,r in selected_edges: w.writerow(dict(source_account=mapping[u]['account_id'],target_account=mapping[v]['account_id'],**r))
adj={v:set() for v in nodes}; pred={v:set() for v in nodes}; succ={v:set() for v in nodes}
for u,v,r in edges: adj[u].add(v);adj[v].add(u);succ[u].add(v);pred[v].add(u)
nb=set().union(*(adj[v] for v in chosen)); weight=math.fsum(float(mapping[v]['weight']) for v in chosen)
rho=weight/len(nb)
assert math.isclose(rho,result['objective'],rel_tol=1e-12)
assert all((v[0]==0 or pred[v]&chosen) and (v[0]==3 or succ[v]&chosen) for v in chosen)
# Independent fixed-ratio MILP: if max(w(S)-rho*|N(S)|)=0, no feasible
# selection has a larger ratio. This does not use scaled continuous variables.
os.environ['GRB_LICENSE_FILE']=str(ROOT/'gurobi.lic')
with gp.Env(empty=True) as env:
    env.setParam('OutputFlag',0);env.start()
    model=gp.Model(env=env);model.Params.Threads=4;model.Params.TimeLimit=120
    model.Params.MIPGap=0;model.Params.MIPGapAbs=1e-9;model.Params.FeasibilityTol=1e-9
    x=model.addVars(sorted(nodes),vtype=GRB.BINARY);y=model.addVars(sorted(nodes),vtype=GRB.BINARY)
    for v in nodes:
        for u in adj[v]: model.addConstr(y[v]>=x[u])
        model.addConstr(y[v]<=gp.quicksum(x[u] for u in adj[v]))
        if v[0]: model.addConstr(x[v]<=gp.quicksum(x[u] for u in pred[v]))
        if v[0]<3: model.addConstr(x[v]<=gp.quicksum(x[u] for u in succ[v]))
    model.addConstr(gp.quicksum(x.values())>=1)
    model.setObjective(gp.quicksum(float(mapping[v]['weight'])*x[v]-rho*y[v] for v in nodes),GRB.MAXIMIZE)
    model.optimize()
    proof=dict(status=model.Status,maximum_residual=model.ObjVal if model.SolCount else None,bound=model.ObjBound)
    assert model.Status==GRB.OPTIMAL and abs(model.ObjVal)<=1e-8 and model.ObjBound<=1e-8
summary=dict(input_nodes=len(nodes),input_edges=len(edges),input_layer_sizes=list(map(len,layers)),
    selected_nodes=len(chosen),selected_edges=len(selected_edges),layer_sizes=result['layer_counts'],
    unique_accounts=result['unique_accounts'],paths=result['paths'],total_weight=weight,neighborhood_size=len(nb),
    objective=rho,sar_accounts=result['sar_nodes'],sar_transfers=result['sar_selected_edges'],
    verified_optimal_on_local_input=True,independent_fixed_ratio_milp=proof,
    full_graph_neighborhood_size=result['full_graph_neighbor_count'],
    full_graph_objective_for_same_selection=weight/result['full_graph_neighbor_count'],
    selection_provenance='Candidate 21 (22nd tested) of SAR-aware exploratory local graph search; not random evaluation.')
(OUT/'verified_summary.json').write_text(json.dumps(summary,indent=2)+'\n')
with (OUT/'solution.txt').open('x') as f:
    f.write(f'ObjectiveValue: {rho:.17g}\nTimeElapsed: {result["seconds"]}\nCompletedBeforeMaxTime: 1\nNrNodes:{len(chosen)}\n')
    for v in sorted(chosen): f.write(f'{local[v][0]} {local[v][1]}\n')
# Selected accounts only: the exact denominator is supplied separately, not
# inferred from this display. Edge labels carry original amount and time step.
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,'pdf.fonttype':42})
fig,ax=plt.subplots(figsize=(11,6))
positions={}
colors=['#c45b39','#287f88','#4b6caa','#80559b']
for l in range(4):
    layer=sorted(v for v in chosen if v[0]==l)
    ys=[(len(layer)-1)/2-i for i in range(len(layer))]
    for v,ypos in zip(layer,ys): positions[v]=(l*3,ypos)
    ax.axvspan(l*3-.75,l*3+.75,color=colors[l],alpha=.055,zorder=0)
    ax.text(l*3,-2.75,f'$V_{l}$',ha='center',fontsize=16,fontweight='bold')
for u,v,r in selected_edges:
    a,b=positions[u],positions[v]; sar=int(r['sar_transaction_count'])>0
    ax.add_patch(FancyArrowPatch(a,b,arrowstyle='-|>',mutation_scale=13,shrinkA=45,shrinkB=45,
        color='#b52b30' if sar else '#777777',lw=2 if sar else 1.2,zorder=1))
    ax.text((a[0]+b[0])/2,(a[1]+b[1])/2,f'{float(r["total_amount"]):,.2f}\nt={r["first_step"]}',
        ha='center',va='center',fontsize=8,color='#a3292e' if sar else '#444444',
        bbox=dict(facecolor='white',edgecolor='none',alpha=.85,pad=1),zorder=2)
for v,(xpos,ypos) in positions.items():
    r=mapping[v]; mark=' *' if r['is_sar']=='1' else ''
    ax.text(xpos,ypos,f'A{r["account_id"]}{mark}\nw={float(r["weight"]):.3f}',
        ha='center',va='center',color='white',fontweight='bold',fontsize=11,
        bbox=dict(boxstyle='round,pad=.5',facecolor=colors[v[0]],edgecolor=colors[v[0]]),zorder=3)
ax.set_xlim(-1,10);ax.set_ylim(-3,2.7);ax.axis('off');fig.tight_layout(pad=.4)
fig.savefig(OUT/'solution.pdf',bbox_inches='tight');fig.savefig(OUT/'solution.png',dpi=200,bbox_inches='tight')
print(json.dumps(summary,indent=2))
