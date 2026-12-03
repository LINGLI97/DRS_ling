"""One single-node DLC job per dataset; all 500 samples x 5 parallel methods."""
import argparse
import collections
import csv
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import platform
import shlex
import shutil
import socket
import statistics
import subprocess
import sys
import time
from fullgraph_12h import ROOT, METHODS, digest, save, sanitized, execute
from submit_ndrs_dlc import CLI, REGION, IMAGE

DATASETS=['CFD','AML','Patents','Wikipedia_Clickstream','XBlock-ETH']
ORDER=['MILP','DPA','SNP','SLP','CGP']

def prepare(output_root=None,samples_root=None,count=500,two_lanes=False,solver_logging=False):
    stamp=datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')
    batch=(output_root or ROOT/'build/ndrs-bench')/('subgraphs-all-'+stamp)
    source=batch/'source';source.mkdir(parents=True)
    for d in ['src','include']:shutil.copytree(ROOT/d,source/d)
    shutil.copy2(ROOT/'Makefile',source/'Makefile')
    for src,dst in [('subgraph_all_dlc.py','launcher.py'),('fullgraph_12h.py','fullgraph_12h.py'),('submit_ndrs_dlc.py','submit_ndrs_dlc.py')]:
        shutil.copy2(ROOT/'scripts'/src,batch/dst)
    sdk=ROOT/'.deps/gurobi1303/linux64'
    names={m:METHODS[m]+('' if m=='MILP' else 'Parallel')+'.exe' for m in ORDER}
    with (batch/'build.log').open('w') as f:
        subprocess.run(['make','-j4','GUROBI_DIR='+str(sdk),*['build/bin/'+n for n in names.values()]],cwd=source,stdout=f,stderr=subprocess.STDOUT,check=True)
    samples_root=(samples_root or ROOT/'datasets_preprocessed/samples_20261009').resolve()
    originals=list(csv.DictReader((samples_root/'samples_manifest.csv').open()))
    samples={}
    for ds in DATASETS:
        selected=sorted([r for r in originals if r['dataset']==ds],key=lambda r:int(r['sample_id']))
        assert len(selected)==count and {int(r['sample_id']) for r in selected}==set(range(count))
        samples[ds]=[];(batch/'inputs'/ds).mkdir(parents=True)
        for r in selected:
            assert r['validated']=='True'
            path=batch/'inputs'/ds/Path(r['path']).name
            shutil.copy2(r['path'],path)
            assert digest(path)==r['sha256']
            samples[ds].append(dict(path=str(path),sha256=r['sha256'],sample_id=int(r['sample_id']),nodes=int(r['nodes']),edges=int(r['edges']),memory_gib=1600))
    manifest=dict(created_utc=stamp,samples=samples,methods=ORDER,threads=16,cpu=16,gpu=0,memory_gib=1600,
                  wall_seconds=43200,sdk=str(sdk),license=str(ROOT/'gurobi-new.lic'),expected_jobs=5,expected_cases=count*25,
                  sample_count=count,samples_root=str(samples_root),solver_logging=solver_logging,
                  predecessors=({'CFD':None,'AML':None,'Patents':'CFD','Wikipedia_Clickstream':'AML','XBlock-ETH':'Patents'} if two_lanes else
                                {d:DATASETS[i-1] if i else None for i,d in enumerate(DATASETS)}),
                  wls_token_minutes=5,license_handoff_seconds=360,milp_dataset_order=DATASETS,
                  binaries={m:dict(path=str(source/'build/bin'/n),sha256=digest(source/'build/bin'/n)) for m,n in names.items()},
                  source_sha256={str(p.relative_to(source)):digest(p) for d in ['src','include'] for p in (source/d).rglob('*') if p.is_file()},
                  scripts_sha256={n:digest(batch/n) for n in ['launcher.py','fullgraph_12h.py','submit_ndrs_dlc.py']},
                  fairness='One worker pod per dataset; sequential fresh processes; same CPU affinity; cyclic heuristic order then MILP block on same node; hash verification warms input cache.',
                  quality='Per-sample validated objective / validated MILP objective with solver status 2; otherwise null. Solver optimality is subject to configured numerical tolerances.',
                  timing='Query phase excludes input construction, launch, validation and WLS-lock waiting. Per-process wall budget includes input/build/solve/output.',
                  git_head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip())
    save(batch/'manifest.json',manifest);print(batch,flush=True)

