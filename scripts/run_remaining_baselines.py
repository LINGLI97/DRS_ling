"""Resume original selected-subgraph and scalability baselines after migration."""
import argparse
import json
from pathlib import Path
import shlex
import shutil
from datetime import datetime, timezone
from fullgraph_12h import ROOT, digest, save
from simple_baselines_dlc import DATASETS, request, submit_once

METHODS=['WRP','RRP','BSP']
ORIGINAL=ROOT/'build/ndrs-bench/baselines-three-new-resource-20261105'

def prepare(batch,data_root):
    if (batch/'manifest.json').exists():
        m=json.loads((batch/'manifest.json').read_text())
        assert m['migrated_data_root']==str(data_root)
        return m
    frozen=batch/'frozen'
    shutil.copytree(ORIGINAL/'frozen',frozen)
    original=json.loads((ORIGINAL/'manifest.json').read_text())
    binaries={}
    for method in METHODS:
        path=frozen/f'{method}NDRSParallel.exe'
        expected=next(c['binary_sha256'] for c in original['cases'] if c['method']==method)
        assert digest(path)==expected
        binaries[method]=(str(path),expected)
    inputs={};cases=[];selection={};points=[];groups=[]
    def add_input(key,path,sha):
        assert path.is_file(),str(path)
        actual=digest(path)
        assert actual==sha, f'Input hash mismatch: {path}'
        inputs[key]=dict(path=str(path),sha256=sha,memory_gib=1600)
    def add_cases(key,group,threads,**extra):
        keys=[]
        for method in METHODS:
            ck=f'{key}_p{threads}_{method}';keys.append(ck)
            cases.append(dict(key=ck,dataset=key,group=group,method=method,threads=threads,
                variant='parallel',binary=binaries[method][0],binary_sha256=binaries[method][1],
                labels=None,**extra))
        return keys
    for dataset in DATASETS:
        cohort='dpa-conditioned-new-20261014-004500' if dataset in ['Patents','Wikipedia_Clickstream'] else 'conditioned-three-all-20261014-155900'
        base=data_root/'ndrs-bench'/cohort/'selected'/dataset
        selected=json.loads((base/'manifest.json').read_text())
        assert len(selected['rows'])==500
        assert {r['selected_id'] for r in selected['rows']}==set(range(500))
        group='small_'+dataset;groups.append(group)
        selection[dataset]=dict(manifest=str(base/'manifest.json'),sha256=digest(base/'manifest.json'),
            warning=selected.get('warning'),selection_rule=selected.get('selection_rule'))
        for row in sorted(selected['rows'],key=lambda r:r['selected_id']):
            sid=row['selected_id'];path=base/f'sample_{sid:03d}.txt'
            assert digest(path.with_suffix('.mapping.csv'))==row['mapping_sha256']
            key=f'small_{dataset}_{sid:03d}';add_input(key,path,row['sha256'])
            add_cases(key,group,16,sample_id=sid,source_dataset=dataset,
                      candidate_id=row['candidate_id'],family='selected_subgraphs')
        print('verified_selected',dataset,500,flush=True)
    base=data_root/'datasets_preprocessed/scalability_small_single_20261015'
    plan=json.loads((base/'plan.json').read_text())
    assert len(plan['graphs'])==13 and len(plan['points'])==20 and plan['replicates']==1
    for graph in plan['graphs']:
        meta=json.loads((base/(graph+'.json')).read_text())
        assert meta['validation']['passed']
        add_input(graph,base/(graph+'.txt'),meta['sha256'])
    reused={}
    for point in plan['points']:
        assert len(point['graphs'])==1
        graph=point['graphs'][0];threads=point['threads'];group='scale_'+point['dimension']
        if group not in groups:groups.append(group)
        identity=(graph,threads)
        if identity not in reused:
            reused[identity]=add_cases(graph,group,threads,family='scalability')
        points.append(dict(point,result_keys=reused[identity]))
    assert len(cases)==7500+51 and len({c['key'] for c in cases})==len(cases)
    cases.sort(key=lambda c:(groups.index(c['group']),METHODS.index(c['method']),c['key']))
    m=dict(created_utc=datetime.now(timezone.utc).isoformat(),datasets=inputs,cases=cases,
        wall_seconds=43200,sdk=original['sdk'],license=original['license'],groups=groups,
        migrated_data_root=str(data_root),selection=selection,scalability_points=points,
        baseline_source=str(ORIGINAL),
        comparison_note='Only new baselines rerun; historical methods used different machines. Selected cohorts are DPA-conditioned, not representative random samples.',
        common_point_note='Identical graph/thread settings are solved once and referenced by multiple series.',
        runner_hashes={p.name:digest(p) for p in frozen.glob('*.py')})
    save(batch/'manifest.json',m)
    print('verified_inputs',len(inputs),'runs',len(cases),'jobs',len(groups),flush=True)
    return m

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['prepare','submit'])
    p.add_argument('--batch',type=Path,required=True)
    p.add_argument('--data-root',type=Path,default=Path('/mnt/workspace/ling_cpfs/DRS_ling'))
    a=p.parse_args();batch=a.batch.resolve();batch.mkdir(parents=True,exist_ok=True)
    m=prepare(batch,a.data_root.resolve())
    if a.action=='submit':
        for group in m['groups']:
            command=shlex.join(['python3',str(batch/'frozen/run_simple_baseline_batch.py'),
                               'run','--batch',str(batch),'--dataset',group])
            req=request('ndrs-baselines-'+group.lower().replace('_','-')+'-20261106',command)
            submit_once(batch,group,req)
