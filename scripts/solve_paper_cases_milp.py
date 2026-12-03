"""Fresh exact solves of the paper's Patents/Wikipedia inputs, no paper edits."""
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'build/amlsim_gurobi_deps'))
import gurobipy as gp
from gurobipy import GRB
from fullgraph_12h import validate
OUT=ROOT/'build/case-studies/milp-paper-cases-20261203'
CASES={
 'Patents':ROOT/'build/case-studies/ratio10-real-20261122/Patents/case_00026',
 'Wikipedia':ROOT/'build/case-studies/ratio10-real-20261122/Wikipedia_computing_context/case_00279'}
def save(path,obj):
    tmp=path.with_suffix('.tmp'); tmp.write_text(json.dumps(obj,indent=2)+'\n');tmp.replace(path)
def solve(env,name,source):
    out=OUT/name;out.mkdir()
    graph=source/'graph_ndrs_local.txt'
    shutil.copy2(graph,out/graph.name)
    old=json.loads((source/'result.json').read_text())
    shutil.copy2(source/'independent_audit.json',out/'historical_source_audit.json')
    if (source/'semantic_labels.json').exists():shutil.copy2(source/'semantic_labels.json',out/'semantic_labels.json')
    with graph.open() as f:
        assert int(next(f))==-1
        k=int(next(f));sizes=[int(next(f)) for _ in range(k)];m=int(next(f))
        nodes=[(l,i) for l,s in enumerate(sizes) for i in range(s)]
        weights={v:float(next(f)) for v in nodes}
        pred={v:set() for v in nodes};succ={v:set() for v in nodes};edges=[]
        for _ in range(m):
            l,u,v=map(int,next(f).split());a,b=(l,u),(l+1,v)
            pred[b].add(a);succ[a].add(b);edges.append([l,u,v])
    neighbors={v:pred[v]|succ[v] for v in nodes}
    assert len(nodes)==len(old['nodes']) and edges==old['edges']
    assert all(weights[n['layer'],n['local_id']]==n['weight'] for n in old['nodes'])
    model=gp.Model(name,env=env);model.Params.Threads=4;model.Params.TimeLimit=600
    model.Params.SoftMemLimit=4;model.Params.MIPGap=1e-9;model.Params.MIPGapAbs=1e-10
    model.Params.FeasibilityTol=1e-9;model.Params.IntFeasTol=1e-9
    model.Params.LogFile=str(out/'solver.log')
    x=model.addVars(nodes,vtype=GRB.BINARY);z=model.addVars(nodes,lb=0,ub=1)
    y=model.addVars(nodes,lb=0,ub=1);t=model.addVar(lb=0,ub=1)
    for v in nodes:
        model.addConstr(z[v]<=x[v]);model.addConstr(z[v]<=t);model.addConstr(z[v]>=t-1+x[v])
        for u in neighbors[v]:model.addConstr(y[v]>=z[u])
        if v[0]:model.addConstr(x[v]<=gp.quicksum(x[u] for u in pred[v]))
        if v[0]<k-1:model.addConstr(x[v]<=gp.quicksum(x[u] for u in succ[v]))
    model.addConstr(gp.quicksum(y.values())==1);model.addConstr(gp.quicksum(x.values())>=1)
    model.setObjective(gp.quicksum(weights[v]*z[v] for v in nodes),GRB.MAXIMIZE)
    warm={(n['layer'],n['local_id']) for n in old['selected_nodes']}
    nb=set().union(*(neighbors[v] for v in warm));scale=1/len(nb);t.Start=scale
    for v in nodes:x[v].Start=int(v in warm);z[v].Start=scale if v in warm else 0;y[v].Start=scale if v in nb else 0
    save(OUT/'status.json',dict(stage='solving',dataset=name))
    model.optimize()
    if not model.SolCount:
        save(out/'failure.json',dict(status=model.Status));return
    selected={v for v in nodes if x[v].X>.5};nb=set().union(*(neighbors[v] for v in selected))
    weight=math.fsum(weights[v] for v in selected);rho=weight/len(nb)
    with (out/'solution.txt').open('x') as f:
        f.write(f'ObjectiveValue: {rho:.17g}\nTimeElapsed: {model.Runtime}\nCompletedBeforeMaxTime: {int(model.Status==GRB.OPTIMAL)}\nNrNodes:{len(selected)}\n')
        for l,i in sorted(selected):f.write(f'{l} {i}\n')
    checked=validate(out/graph.name,out/'solution.txt');assert checked['validation_passed']
    assert math.isclose(rho,model.ObjVal,rel_tol=1e-7,abs_tol=1e-8)
    paths={v:1 for v in selected if v[0]==0}
    for l in range(1,k):
        for v in selected:
            if v[0]==l:paths[v]=sum(paths.get(u,0) for u in pred[v])
    r=dict(dataset=name,source_case=str(source),input_sha256=hashlib.sha256(graph.read_bytes()).hexdigest(),
        input_nodes=len(nodes),input_edges=m,k=k,input_layer_sizes=sizes,
        input_weight_ranges=[[min(weights[l,i] for i in range(sizes[l])),max(weights[l,i] for i in range(sizes[l]))] for l in range(k)],
        nodes=old['nodes'],edges=edges,selected_nodes=[n for n in old['nodes'] if (n['layer'],n['local_id']) in selected],
        objective=rho,total_weight=weight,neighbor_count=len(nb),selected_count=len(selected),
        selected_layer_sizes=[sum(v[0]==l for v in selected) for l in range(k)],
        complete_paths=sum(paths[v] for v in selected if v[0]==k-1),status=model.Status,gap=model.MIPGap,
        solve_seconds=model.Runtime,validation=checked,
        selected_set_matches_old_dpa=(selected==warm),old_dpa_objective=old['validation']['recomputed_objective'])
    # A different MILP, using exact neighbor indicators at the candidate ratio,
    # independently verifies that no feasible set has a higher ratio.
    proof=gp.Model(env=env);proof.Params.Threads=4;proof.Params.TimeLimit=120
    proof.Params.MIPGap=0;proof.Params.MIPGapAbs=1e-9;proof.Params.FeasibilityTol=1e-9
    a=proof.addVars(nodes,vtype=GRB.BINARY);b=proof.addVars(nodes,vtype=GRB.BINARY)
    for v in nodes:
        for u in neighbors[v]:proof.addConstr(b[v]>=a[u])
        proof.addConstr(b[v]<=gp.quicksum(a[u] for u in neighbors[v]))
        if v[0]:proof.addConstr(a[v]<=gp.quicksum(a[u] for u in pred[v]))
        if v[0]<k-1:proof.addConstr(a[v]<=gp.quicksum(a[u] for u in succ[v]))
    proof.addConstr(gp.quicksum(a.values())>=1)
    proof.setObjective(gp.quicksum(weights[v]*a[v]-rho*b[v] for v in nodes),GRB.MAXIMIZE)
    proof.optimize()
    r['independent_optimality_check']=dict(status=proof.Status,residual=proof.ObjVal if proof.SolCount else None,bound=proof.ObjBound)
    r['verified_optimal']=model.Status==GRB.OPTIMAL and proof.Status==GRB.OPTIMAL and abs(proof.ObjVal)<1e-8 and proof.ObjBound<1e-8
    save(out/'result.json',r)
    print(json.dumps({key:value for key,value in r.items() if key not in ('nodes','edges','selected_nodes')}),flush=True)
    model.dispose();proof.dispose()
def main():
    OUT.mkdir(parents=True,exist_ok=False);OUT.chmod(0o700)
    save(OUT/'status.json',dict(stage='license_connection'))
    os.environ['GRB_LICENSE_FILE']=str(ROOT/'gurobi.lic')
    with gp.Env(empty=True) as env:
        env.setParam('OutputFlag',0);env.start()
        for name,source in CASES.items():solve(env,name,source)
    save(OUT/'status.json',dict(stage='finished'))
if __name__=='__main__':main()