def case_for(manifest,ds,sample,method):
    binary=manifest['binaries'][method]
    return dict(key=f'{ds}_sample_{sample["sample_id"]:03d}_{method}_parallel',dataset=ds,
                sample_id=sample['sample_id'],method=method,variant='parallel',threads=16,
                binary=binary['path'],binary_sha256=binary['sha256'])

def one(batch,ds,sid,method,smoke=False):
    os.umask(0o077)
    m=json.loads((batch/'manifest.json').read_text());sample=next(s for s in m['samples'][ds] if s['sample_id']==sid)
    if m.get('solver_logging'):os.environ['NDRS_GUROBI_LOG']='1'
    cpus=sorted(os.sched_getaffinity(0));assert len(cpus)>=16
    os.sched_setaffinity(0,cpus[:16])
    m['datasets']={ds:sample}
    if smoke:m['wall_seconds']=120
    dest=batch/'smoke' if smoke else batch
    dest.mkdir(exist_ok=True)
    execute(dest,m,case_for(m,ds,sample,method))

def metrics(values):
    values=sorted(values)
    if not values:return dict(n=0,mean=None,median=None,p95=None)
    pos=(len(values)-1)*.95;lo=int(pos);hi=min(lo+1,len(values)-1)
    return dict(n=len(values),mean=statistics.mean(values),median=statistics.median(values),p95=values[lo]+(values[hi]-values[lo])*(pos-lo))

def summarize(batch,ds):
    m=json.loads((batch/'manifest.json').read_text());rows=[]
    for sample in m['samples'][ds]:
        results={}
        for method in ORDER:
            case=case_for(m,ds,sample,method);p=batch/'results'/case['key']/'result.json'
            if p.exists():results[method]=json.loads(p.read_text())
        ref=results.get('MILP',{})
        optimum=ref.get('recomputed_objective') if ref.get('optimality_proved') and ref.get('validation_passed') else None
        for method,r in results.items():
            quality=r['recomputed_objective']/optimum if r.get('validation_passed') and optimum is not None and optimum>0 else None
            rows.append(dict(dataset=ds,sample_id=sample['sample_id'],method=method,status=r['status'],
                             validated=r.get('validation_passed',False),build_seconds=r.get('build_seconds'),query_seconds=r.get('query_seconds'),
                             wall_seconds=r.get('wall_seconds'),objective=r.get('recomputed_objective'),milp_optimum=optimum,
                             solution_quality=quality,quality_above_one=quality is not None and quality>1+1e-4))
    out=batch/'summaries';out.mkdir(exist_ok=True)
    if rows:
        with (out/(ds+'.csv')).open('w') as f:
            w=csv.DictWriter(f,list(rows[0]));w.writeheader();w.writerows(rows)
    summary={}
    for method in ORDER:
        rs=[r for r in rows if r['method']==method];valid=[r for r in rs if r['validated']]
        summary[method]=dict(expected=len(m['samples'][ds]),ended=len(rs),validated=len(valid),statuses=dict(collections.Counter(r['status'] for r in rs)),
                             build_seconds=metrics([r['build_seconds'] for r in valid if r['build_seconds'] is not None]),
                             query_seconds=metrics([r['query_seconds'] for r in valid if r['query_seconds'] is not None]),
                             quality=metrics([r['solution_quality'] for r in valid if r['solution_quality'] is not None]),
                             quality_above_one=sum(r['quality_above_one'] for r in rs))
    save(out/(ds+'.json'),summary)

