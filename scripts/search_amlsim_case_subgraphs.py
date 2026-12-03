"""Exploratory local-input case search; never replaces full-graph results.

Candidate inputs contain sampled complete paths and adjacent context, with
induced edges and unchanged weights. SAR labels guide case exploration, not
weight assignment or MILP constraints. Objectives use each local input graph.
"""
import csv
import json
import math
import os
import random
from pathlib import Path
import sys
import time
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'build/amlsim_gurobi_deps'))
import gurobipy as gp
from gurobipy import GRB
DATA=ROOT/'datasets_preprocessed/AMLSim_20261202'
OUT=ROOT/'build/ndrs-bench/amlsim-local-case-search-v2-20261203'

def save(path,obj):
    tmp=path.with_suffix('.tmp'); tmp.write_text(json.dumps(obj,indent=2)+'\n'); tmp.replace(path)

def main():
    OUT.mkdir(parents=True,exist_ok=False); OUT.chmod(0o700)
    with (DATA/'node_mapping.csv').open() as f:
        rows={(int(r['layer']),int(r['local_id'])):r for r in csv.DictReader(f)}
    weights={v:float(r['weight']) for v,r in rows.items()}
    adj={v:set() for v in rows}; succ={v:set() for v in rows}; pred={v:set() for v in rows}
    sar_edges={}
    with (DATA/'edge_attributes.csv').open() as f:
        for r in csv.DictReader(f):
            l=int(r['source_layer']); u=(l,int(r['source_local_id'])); v=(l+1,int(r['target_local_id']))
            succ[u].add(v); pred[v].add(u); adj[u].add(v); adj[v].add(u)
            if int(r['sar_transaction_count']): sar_edges[u,v]=r
    candidates=[]
    for root in sorted(v for v in rows if v[0]==0 and rows[v]['on_complete_path']=='1' and rows[v]['is_sar']=='1'):
        rng=random.Random(20261203+root[1])
        cone={root}
        # Sample 12 existing complete paths, without looking at their scores.
        for _ in range(12):
            v=root
            for l in range(3):
                options=sorted(u for u in succ[v] if rows[u]['on_complete_path']=='1')
                v=rng.choice(options); cone.add(v)
        if len(cone)<8: continue
        context=sorted(set().union(*(adj[v] for v in cone))-cone)
        region=cone|set(rng.sample(context,min(len(context),120-len(cone))))
        labels=sum(rows[v]['is_sar']=='1' for v in cone)
        if not labels: continue
        candidates.append((root,cone,region,labels))
    candidates.sort(key=lambda c:(len(c[2]),-c[3],c[0]))
    # Interleave sizes so exploration is not restricted to the smallest inputs.
    candidates=candidates[:20]+candidates[20::max(1,(len(candidates)-20)//40)][:40]
    save(OUT/'plan.json',dict(construction='12 seeded complete paths from a SAR first-layer node plus sampled adjacent context, up to 120 nodes; all induced edges retained; original weights unchanged. Neighborhoods are local to this new input, not the complete graph.',
        selection='Exploratory SAR-aware case search, not a random or comparative benchmark',
        candidates=[dict(root=c[0],cone_nodes=len(c[1]),input_nodes=len(c[2]),cone_sar_nodes=c[3]) for c in candidates],
        solver_limit_seconds=90,threads=4))
    save(OUT/'status.json',dict(stage='license_connection',candidate_count=len(candidates)))
    os.environ['GRB_LICENSE_FILE']=str(ROOT/'gurobi.lic')
    with gp.Env(empty=True) as env:
        env.setParam('OutputFlag',0); env.start()
        results=[]
        for index,(root,cone,region,labels) in enumerate(candidates):
            save(OUT/'status.json',dict(stage='running',index=index,total=len(candidates)))
            folder=OUT/f'candidate_{index:03d}'; folder.mkdir()
            nodes=sorted(region)
            local_pred={v:pred[v]&region for v in nodes}; local_succ={v:succ[v]&region for v in nodes}
            local_nb={v:adj[v]&region for v in nodes}
            model=gp.Model(env=env); model.Params.Threads=4; model.Params.TimeLimit=90
            model.Params.SoftMemLimit=4; model.Params.MIPGap=1e-8; model.Params.MIPGapAbs=1e-9
            model.Params.FeasibilityTol=1e-9; model.Params.IntFeasTol=1e-9
            model.Params.LogFile=str(folder/'solver.log')
            x=model.addVars(nodes,vtype=GRB.BINARY)
            z=model.addVars(nodes,lb=0,ub=1); y=model.addVars(nodes,lb=0,ub=1); t=model.addVar(lb=0,ub=1)
            for v in nodes:
                model.addConstr(z[v]<=x[v]); model.addConstr(z[v]<=t); model.addConstr(z[v]>=t-1+x[v])
                for u in local_nb[v]: model.addConstr(y[v]>=z[u])
                if v[0]: model.addConstr(x[v]<=gp.quicksum(x[u] for u in local_pred[v]))
                if v[0]<3: model.addConstr(x[v]<=gp.quicksum(x[u] for u in local_succ[v]))
            model.addConstr(gp.quicksum(y.values())==1); model.addConstr(gp.quicksum(x.values())>=1)
            model.setObjective(gp.quicksum(weights[v]*z[v] for v in nodes),GRB.MAXIMIZE)
            model.optimize()
            record=dict(index=index,root=root,input_nodes=len(nodes),status=model.Status,seconds=model.Runtime)
            if model.SolCount:
                chosen={v for v in nodes if x[v].X>.5}
                nb=set().union(*(local_nb[v] for v in chosen))
                feasible=bool(chosen) and all((not v[0] or bool(local_pred[v]&chosen)) and
                    (v[0]==3 or bool(local_succ[v]&chosen)) for v in chosen)
                objective=math.fsum(weights[v] for v in chosen)/len(nb)
                assert feasible and math.isclose(objective,model.ObjVal,rel_tol=1e-6,abs_tol=1e-8)
                paths={v:1 for v in chosen if v[0]==0}
                for l in range(1,4):
                    for v in chosen:
                        if v[0]==l: paths[v]=sum(paths.get(u,0) for u in local_pred[v])
                record.update(selected=sorted(chosen),selected_count=len(chosen),objective=objective,gap=model.MIPGap,
                    neighbor_count=len(nb),full_graph_neighbor_count=len(set().union(*(adj[v] for v in chosen))),
                    layer_counts=[sum(v[0]==l for v in chosen) for l in range(4)],
                    unique_accounts=len({rows[v]['account_id'] for v in chosen}),
                    sar_nodes=sum(rows[v]['is_sar']=='1' for v in chosen),
                    sar_selected_edges=sum(u in chosen and v in chosen for u,v in sar_edges),
                    paths=sum(paths[v] for v in chosen if v[0]==3),validation_passed=True)
                record['preferred_case']=(model.Status==GRB.OPTIMAL and 8<=len(chosen)<=12 and
                    record['unique_accounts']>=6 and record['paths']>1 and record['sar_selected_edges']>0)
            save(folder/'input_nodes.json',nodes); save(folder/'result.json',record)
            results.append(record); save(OUT/'results.json',results)
            print(json.dumps(record),flush=True)
            model.dispose()
            if record.get('preferred_case'):
                save(OUT/'status.json',dict(stage='preferred_candidate_found',candidate=index)); return
        save(OUT/'status.json',dict(stage='search_finished',tested=len(results)))

if __name__=='__main__':
    try: main()
    except Exception as exc:
        if OUT.exists(): save(OUT/'error.json',dict(type=type(exc).__name__,code=getattr(exc,'errno',None)))
        raise
