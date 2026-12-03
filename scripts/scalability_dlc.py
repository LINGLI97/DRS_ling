"""Four single-node scalability jobs; all heuristic cases precede every MILP case."""
import argparse
import collections
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shlex
import shutil
import socket
import subprocess
import sys
import time
from fullgraph_12h import METHODS, digest, execute, save, sanitized

ROOT=Path('/mnt/workspace/ling/DRS_ling')
GRAPHS=Path('/mnt/cpfs_A100/ling/DRS_ling/datasets_preprocessed/scalability_small_single_20261015')
REF=Path('/mnt/cpfs_A100/ling/DRS_ling/ndrs-bench/subgraphs-all-20261013-134156')
DIMENSIONS=['nodes','edges','layers','threads']
HEURISTICS=['DPA','SLP','CGP','SNP']
CLI='/etc/dsw/runtime/export_bin/aliyun'
REGION='cn-wulanchabu'


def make_cases(plan,binaries,repeats=1):
    cases=[]
    for dimension in DIMENSIONS:
        points=[p for p in plan['points'] if p['dimension']==dimension]
        # All heuristics for every point/repeat, then the entire MILP block.
        for phase in ['heuristics','MILP']:
            if dimension=='threads' and phase=='heuristics':continue
            for pi,p in enumerate(points):
                assert len(p['graphs'])==1,'one generated graph per configuration required'
                graph=p['graphs'][0]
                for repeat in range(repeats):
                    shift=(pi+repeat)%len(HEURISTICS)
                    order=HEURISTICS[shift:]+HEURISTICS[:shift] if phase=='heuristics' else ['MILP']
                    for method in order:
                        b=binaries[method]
                        cases.append(dict(key=f'{dimension}_point{pi:02d}_r{repeat}_{method}_p{p["threads"]}',
                            dimension=dimension,phase=phase,point_index=pi,parameter_value=p['value'],
                            graph_key=graph,dataset=graph,repeat=repeat,method=method,variant='parallel',
                            threads=p['threads'],binary=b['path'],binary_sha256=b['sha256']))
    return cases