def worker(batch,ds):
    m=json.loads((batch/'manifest.json').read_text())
    for name,sha in m['scripts_sha256'].items():assert digest(batch/name)==sha
    cpus=sorted(os.sched_getaffinity(0));assert len(cpus)>=16
    os.sched_setaffinity(0,cpus[:16])
    host=dict(hostname=socket.gethostname(),node_name=os.getenv('K8S_NODE_NAME') or os.getenv('NODE_NAME'),
              affinity=sorted(os.sched_getaffinity(0)),platform=platform.platform(),cpuinfo=Path('/proc/cpuinfo').read_text().split('\n\n')[0])
    hp=batch/(ds+'.host.json')
    if hp.exists():assert json.loads(hp.read_text())['hostname']==host['hostname'],'Refuse to mix nodes on restart'
    else:save(hp,host)
    def run_case(sample,method):
        case=case_for(m,ds,sample,method)
        path=batch/'results'/case['key']/'result.json'
        if path.exists():return
        for attempt in range(3):
            save(batch/(ds+'.progress.json'),dict(state='executing',sample_id=sample['sample_id'],method=method,utc=datetime.now(timezone.utc).isoformat()))
            p=subprocess.run([sys.executable,str(batch/'launcher.py'),'one','--batch',str(batch),'--dataset',ds,'--sample',str(sample['sample_id']),'--method',method])
            if p.returncode:raise RuntimeError('Runner infrastructure failure: '+case['key'])
            result=json.loads(path.read_text())
            if result.get('diagnostic')!='license_service_check_log':return
            if attempt==2:raise RuntimeError('Repeated license failure: '+case['key'])
            # Keep failed attempts separate from timed algorithm results.
            archive=batch/'license_retries';archive.mkdir(exist_ok=True)
            path.parent.rename(archive/(case['key']+f'_attempt{attempt+1}'))
            save(batch/(ds+'.progress.json'),dict(state='license_retry_cooldown',sample_id=sample['sample_id'],method=method))
            time.sleep(m['license_handoff_seconds'])
    heuristics=[x for x in ORDER if x!='MILP']
    for i,sample in enumerate(m['samples'][ds]):
        methods=heuristics[i%4:]+heuristics[:i%4]
        for method in methods:
            run_case(sample,method)
        if (i+1)%25==0:summarize(batch,ds)
    predecessor=m.get('predecessors',{}).get(ds,DATASETS[DATASETS.index(ds)-1] if DATASETS.index(ds)>0 else None)
    not_before=m.get('not_before_epoch',0)
    if predecessor is not None:
        gate=batch/(predecessor+'.milp_done.json')
        save(batch/(ds+'.progress.json'),dict(state='waiting_license',method='MILP',predecessor=predecessor))
        while not gate.exists():time.sleep(15)
        not_before=max(not_before,json.loads(gate.read_text())['next_start_epoch'])
    while time.time()<not_before:time.sleep(max(.01,min(15,not_before-time.time())))
    for i,sample in enumerate(m['samples'][ds]):
        run_case(sample,'MILP')
        if (i+1)%25==0:summarize(batch,ds)
    save(batch/(ds+'.milp_done.json'),dict(dataset=ds,next_start_epoch=time.time()+m['license_handoff_seconds']))
    summarize(batch,ds);save(batch/(ds+'.progress.json'),dict(state='finished',samples=len(m['samples'][ds]),configurations=len(m['samples'][ds])*len(ORDER)))

def smoke(batch):
    outcomes=[]
    for ds in DATASETS:
        for method in ORDER:
            subprocess.run([sys.executable,str(batch/'launcher.py'),'one','--batch',str(batch),'--dataset',ds,'--sample','0','--method',method,'--smoke'],check=True)
            p=batch/'smoke/results'/f'{ds}_sample_000_{method}_parallel/result.json'
            r=json.loads(p.read_text())
            known_empty=(method=='SLP' and r.get('returncode')==0 and
                         r['status']=='invalid_or_no_solution' and
                         'No solution found' in (p.parent/'run.log').read_text())
            assert r['validation_passed'] or known_empty,(ds,method,r['status'])
            outcomes.append(dict(dataset=ds,method=method,status=r['status'],validated=r['validation_passed'],optimality_proved=r.get('optimality_proved',False)))
            if method=='MILP':
                # The short preflight budget can expire on a valid incumbent.
                # Formal runs retain 12h; quality remains null until optimality.
                assert r['optimality_proved'] or r.get('solver_status')==9,ds
    save(batch/'smoke_passed.json',dict(configurations=25,infrastructure_passed=True,outcomes=outcomes))

