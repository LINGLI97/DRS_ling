"""Original NDRS MILP, followed only after optimality by an equal-value size search."""
import json
import math
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'build/amlsim_gurobi_deps'))
import gurobipy as gp
from gurobipy import GRB

DATA = ROOT/'datasets_preprocessed/AMLSim_20261202'
OUT = ROOT/'build/ndrs-bench/amlsim-case-milp-20261203'
OUT.mkdir(parents=True,exist_ok=False)
OUT.chmod(0o700)

def save(name,data):
    tmp=OUT/(name+'.tmp')
    tmp.write_text(json.dumps(data,indent=2)+'\n')
    tmp.replace(OUT/name)

def main():
    with (DATA/'graph_ndrs_local.txt').open() as f:
        assert int(next(f))==-1
        k=int(next(f)); sizes=[int(next(f)) for _ in range(k)]; m=int(next(f))
        nodes=[(l,i) for l,s in enumerate(sizes) for i in range(s)]
        weights={v:float(next(f)) for v in nodes}
        pred={v:[] for v in nodes}; succ={v:[] for v in nodes}
        for _ in range(m):
            l,u,v=map(int,next(f).split()); a,b=(l,u),(l+1,v)
            succ[a].append(b); pred[b].append(a)
    neighbors={v:set(pred[v]+succ[v]) for v in nodes}
    save('status.json',dict(stage='license_connection',nodes=len(nodes),edges=m))
    os.environ['GRB_LICENSE_FILE']=str(ROOT/'gurobi.lic')
    with gp.Env(empty=True) as env:
        env.setParam('OutputFlag',0); env.start()
        model=gp.Model('AMLSim_original_NDRS',env=env)
        model.Params.Threads=16; model.Params.TimeLimit=43200
        model.Params.SoftMemLimit=16
        model.Params.MIPGap=1e-8; model.Params.MIPGapAbs=1e-9
        model.Params.FeasibilityTol=1e-9; model.Params.IntFeasTol=1e-9
        model.Params.OutputFlag=1; model.Params.LogFile=str(OUT/'original.log')
        x=model.addVars(nodes,vtype=GRB.BINARY,name='selected')
        z=model.addVars(nodes,lb=0,ub=1,name='scaled_selected')
        y=model.addVars(nodes,lb=0,ub=1,name='scaled_neighbor')
        t=model.addVar(lb=0,ub=1,name='inverse_neighborhood')
        for v in nodes:
            model.addConstr(z[v]<=x[v]); model.addConstr(z[v]<=t)
            model.addConstr(z[v]>=t-(1-x[v]))
            for u in neighbors[v]: model.addConstr(y[v]>=z[u])
            if v[0]>0: model.addConstr(x[v]<=gp.quicksum(x[u] for u in pred[v]))
            if v[0]<k-1: model.addConstr(x[v]<=gp.quicksum(x[u] for u in succ[v]))
        model.addConstr(gp.quicksum(y.values())==1)
        model.addConstr(gp.quicksum(x.values())>=1)
        objective=gp.quicksum(weights[v]*z[v] for v in nodes)
        model.setObjective(objective,GRB.MAXIMIZE)
        lines=(DATA/'smoke_checks/DPA.txt').read_text().splitlines()
        warm={tuple(map(int,line.split())) for line in lines[4:] if line.strip()}
        nb=set().union(*(neighbors[v] for v in warm)); scale=1/len(nb)
        t.Start=scale
        for v in nodes:
            x[v].Start=int(v in warm); z[v].Start=scale if v in warm else 0
            y[v].Start=scale if v in nb else 0

        def extract(stage):
            result=dict(stage=stage,status=model.Status,solutions=model.SolCount,
                        solver_seconds=model.Runtime,threads=16,time_limit_seconds=43200)
            if model.SolCount:
                picked={v for v in nodes if x[v].X>.5}
                nb=set().union(*(neighbors[v] for v in picked))
                feasible=bool(picked) and all((v[0]==0 or any(u in picked for u in pred[v])) and
                    (v[0]==k-1 or any(u in picked for u in succ[v])) for v in picked)
                weight=math.fsum(weights[v] for v in picked)
                value=weight/len(nb)
                assert feasible and math.isclose(value,model.ObjVal,rel_tol=1e-6,abs_tol=1e-8)
                counts={v:1 for v in picked if v[0]==0}
                for l in range(1,k):
                    for v in picked:
                        if v[0]==l: counts[v]=sum(counts.get(u,0) for u in pred[v])
                result.update(selected_nodes=sorted(picked),nodes_per_layer=[sum(v[0]==l for v in picked) for l in range(k)],
                    total_weight=weight,neighbors=len(nb),objective=value,bound=model.ObjBound,gap=model.MIPGap,
                    complete_paths=sum(counts[v] for v in picked if v[0]==k-1),validation_passed=True)
            save(stage+'.json',result)
            return result

        save('status.json',dict(stage='original_running',started=time.time(),threads=16,
                               time_limit_seconds=43200,soft_memory_limit_gb=16))
        model.optimize(); first=extract('original')
        if model.Status!=GRB.OPTIMAL or not model.SolCount:
            save('status.json',dict(stage='finished_without_optimality',second_stage_skipped=True)); return
        rho=first['objective']; tol=max(1e-9,abs(rho)*1e-8)
        model.addConstr(gp.quicksum(x.values())>=8)
        model.addConstr(gp.quicksum(x.values())<=12)
        model.addConstr(objective>=rho-tol)
        model.Params.LogFile=str(OUT/'equal_value_8_12.log')
        save('status.json',dict(stage='equal_value_8_12_running',original_objective=rho,numerical_tolerance=tol))
        model.optimize(); second=extract('equal_value_8_12')
        save('status.json',dict(stage='finished',original_objective=rho,
            equal_value_solution_found=bool(second.get('validation_passed') and abs(second['objective']-rho)<=2*tol),
            numerical_tolerance=tol,second_stage_status=model.Status))

try:
    main()
except Exception as exc:
    # Do not persist credential-bearing exception messages.
    save('error.json',dict(type=type(exc).__name__,gurobi_error_code=getattr(exc,'errno',None)))
    save('status.json',dict(stage='failed',error_type=type(exc).__name__,gurobi_error_code=getattr(exc,'errno',None)))
    raise SystemExit(1)
