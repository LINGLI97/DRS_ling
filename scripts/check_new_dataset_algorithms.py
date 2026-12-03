"""Bounded CPU smoke checks, with independent feasibility and objective verification."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
import re
import subprocess
import time
from prepare_ndrs_samples import DATASETS,ROOT,legacy,neighbors,read_small
from preprocess_aml_usd import digest

METHODS={'MILP':'altGurobiNDRS','DPA':'greedySinglePathsNDRS','SNP':'greedyPeelingNDRS','SLP':'SLPNDRS','CGP':'CGPNDRS'}


def sanitize(log):
    if isinstance(log,bytes):log=log.decode(errors='replace')
    return '\n'.join('[license parameter redacted]' if re.search(r'WLS|LICENSEID|AccessID|Secret|Academic license|registered to',line,re.I) else line for line in log.splitlines())


def license_failure(log):
    return bool(re.search(r'No Gurobi license|Too many sessions|Token expired|Token validation error',log,re.I)
                or ('token.gurobi.com' in log and re.search(r'timed out|failed to connect|could not resolve|SSL connect error',log,re.I)))


def check_output(path,ds):
    lines=path.read_text().splitlines();header=dict(line.split(':',1) for line in lines[:4])
    picked=[tuple(map(int,line.split())) for line in lines[4:] if line.strip()];s=set(picked)
    assert s and len(s)==len(picked)==int(header['NrNodes'])
    k=ds['nlayers'];assert all(len(v)==2 and 0<=v[0]<k and 0<=v[1]<ds['sizes'][v[0]] for v in s)
    front={v for v in s if v[0]==0};back={v for v in s if v[0]==k-1};n=set()
    adjacent={}
    for l,v in s:
        inside=[]
        for q,values in neighbors(ds,l,v):
            for w in values:
                node=(q,int(w));n.add(node)
                if node in s:inside.append(node)
        adjacent[(l,v)]=inside
    for l in range(1,k):front.update(v for v in s if v[0]==l and any(u in front for u in adjacent[v] if u[0]==l-1))
    for l in range(k-2,-1,-1):back.update(v for v in s if v[0]==l and any(u in back for u in adjacent[v] if u[0]==l+1))
    feasible=s<=front&back
    objective=math.fsum(float(ds['weights_per_layer'][l][v]) for l,v in s)/len(n)
    reported=float(header['ObjectiveValue']);assert math.isfinite(reported)
    return dict(feasible=feasible,selected_nodes=len(s),neighbors=len(n),recomputed=objective,reported=reported,
                absolute_error=abs(objective-reported),reported_matches=math.isclose(objective,reported,rel_tol=1e-4,abs_tol=1e-7),
                completed=int(header['CompletedBeforeMaxTime'])==1)


def run_case(output,name,scope,path,ds,method,parallel,wall):
    tag=f'{name}_{scope}_{method}_{"parallel4" if parallel else "serial1"}'
    work=output/tag; (work/'output/logs').mkdir(parents=True,exist_ok=False)
    threads=4 if parallel else 1
    binary=ROOT/'build/bin'/(METHODS[method]+('Parallel' if parallel and method!='MILP' else '')+'.exe')
    (work/'gurobi.env').write_text(f'Threads {threads}\nSoftMemLimit 32\n')
    env=dict(os.environ,OMP_NUM_THREADS=str(threads),OMP_DYNAMIC='FALSE',CUDA_VISIBLE_DEVICES='',
             GRB_LICENSE_FILE=str(ROOT/'gurobi-new.lic'),NDRS_SOLVER_TIME_LIMIT='20',
             LD_LIBRARY_PATH=str(ROOT/'.deps/gurobi1303/linux64/lib')+':'+os.environ.get('LD_LIBRARY_PATH',''))
    result_path=work/'solution.txt';start=time.monotonic()
    row=dict(dataset=name,scope=scope,method=method,parallel=parallel,threads=threads,wall_budget=wall,
             binary_sha256=digest(binary),input=str(path),case=tag)
    try:
        proc=subprocess.run(['prlimit','--as='+str(64*1024**3),'--',str(binary),'-i',str(path),'-o',str(result_path)],
                            cwd=work,env=env,capture_output=True,text=True,timeout=wall)
        log=sanitize(proc.stdout+'\n'+proc.stderr);row['returncode']=proc.returncode
        row['status']='finished' if proc.returncode==0 else 'process_error'
    except subprocess.TimeoutExpired as exc:
        log=sanitize(exc.stdout or b'')+'\n'+sanitize(exc.stderr or b'');row['status']='wall_timeout'
    row['wall_seconds']=time.monotonic()-start
    if license_failure(log) and row['status']!='finished':row['failure_category']='license_or_license_service'
    # Native logs can include license identifiers. Sanitize before retaining artifacts.
    for native in (work/'output/logs').glob('*'):
        native.write_text(sanitize(native.read_text(errors='replace')))
    (work/'run.log').write_text(log)
    match=re.search(r'NDRS_SOLVER_STATUS=(\d+) SOLUTIONS=(\d+)',log)
    row['optimality_proved']=bool(method=='MILP' and match and int(match[1])==2)
    if match:row['solver_status']=int(match[1]);row['solver_solutions']=int(match[2])
    if result_path.exists() and result_path.stat().st_size:
        try:
            row.update(check_output(result_path,ds))
            row['validation_passed']=row['feasible'] and row['reported_matches']
        except Exception as exc:row['validation_passed']=False;row['validation_error']=str(exc) or type(exc).__name__
    else:row['validation_passed']=False;row['validation_error']='no nonempty output to verify'
    if row['status']=='finished' and not row['validation_passed']:row['status']='invalid_or_no_solution'
    row['optimality_proved']=row['optimality_proved'] and row['validation_passed']
    (work/'validation.json').write_text(json.dumps(row,indent=2)+'\n')
    print(tag,row['status'],'valid=',row['validation_passed'],flush=True)
    return row


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--samples',type=Path,required=True)
    p.add_argument('--full-wall',type=int,default=90);p.add_argument('--sample-wall',type=int,default=45)
    p.add_argument('--datasets',nargs='+',choices=DATASETS,default=DATASETS)
    args=p.parse_args();args.output=args.output.resolve();args.samples=args.samples.resolve();args.output.mkdir(parents=True,exist_ok=False)
    rows=[]
    for name in args.datasets:
        full=ROOT/'datasets_preprocessed'/name/'graph_ndrs_local.txt'
        for scope,path in [('full',full),('sample000',args.samples/name/'sample_000.txt')]:
            if not path.exists():raise FileNotFoundError('Sample not ready: '+str(path))
            ds=legacy.load_dataset(str(path))
            jobs=[(m,True) for m in METHODS if m!='MILP']
            if scope!='full':jobs += [(m,False) for m in METHODS if m!='MILP']
            wall=args.full_wall if scope=='full' else args.sample_wall
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures=[pool.submit(run_case,args.output,name,scope,path,ds,m,parallel,wall) for m,parallel in jobs]
                for future in futures:rows.append(future.result())
            # License-consuming solver jobs never run concurrently in this driver.
            rows.append(run_case(args.output,name,scope,path,ds,'MILP',True,wall))
            (args.output/'results.json').write_text(json.dumps(rows,indent=2)+'\n')
            del ds
    comparisons=[]
    for name in args.datasets:
        for method in METHODS:
            rs=[r for r in rows if r['dataset']==name and r['scope']=='sample000' and r['method']==method]
            if len(rs)==2 and all(r['validation_passed'] for r in rs):
                comparisons.append(dict(dataset=name,method=method,objectives=[r['recomputed'] for r in rs],
                                       equal=math.isclose(rs[0]['recomputed'],rs[1]['recomputed'],rel_tol=1e-5,abs_tol=1e-8)))
    summary=dict(total_runs=len(rows),verified_solutions=sum(r['validation_passed'] for r in rows),
                 optimal_milp_solutions=sum(r['optimality_proved'] for r in rows),serial_parallel= comparisons,
                 failures=[r['case'] for r in rows if not r['validation_passed']],
                 scope='6 full graphs x 5 parallel methods; first sample per dataset x 4 serial/parallel heuristics + parallel MILP; not 3000x5 exhaustive benchmark',
                 tolerances=dict(objective_relative=1e-4,objective_absolute=1e-7),timing_is_benchmark=False)
    (args.output/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary,indent=2),flush=True)


if __name__=='__main__':main()