def submit(batch):
    m=json.loads((batch/'manifest.json').read_text());assert (batch/'smoke_passed.json').exists()
    for name,sha in m['scripts_sha256'].items():assert digest(batch/name)==sha
    for b in m['binaries'].values():assert digest(b['path'])==b['sha256']
    jp=batch/'jobs.json';jobs=json.loads(jp.read_text()) if jp.exists() else []
    if not jobs:
        m['not_before_epoch']=time.time()+m['license_handoff_seconds'];save(batch/'manifest.json',m)
    for ds in DATASETS:
        if any(j['dataset']==ds for j in jobs):continue
        pending=batch/(ds+'.submitting.json');assert not pending.exists(),'Check ambiguous submission first'
        req=dict(DisplayName='ndrs-sub'+str(len(m['samples'][ds]))+'-'+ds+'-'+m['created_utc'],WorkspaceId='217493',ResourceId='quotaqpjg92lxy7y',
                 JobType='PyTorchJob',JobMaxRunningTimeMinutes=0,
                 Settings={'Tags':{'meta-model':'Others','meta-train-stage':'PostTrain-RL','meta-teacher-direction':'General','meta-job-type':'Exp-ValidateInfra'}},
                 DataSources=[{'DataSourceId':'d-lied4wkdyq29g7sf1h','DataSourceVersion':'v3','MountPath':'/mnt/workspace'},
                              {'DataSourceId':'d-a2wem5zqsvulp5qwsd','DataSourceVersion':'v1','MountPath':'/mnt/cpfs_A100'}],
                 JobSpecs=[{'Type':'Worker','PodCount':1,'Image':IMAGE,'ResourceConfig':{'CPU':'16','GPU':'0','Memory':'1600Gi'}}],
                 UserCommand=shlex.join(['python3',str(batch/'launcher.py'),'worker','--batch',str(batch),'--dataset',ds]))
        save(pending,req)
        p=subprocess.run([CLI,'pai-dlc','CreateJob','--region',REGION,'--body',json.dumps(req)],capture_output=True,text=True,timeout=120)
        (batch/(ds+'.submission.log')).write_text(sanitized(p.stdout+p.stderr))
        if p.returncode:raise RuntimeError('Submission failed: '+ds)
        job=dict(dataset=ds,job_id=json.loads(p.stdout)['JobId']);jobs.append(job);save(jp,jobs)
        pending.rename(batch/(ds+'.request.json'));print(json.dumps(job),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['prepare','one','worker','smoke','submit','summary'])
    p.add_argument('--batch',type=Path);p.add_argument('--dataset',choices=DATASETS);p.add_argument('--sample',type=int)
    p.add_argument('--output-root',type=Path)
    p.add_argument('--samples-root',type=Path);p.add_argument('--count',type=int,default=500)
    p.add_argument('--two-lanes',action='store_true');p.add_argument('--solver-logging',action='store_true')
    p.add_argument('--method',choices=ORDER);p.add_argument('--smoke',action='store_true');a=p.parse_args()
    if a.action=='prepare':prepare(a.output_root,a.samples_root,a.count,a.two_lanes,a.solver_logging)
    else:
        b=a.batch.resolve()
        if a.action=='one':one(b,a.dataset,a.sample,a.method,a.smoke)
        elif a.action=='worker':worker(b,a.dataset)
        elif a.action=='summary':summarize(b,a.dataset)
        elif a.action=='smoke':smoke(b)
        else:submit(b)
