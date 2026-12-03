"""Freeze baseline binaries; one CPU-only DLC job per real dataset."""
import argparse
import csv
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
from fullgraph_12h import ROOT, digest, save, execute
from simple_baselines_dlc import DATASETS, request, submit_once

METHODS = ['BSP', 'WRP', 'RRP']

def prepare(batch):
    if (batch/'manifest.json').exists():
        return
    frozen=batch/'frozen'
    frozen.mkdir(parents=True,exist_ok=False)
    for name in ['fullgraph_12h.py','simple_baselines_dlc.py','submit_ndrs_dlc.py','run_simple_baseline_batch.py']:
        shutil.copy2(ROOT/'scripts'/name,frozen/name)
    for directory in ['src','include']:
        shutil.copytree(ROOT/directory,frozen/directory)
    shutil.copy2(ROOT/'Makefile',frozen/'Makefile')
    binaries={}
    for method in METHODS:
        path=frozen/f'{method}NDRSParallel.exe'
        shutil.copy2(ROOT/'build/bin'/path.name,path)
        binaries[method]=(str(path),digest(path))
    inputs={}; cases=[]
    def add(key,path,dataset,sha=None,labels=None):
        if not path.is_file(): raise FileNotFoundError(path)
        inputs[key]=dict(path=str(path),sha256=sha or digest(path),memory_gib=1600)
        for method in METHODS:
            cases.append(dict(key=key+'_'+method,dataset=key,group=dataset,method=method,
                threads=16,variant='parallel',binary=binaries[method][0],binary_sha256=binaries[method][1],
                labels=str(labels) if labels else None))
    for dataset in DATASETS:
        add(dataset,ROOT/'datasets_preprocessed'/dataset/'graph_ndrs_local.txt',dataset)
    for cohort in ['CFD_injected_hnsn_20261103','CFD_injected_hnsn_seed20261105']:
        base=ROOT/'datasets_preprocessed'/cohort
        with (base/'index.csv').open() as f:
            for row in csv.DictReader(f):
                folder=base/row['path']
                add(cohort+'_'+row['case_id'],folder/'graph_ndrs_local.txt','CFD',row['graph_sha256'],folder/'labels.json')
    save(batch/'manifest.json',dict(datasets=inputs,cases=cases,wall_seconds=43200,
        sdk=str(ROOT/'.deps/gurobi1303/linux64'),license=str(ROOT/'gurobi.lic'),
        comparison_note='New baselines share a node per dataset; historical methods ran on other nodes.',
        deferred=['Original selected subgraphs and scalability inputs unavailable on new mount'],
        runner_hashes={p.name:digest(p) for p in frozen.glob('*.py')}))

def worker(batch,key):
    manifest=json.loads((batch/'manifest.json').read_text())
    for name,sha in manifest['runner_hashes'].items():
        assert digest(batch/'frozen'/name)==sha, name
    case=next(c for c in manifest['cases'] if c['key']==key)
    execute(batch,manifest,case)
    if case['labels']:
        result_path=batch/'results'/key/'result.json'
        result=json.loads(result_path.read_text())
        if result['validation_passed']:
            labels=json.loads(Path(case['labels']).read_text())
            lines=(result_path.parent/'solution.txt').read_text().splitlines()[4:]
            selected={tuple(map(int,l.split())) for l in lines if l.strip()}
            metrics={}
            for name,truth,pred in [('nodes',set(map(tuple,labels['injected_nodes'])),selected),
                ('intermediaries',set(map(tuple,labels['intermediary_nodes'])),{v for v in selected if v[0]==1})]:
                tp=len(truth&pred); p=tp/len(pred) if pred else 0; r=tp/len(truth) if truth else 0
                metrics[name]=dict(precision=p,recall=r,f1=2*p*r/(p+r) if p+r else 0,exact=pred==truth)
            result['recovery']=metrics
            save(result_path,result)

def run(batch,dataset):
    manifest=json.loads((batch/'manifest.json').read_text())
    save(batch/(dataset+'.host.json'),dict(host=os.uname().nodename,cpu_affinity=sorted(os.sched_getaffinity(0))))
    failures=[]
    for case in manifest['cases']:
        if case['group']!=dataset: continue
        p=subprocess.run([sys.executable,str(batch/'frozen/run_simple_baseline_batch.py'),
                          'worker','--batch',str(batch),'--key',case['key']])
        if p.returncode: failures.append(case['key'])
    save(batch/(dataset+'.completed.json'),dict(worker_failures=failures))
    if failures: raise RuntimeError(f'{len(failures)} worker failures')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['submit','run','worker'])
    p.add_argument('--batch',type=Path,required=True);p.add_argument('--dataset');p.add_argument('--key')
    a=p.parse_args();batch=a.batch.resolve();batch.mkdir(parents=True,exist_ok=True)
    if a.action=='worker':worker(batch,a.key)
    elif a.action=='run':run(batch,a.dataset)
    else:
        prepare(batch)
        for dataset in DATASETS:
            command=shlex.join(['python3',str(batch/'frozen/run_simple_baseline_batch.py'),'run',
                               '--batch',str(batch),'--dataset',dataset])
            submit_once(batch,dataset,request('ndrs-baselines-'+dataset.lower().replace('_','-')+'-20261105',command))
