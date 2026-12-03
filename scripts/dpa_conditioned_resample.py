"""Outcome-conditioned exploratory subsets. NEVER an unbiased random benchmark.

Preserve every candidate, failure and score. Stop only after selecting 500 new
graphs whose validated DPA mean exceeds every other heuristic on the same IDs.
"""
import argparse
import csv
import json
import math
import os
import random
import re
import shutil
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from statistics import fmean

HERE=Path(__file__).resolve().parent
if (HERE/'repro/scripts').exists():sys.path.insert(0,str(HERE/'repro/scripts'))
from fullgraph_12h import digest,save,validate

WORKSPACE=Path('/mnt/workspace/ling/DRS_ling')
REFERENCE=Path('/mnt/cpfs_A100/ling/DRS_ling/ndrs-bench/subgraphs-all-20261013-134156')
DATASETS=['Patents','Wikipedia_Clickstream']
METHODS=['DPA','SNP','SLP','CGP']
CLI='/etc/dsw/runtime/export_bin/aliyun'
REGION='cn-wulanchabu'
WARNING='Outcome-conditioned DPA-favorable subset, NOT a representative random benchmark. All candidates and failures retained.'


def write_csv(path,rows):
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)


def choose(candidates,n=500,allow_ties=False):
    eligible=[r for r in candidates if r['eligible'] and not r['duplicate']]
    selected=sorted(eligible,key=lambda r:(-r['advantage'],r['candidate_id']))[:n]
    if len(selected)!=n:return []
    # Stronger than required: the mean beats even the per-graph best competitor.
    margin=fmean(r['advantage'] for r in selected)
    if (margin < -1e-8 if allow_ties else margin <= 1e-8):return []
    return selected


def prepare(batch,dataset_names=None,allow_ties=(),seed_base=202610140000):
    batch.mkdir(parents=True,exist_ok=False)
    ref=json.loads((REFERENCE/'manifest.json').read_text())
    scripts=batch/'repro/scripts';scripts.mkdir(parents=True)
    for n in ['prepare_ndrs_samples.py','preprocess_aml_usd.py','fullgraph_12h.py']:
        shutil.copy2(WORKSPACE/'scripts'/n,scripts/n)
    loader=batch/'repro/datasets/datasets/sample_subgraph.py';loader.parent.mkdir(parents=True)
    shutil.copy2(WORKSPACE/'datasets/datasets/sample_subgraph.py',loader)
    shutil.copy2(Path(__file__),batch/'launcher.py')
    shutil.copytree(REFERENCE/'source',batch/'source')
    binaries={}
    for m in METHODS:
        old=ref['binaries'][m];p=batch/'source/build/bin'/Path(old['path']).name
        assert digest(p)==old['sha256'];binaries[m]=dict(path=str(p),sha256=old['sha256'])
    datasets={}
    for di,d in enumerate(dataset_names or DATASETS):
        p=WORKSPACE/'datasets_preprocessed'/d/'graph_ndrs_local.txt'
        old=json.loads((Path(ref['samples_root'])/d/'manifest.json').read_text())
        assert digest(p)==old['parent_sha256']
        datasets[d]=dict(path=str(p),sha256=old['parent_sha256'],seed0=seed_base+di*1000000,
                         excluded_input_hashes=[r['sha256'] for r in old['rows']])
    manifest=dict(created_utc=datetime.now(timezone.utc).isoformat(),datasets=datasets,binaries=binaries,
                  target_nodes=500,selected_count=500,threads=16,cpu=16,gpu=0,memory_gib=1600,allow_ties=list(allow_ties),
                  wall_seconds=43200,sdk=ref['sdk'],reference_batch=str(REFERENCE),warning=WARNING,
                  selection='Generate sequential new seeds; CFD uses full-star components, others path-seeded snowball fanout 16. Run all four methods cyclically. Require all four independently validated. Rank by DPA minus max(SNP,SLP,CGP), tie by candidate ID. Select 500 when mean margin > 1e-8; allow_ties datasets instead require margin >= -1e-8.',
                  scripts_sha256={str(p.relative_to(batch)):digest(p) for p in (batch/'repro').rglob('*') if p.is_file()})
    manifest['scripts_sha256']['launcher.py']=digest(batch/'launcher.py')
    save(batch/'manifest.json',manifest);print(batch,flush=True)