def prepare(batch):
    os.umask(0o077)
    batch.mkdir(parents=True,exist_ok=False)
    plan=json.loads((GRAPHS/'plan.json').read_text());assert plan['replicates']==1 and len(plan['graphs'])==13
    datasets={}
    for key,cfg in plan['graphs'].items():
        p=GRAPHS/(key+'.txt');meta=json.loads((GRAPHS/(key+'.json')).read_text())
        assert meta['validation']['passed'] and meta['nodes']==cfg['nodes'] and meta['edges']==cfg['edges']
        assert digest(p)==meta['sha256']
        with p.open() as f:
            assert int(next(f))==-1,'legacy validator requires -1 sentinel'
            layers=int(next(f));sizes=[int(next(f)) for _ in range(layers)]
            assert layers==cfg['layers'] and sum(sizes)==cfg['nodes'] and int(next(f))==cfg['edges']
        datasets[key]=dict(path=str(p),sha256=meta['sha256'],nodes=cfg['nodes'],edges=cfg['edges'],
                           layers=cfg['layers'],memory_gib=1600)
    source=batch/'source';source.mkdir()
    for name in ['src','include']:shutil.copytree(ROOT/name,source/name)
    shutil.copy2(ROOT/'Makefile',source/'Makefile')
    for src,dst in [(Path(__file__),'launcher.py'),(ROOT/'scripts/fullgraph_12h.py','fullgraph_12h.py'),
                     (ROOT/'scripts/submit_ndrs_dlc.py','submit_ndrs_dlc.py')]:shutil.copy2(src,batch/dst)
    shutil.copy2(GRAPHS/'plan.json',batch/'input_plan.json')
    sdk=ROOT/'.deps/gurobi1303/linux64'
    names={m:METHODS[m]+('' if m=='MILP' else 'Parallel')+'.exe' for m in HEURISTICS+['MILP']}
    with (batch/'build.log').open('w') as log:
        subprocess.run(['make','-j4','GUROBI_DIR='+str(sdk),*['build/bin/'+n for n in names.values()]],
                       cwd=source,stdout=log,stderr=subprocess.STDOUT,check=True)
    binaries={m:dict(path=str(source/'build/bin'/n),sha256=digest(source/'build/bin'/n)) for m,n in names.items()}
    cases=make_cases(plan,binaries)
    assert len(cases)==80 and len({c['key'] for c in cases})==80
    thread_ref=Path('/mnt/cpfs_A100/ling/DRS_ling/ndrs-bench/scalability-four-legacy-20261015-092200')
    old=json.loads((thread_ref/'manifest.json').read_text())
    baseline='n1000000_m6000000_l4_r0'
    assert datasets[baseline]['sha256']==old['datasets'][baseline]['sha256'], 'Thread comparisons require identical input'
    reused=[c for c in old['cases'] if c['dimension']=='threads' and c['graph_key']==baseline
            and c['repeat']==0 and c['method'] in HEURISTICS]
    assert len(reused)==20
    for c in reused:
        r=json.loads((thread_ref/'results'/c['key']/'result.json').read_text())
        assert r['status']=='finished' and r['validation_passed']
    save(batch/'thread_heuristics_reference.json',dict(batch=str(thread_ref),cases=reused,
         input_sha256=datasets[baseline]['sha256'],cross_node_timing=True,
         note='Explicitly reuse first-run heuristic results; MILP is on a new node.'))
    for dim in DIMENSIONS:
        seq=[c for c in cases if c['dimension']==dim]
        first=next(i for i,c in enumerate(seq) if c['method']=='MILP')
        assert all(c['method']!='MILP' for c in seq[:first]) and all(c['method']=='MILP' for c in seq[first:])
    m=dict(created_utc=datetime.now(timezone.utc).isoformat(),datasets=datasets,binaries=binaries,cases=cases,
           graph_replicates=1,run_repeats=1,expected_jobs=4,expected_cases=len(cases),
           cpu=16,gpu=0,memory_gib=1600,priority=9,wall_seconds=43200,sdk=str(sdk),license=str(ROOT/'gurobi.lic'),
           solver_logging=True,wls_token_minutes=5,license_handoff_seconds=360,not_before_epoch=time.time()+360,
           predecessors={'nodes':None,'edges':'threads','layers':'nodes','threads':None},
           timing='Report query_seconds (single-run Solve time); unchanged legacy 12h process wall cap includes build/solve/output; independent validation excluded.',
           fairness='Nodes/edges/layers: all five methods sequential on one host per dimension; all heuristics precede MILP. Threads: MILP only, previous heuristics reused from a DIFFERENT host by explicit user choice; disclose cross-node timing limitation.',
           thread_heuristics_reference='/mnt/cpfs_A100/ling/DRS_ling/ndrs-bench/scalability-four-legacy-20261015-092200',
           thread_heuristics_filter=dict(graph_key='n1000000_m6000000_l4_r0',repeat=0,methods=HEURISTICS),
           input_plan_sha256=digest(batch/'input_plan.json'),
           scripts_sha256={n:digest(batch/n) for n in ['launcher.py','fullgraph_12h.py','submit_ndrs_dlc.py']},
           source_sha256={str(p.relative_to(source)):digest(p) for name in ['src','include'] for p in (source/name).rglob('*') if p.is_file()})
    save(batch/'manifest.json',m)
    save(batch/'schedule_checks.json',dict(passed=True,expected_cases=80,
         per_dimension={d:dict(total=sum(c['dimension']==d for c in cases),
             heuristics=sum(c['dimension']==d and c['method']!='MILP' for c in cases),
             milp=sum(c['dimension']==d and c['method']=='MILP' for c in cases)) for d in DIMENSIONS},
         heuristic_before_milp=True,graph_count=13,graph_replicates=1,run_repeats=1))
    print(batch,flush=True)


def summarize(batch,m,dim):
    counts=collections.defaultdict(collections.Counter)
    expected=collections.Counter(c['method'] for c in m['cases'] if c['dimension']==dim)
    for c in m['cases']:
        if c['dimension']!=dim:continue
        p=batch/'results'/c['key']/'result.json'
        if not p.exists():continue
        r=json.loads(p.read_text());v=counts[c['method']]
        v['ended']+=1;v[r['status']]+=1
        v['validated']+=int(bool(r.get('validation_passed')))
        v['proven']+=int(bool(r.get('optimality_proved')))
    save(batch/(dim+'.summary.json'),{method:dict(expected=expected[method],**counts[method]) for method in expected})


def one(batch,key):
    os.umask(0o077)
    m=json.loads((batch/'manifest.json').read_text())
    for name,h in m['scripts_sha256'].items():assert digest(batch/name)==h
    c=next(c for c in m['cases'] if c['key']==key)
    cpus=sorted(os.sched_getaffinity(0));assert len(cpus)>=c['threads']
    os.sched_setaffinity(0,cpus[:c['threads']])
    os.environ['NDRS_GUROBI_LOG']='1'
    execute(batch,m,c)