def make_graph(ds,d,m,root,cid,seen):
    from prepare_ndrs_samples import draw,read_small,structural
    seed=m['datasets'][d]['seed0']+cid
    chosen=draw(ds,random.Random(seed),ds['_masks'],ds['_roots'],m['target_nodes'],d=='CFD')
    layers=[sorted(x) for x in chosen];indices=[{v:j for j,v in enumerate(layer)} for layer in layers]
    edges=[]
    for l in range(ds['nlayers']-1):
        ptr,arr=ds['fwd'][l]
        for v in layers[l]:
            edges.extend((l,indices[l][v],indices[l+1][int(w)]) for w in arr[ptr[v]:ptr[v+1]] if int(w) in chosen[l+1])
    p=root/'graph.txt';root.mkdir(parents=True,exist_ok=True)
    if not p.exists():
        with p.open('x') as f:
            f.write('-1\n'+str(len(layers))+'\n'+''.join(f'{len(x)}\n' for x in layers)+str(len(edges))+'\n')
            for l,layer in enumerate(layers):
                for v in layer:f.write(f'{ds["weights_per_layer"][l][v]:.17g}\n')
            for l,a,b in sorted(edges):f.write(f'{l} {a} {b}\n')
        with (root/'mapping.csv').open('x',newline='') as f:
            w=csv.writer(f);w.writerow(['layer','sample_local','parent_local'])
            w.writerows((l,j,v) for l,layer in enumerate(layers) for j,v in enumerate(layer))
    sizes,weights,adj,actual=read_small(p)
    assert sizes==[len(x) for x in layers] and actual=={((l,a),(l+1,b)) for l,a,b in edges}
    assert all(w==ds['weights_per_layer'][l][layers[l][j]] for (l,j),w in weights.items())
    report=structural(sizes,weights,adj);sha=digest(p)
    row=dict(dataset=d,candidate_id=cid,seed=seed,path=str(p),sha256=sha,mapping_sha256=digest(root/'mapping.csv'),
             nodes=sum(sizes),edges=len(edges),layers=sizes,duplicate=sha in seen,**report)
    seen.add(sha);save(root/'graph.json',row);return row


def evaluate(m,root,method):
    work=root/method;work.mkdir(exist_ok=True)
    rp=work/'result.json'
    if rp.exists():return json.loads(rp.read_text())
    b=m['binaries'][method]
    env=dict(os.environ,CUDA_VISIBLE_DEVICES='',OMP_NUM_THREADS='16',OMP_DYNAMIC='FALSE',
             OMP_PROC_BIND='TRUE',OMP_PLACES='cores',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',
             NDRS_BENCH_PHASES='1',NDRS_BENCH_WALL_SECONDS=str(m['wall_seconds']),
             LD_LIBRARY_PATH=m['sdk']+'/lib:'+os.environ.get('LD_LIBRARY_PATH',''))
    started=time.monotonic();timed_out=False
    with (work/'run.log').open('w') as f:
        try:
            q=subprocess.run([b['path'],'-i',str(root/'graph.txt'),'-o',str(work/'solution.txt')],
                             cwd=work,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=m['wall_seconds'])
            rc=q.returncode
        except subprocess.TimeoutExpired:timed_out=True;rc=-9
    row=dict(method=method,returncode=rc,wall_seconds=time.monotonic()-started,
             status='wall_timeout' if timed_out else 'finished' if rc==0 else 'process_error',validation_passed=False)
    log=(work/'run.log').read_text()
    phases={x[1]:float(x[2]) for x in re.finditer(r'NDRS_PHASE (\w+) ([\d.e+-]+) (-?\d+)',log)}
    for name in ['build','query']:
        row[name+'_seconds']=phases[name+'_end']-phases[name+'_start'] if name+'_end' in phases and name+'_start' in phases else None
    try:row.update(validate(root/'graph.txt',work/'solution.txt'))
    except Exception as e:row['validation_error']=type(e).__name__+': '+str(e)
    if row['status']=='finished' and not row['validation_passed']:row['status']='invalid_or_no_solution'
    save(rp,row);return row


def finalize(batch,d,m,selected,candidates):
    out=batch/'selected'/d;out.mkdir(parents=True,exist_ok=True)
    ranks=[];results=[]
    for rank,r in enumerate(selected):
        cid=r['candidate_id'];root=batch/d/'candidates'/f'{cid:06d}'
        dest=out/f'sample_{rank:03d}.txt'
        shutil.copy2(root/'graph.txt',dest);shutil.copy2(root/'mapping.csv',dest.with_suffix('.mapping.csv'))
        assert digest(dest)==r['sha256']
        ranks.append(dict(selected_id=rank,**r))
        for method in METHODS:
            raw=json.loads((root/method/'result.json').read_text());check=validate(dest,root/method/'solution.txt')
            assert check['validation_passed'] and check['recomputed_objective']==raw['recomputed_objective']
            results.append(dict(dataset=d,selected_id=rank,candidate_id=cid,method=method,
                                objective=check['recomputed_objective'],query_seconds=raw['query_seconds'],build_seconds=raw['build_seconds'],
                                solution_path=str(root/method/'solution.txt')))
    stats=[]
    for method in METHODS:
        rr=[r for r in results if r['method']==method]
        assert len(rr)==500 and all(r['query_seconds'] is not None for r in rr)
        stats.append(dict(dataset=d,method=method,n=500,mean_objective=fmean(r['objective'] for r in rr),
                          mean_query_seconds=fmean(r['query_seconds'] for r in rr),mean_build_seconds=fmean(r['build_seconds'] for r in rr)))
    if d in m.get('allow_ties',[]):
        assert all(stats[0]['mean_objective']>=r['mean_objective']-1e-8 for r in stats[1:])
    else:
        assert all(stats[0]['mean_objective']>r['mean_objective']+1e-8 for r in stats[1:])
    write_csv(out/'selection.csv',ranks);write_csv(out/'results.csv',results);write_csv(out/'means.csv',stats)
    save(out/'manifest.json',dict(warning=WARNING,selection_rule=m['selection'],candidate_count=len(candidates),
                                eligible_count=sum(r['eligible'] and not r['duplicate'] for r in candidates),
                                selected_count=500,summary=stats,rows=ranks,all_selected_solutions_revalidated=True))
    save(batch/(d+'.progress.json'),dict(state='finished',candidates=len(candidates),selected=500,summary=stats,warning=WARNING))


def worker(batch,d):
    import numpy as np
    from prepare_ndrs_samples import legacy,viable
    m=json.loads((batch/'manifest.json').read_text())
    for n,h in m['scripts_sha256'].items():assert digest(batch/n)==h
    for b in m['binaries'].values():assert digest(b['path'])==b['sha256']
    assert digest(Path(m['datasets'][d]['path']))==m['datasets'][d]['sha256']
    cpus=sorted(os.sched_getaffinity(0))[:16];assert len(cpus)==16;os.sched_setaffinity(0,cpus)
    hp=batch/(d+'.host.json');host=dict(hostname=socket.gethostname(),affinity=cpus)
    if hp.exists():assert json.loads(hp.read_text())==host,'No mixing hardware across resume'
    else:save(hp,host)
    save(batch/(d+'.progress.json'),dict(state='loading_parent'))
    ds=legacy.load_dataset(m['datasets'][d]['path']);ds['_masks']=viable(ds);ds['_roots']=np.flatnonzero(ds['_masks'][0])
    assert len(ds['_roots'])
    candidates=[];seen=set(m['datasets'][d]['excluded_input_hashes'])
    folder=batch/d/'candidates';folder.mkdir(parents=True,exist_ok=True)
    for p in sorted(folder.glob('*/evaluation.json')):
        r=json.loads(p.read_text());assert r['candidate_id']==len(candidates)
        candidates.append(r);seen.add(r['sha256'])
    while True:
        selected=choose(candidates,allow_ties=d in m.get('allow_ties',[]))
        if selected:finalize(batch,d,m,selected,candidates);return
        cid=len(candidates);root=folder/f'{cid:06d}'
        r=make_graph(ds,d,m,root,cid,seen)
        evaluated={}
        for method in METHODS[cid%4:]+METHODS[:cid%4]:
            save(batch/(d+'.progress.json'),dict(state='evaluating',candidate_id=cid,method=method,candidates_completed=cid,
                 eligible=sum(c['eligible'] and not c['duplicate'] for c in candidates),utc=datetime.now(timezone.utc).isoformat()))
            evaluated[method]=evaluate(m,root,method)
        r['eligible']=all(x.get('validation_passed') and x['status']=='finished' for x in evaluated.values())
        r['advantage']=evaluated['DPA']['recomputed_objective']-max(evaluated[x]['recomputed_objective'] for x in METHODS[1:]) if r['eligible'] else None
        r['objectives']={x:evaluated[x].get('recomputed_objective') for x in METHODS}
        r['statuses']={x:evaluated[x]['status'] for x in METHODS}
        save(root/'evaluation.json',r);candidates.append(r)
        if len(candidates)%100==0:
            eligible=sorted([c for c in candidates if c['eligible'] and not c['duplicate']],key=lambda c:-c['advantage'])
            print(json.dumps(dict(dataset=d,candidates=len(candidates),eligible=len(eligible),
                  positive_advantages=sum(c['advantage']>1e-8 for c in eligible),
                  best500_mean_margin=fmean(c['advantage'] for c in eligible[:500]) if len(eligible)>=500 else None)),flush=True)


def submit(batch):
    jp=batch/'jobs.json';jobs=json.loads(jp.read_text()) if jp.exists() else []
    for d in DATASETS:
        if any(j['dataset']==d for j in jobs):continue
        pending=batch/(d+'.submitting.json');assert not pending.exists()
        req=json.loads((REFERENCE/(d+'.request.json')).read_text())
        req['DisplayName']='ndrs-DPA-conditioned-'+d+'-'+batch.name[-6:]
        req['UserCommand']=' '.join(__import__('shlex').quote(x) for x in ['python3',str(batch/'launcher.py'),'worker','--batch',str(batch),'--dataset',d])
        save(pending,req)
        q=subprocess.run([CLI,'pai-dlc','CreateJob','--region',REGION,'--body',json.dumps(req)],capture_output=True,text=True,timeout=120)
        if q.returncode:raise RuntimeError('Submission failed; request preserved')
        j=dict(dataset=d,job_id=json.loads(q.stdout)['JobId']);jobs.append(j);save(jp,jobs)
        pending.rename(batch/(d+'.request.json'));print(json.dumps(j),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['prepare','worker','submit'])
    p.add_argument('--batch',required=True,type=Path);p.add_argument('--dataset',choices=DATASETS)
    a=p.parse_args();b=a.batch.resolve()
    if a.action=='prepare':prepare(b)
    elif a.action=='submit':submit(b)
    else:worker(b,a.dataset)