def worker(batch,dim):
    os.umask(0o077)
    m=json.loads((batch/'manifest.json').read_text())
    for name,h in m['scripts_sha256'].items():assert digest(batch/name)==h
    cpus=sorted(os.sched_getaffinity(0));assert len(cpus)>=16
    os.sched_setaffinity(0,cpus[:16])
    host=dict(hostname=socket.gethostname(),affinity=sorted(os.sched_getaffinity(0)))
    hp=batch/(dim+'.host.json')
    if hp.exists():assert json.loads(hp.read_text())==host,'Refuse different-node resume'
    else:save(hp,host)
    seq=[c for c in m['cases'] if c['dimension']==dim]
    entered_milp=False
    for index,c in enumerate(seq):
        if c['method']=='MILP' and not entered_milp:
            assert all((batch/'results'/h['key']/'result.json').exists() for h in seq if h['method']!='MILP')
            save(batch/(dim+'.heuristics_done.json'),dict(completed=True,utc=datetime.now(timezone.utc).isoformat()))
            pred=m['predecessors'][dim];not_before=m['not_before_epoch']
            save(batch/(dim+'.progress.json'),dict(state='waiting_license',predecessor=pred))
            if pred:
                gate=batch/(pred+'.milp_done.json')
                while not gate.exists():time.sleep(15)
                done=json.loads(gate.read_text());assert done['completed']
                not_before=max(not_before,done['next_start_epoch'])
            while time.time()<not_before:time.sleep(max(.01,min(15,not_before-time.time())))
            entered_milp=True
        p=batch/'results'/c['key']/'result.json'
        if p.exists():continue
        for attempt in range(3):
            save(batch/(dim+'.progress.json'),dict(state='executing',index=index,total=len(seq),case=c,
                                                 utc=datetime.now(timezone.utc).isoformat()))
            # Preserve incomplete evidence from a crashed infrastructure attempt.
            if p.parent.exists() and not p.exists():
                archive=batch/'interrupted';archive.mkdir(exist_ok=True)
                p.parent.rename(archive/(c['key']+'_'+str(time.time_ns())))
            subprocess.run([sys.executable,str(batch/'launcher.py'),'one','--batch',str(batch),'--key',c['key']],check=True)
            r=json.loads(p.read_text())
            if r.get('diagnostic')!='license_service_check_log':break
            if attempt==2:raise RuntimeError('Repeated WLS error; keep evidence')
            archive=batch/'license_retries';archive.mkdir(exist_ok=True)
            p.parent.rename(archive/(c['key']+'_'+str(time.time_ns())))
            save(batch/(dim+'.progress.json'),dict(state='license_retry_cooldown',case=c['key']))
            time.sleep(360)
        summarize(batch,m,dim)
    save(batch/(dim+'.milp_done.json'),dict(completed=True,next_start_epoch=time.time()+360))
    summarize(batch,m,dim)
    save(batch/(dim+'.progress.json'),dict(state='finished',cases=len(seq)))


def submit(batch):
    m=json.loads((batch/'manifest.json').read_text())
    assert json.loads((batch/'schedule_checks.json').read_text())['passed']
    for name,h in m['scripts_sha256'].items():assert digest(batch/name)==h
    jp=batch/'jobs.json';jobs=json.loads(jp.read_text()) if jp.exists() else []
    for d in DIMENSIONS:
        if any(j['dimension']==d for j in jobs):continue
        pending=batch/(d+'.submitting.json');assert not pending.exists(),'inspect ambiguous submission'
        req=json.loads((REF/'CFD.request.json').read_text())
        req['DisplayName']='ndrs-scalability-'+d+'-'+batch.name[-6:]
        req['Priority']=m.get('priority',9)
        req['JobMaxRunningTimeMinutes']=0
        req['UserCommand']=shlex.join(['python3',str(batch/'launcher.py'),'worker','--batch',str(batch),'--dimension',d])
        assert len(req['JobSpecs'])==1 and req['JobSpecs'][0]['PodCount']==1
        req['JobSpecs'][0]['ResourceConfig']={'CPU':'16','GPU':'0','Memory':'1600Gi'}
        save(pending,req)
        q=subprocess.run([CLI,'pai-dlc','CreateJob','--region',REGION,'--body',json.dumps(req)],capture_output=True,text=True,timeout=120)
        (batch/(d+'.submission.log')).write_text(sanitized(q.stdout+'\n'+q.stderr))
        if q.returncode:raise RuntimeError('submission failed; inspect sanitized log')
        j=dict(dimension=d,job_id=json.loads(q.stdout)['JobId']);jobs.append(j);save(jp,jobs)
        pending.rename(batch/(d+'.request.json'));print(json.dumps(j),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['prepare','submit','worker','one'])
    p.add_argument('--batch',type=Path,required=True);p.add_argument('--dimension',choices=DIMENSIONS);p.add_argument('--key')
    a=p.parse_args();b=a.batch.resolve()
    if a.action=='prepare':prepare(b)
    elif a.action=='submit':submit(b)
    elif a.action=='worker':worker(b,a.dimension)
    else:one(b,a.key)
