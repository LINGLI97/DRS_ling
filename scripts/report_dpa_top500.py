"""Explicit DPA-conditioned subset, not an unbiased benchmark comparison."""
import argparse
import csv
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from statistics import fmean

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

DATASETS = ['Patents', 'Wikipedia_Clickstream']
METHODS = ['DPA', 'SNP', 'SLP', 'CGP']
COLORS = ['#2878b5', '#e49b24', '#41a57a', '#d65f5f']


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def csv_write(path, rows):
    with path.open('x', newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--snapshot',type=Path,required=True)
    p.add_argument('--samples',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
    snapshot=json.loads(a.snapshot.read_text())
    rows=snapshot['results']
    lookup={(r['dataset'],r['sample_id'],r['method']):r for r in rows}
    selections=[];cases=[];means=[];selected_ids={}
    for ds in DATASETS:
        candidates=[r for r in rows if r['dataset']==ds and r['method']=='DPA' and r.get('validation_passed')]
        assert len(candidates)==1000 and len({r['sample_id'] for r in candidates})==1000
        ranked=sorted(candidates,key=lambda r:(-r['recomputed_objective'],r['sample_id']))
        selected=ranked[:500];ids=[r['sample_id'] for r in selected];selected_ids[ds]=ids
        common=[i for i in ids if all(lookup[(ds,i,m)].get('validation_passed') for m in METHODS)]
        destination=a.output/ds;destination.mkdir()
        parent=json.loads((a.samples/ds/'manifest.json').read_text())
        originals={r['sample_id']:r for r in parent['rows']}
        for rank,r in enumerate(selected,1):
            sid=r['sample_id'];original=originals[sid]
            src=a.samples/ds/f'sample_{sid:03d}.txt'
            mapping=src.with_suffix('.mapping.csv')
            assert digest(src)==original['sha256']
            assert digest(mapping)==original['mapping_sha256']
            # Check that these are the exact inputs used for the reported timings.
            assert digest(Path(r['input']))==original['sha256']
            dst=destination/src.name;shutil.copy2(src,dst);shutil.copy2(mapping,destination/mapping.name)
            assert digest(dst)==original['sha256']
            selections.append(dict(dataset=ds,rank=rank,sample_id=sid,dpa_objective=r['recomputed_objective'],
                                   nodes=original['nodes'],edges=original['edges'],seed=original['seed'],
                                   path=str(dst.resolve()),sha256=original['sha256'],mapping_sha256=original['mapping_sha256']))
        for method in METHODS:
            group=[lookup[(ds,i,method)] for i in ids]
            valid=[r for r in group if r.get('validation_passed')]
            for r in group:
                cases.append(dict(dataset=ds,sample_id=r['sample_id'],method=method,status=r['status'],
                                  valid=r.get('validation_passed',False),objective=r.get('recomputed_objective'),
                                  query_seconds=r.get('query_seconds'),build_seconds=r.get('build_seconds'),wall_seconds=r.get('wall_seconds')))
            paired=[lookup[(ds,i,method)] for i in common]
            means.append(dict(dataset=ds,method=method,selected=500,valid=len(valid),failed=500-len(valid),
                              mean_objective=fmean(r['recomputed_objective'] for r in valid),
                              mean_query_seconds=fmean(r['query_seconds'] for r in valid),
                              mean_build_seconds=fmean(r['build_seconds'] for r in valid),
                              mean_wall_seconds=fmean(r['wall_seconds'] for r in valid),
                              common_n=len(common),common_mean_objective=fmean(r['recomputed_objective'] for r in paired),
                              common_mean_query_seconds=fmean(r['query_seconds'] for r in paired)))
    csv_write(a.output/'selection.csv',selections)
    csv_write(a.output/'cases.csv',cases)
    csv_write(a.output/'means.csv',means)
    (a.output/'selection_manifest.json').write_text(json.dumps(dict(
        created_utc=datetime.now(timezone.utc).isoformat(),source_snapshot=str(a.snapshot.resolve()),
        source_snapshot_sha256=digest(a.snapshot),source_samples=str(a.samples.resolve()),
        selection='For each dataset, descending DPA validated raw objective; ties broken by ascending original sample_id; exactly 500 of 1000.',
        limitation='Post-hoc selection on DPA performance favors DPA. This is not representative of the full random sample and cannot establish an unbiased method ranking.',
        timing='Existing same-node parallel runs, no reruns. Means use valid results only; missing results are not zeros. Query time excludes construction and validation.',
        selected_ids=selected_ids,summary=means),indent=2)+'\n')
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,'axes.spines.top':False,'axes.spines.right':False,'savefig.dpi':170})
    for field,title,ylabel,name in [
        ('mean_objective','Mean Solution Objective','Mean objective (higher is better)','mean_solution'),
        ('mean_query_seconds','Mean Solve Time','Mean solve time (seconds, log scale)','mean_time')]:
        fig,ax=plt.subplots(figsize=(11,6.6));fig.subplots_adjust(left=.10,right=.98,bottom=.24,top=.75)
        is_time=field=='mean_query_seconds'
        if is_time:ax.set_yscale('log')
        vals=[r[field] for r in means]
        ax.set_ylim((min(vals)*.5,max(vals)*3) if is_time else (0,max(vals)*1.32))
        ax.grid(axis='y',alpha=.2);ax.set_axisbelow(True)
        for di,ds in enumerate(DATASETS):
            for mi,m in enumerate(METHODS):
                r=next(r for r in means if r['dataset']==ds and r['method']==m)
                x=di+(mi-1.5)*.19;v=r[field]
                ax.bar(x,v,width=.16,color=COLORS[mi],edgecolor='white',hatch='///' if r['valid']<500 else None)
                ax.annotate(f'{v:.4g}\nn={r["valid"]}',(x,v),xytext=(0,6),textcoords='offset points',ha='center',fontsize=10)
        ax.set_xticks([0,1],['Patents','Wikipedia']);ax.set_ylabel(ylabel)
        fig.suptitle('DPA-selected Top 500 | '+title,fontsize=18,y=.98)
        fig.text(.5,.92,'Top 500 of 1,000 by DPA objective in each dataset | Parallel: 16 configured threads',ha='center',fontsize=10)
        fig.legend(handles=[Patch(facecolor=c,label=m) for c,m in zip(COLORS,METHODS)],loc='upper center',bbox_to_anchor=(.5,.88),ncol=4,frameon=False)
        fig.text(.1,.07,'Selection is conditioned on DPA performance and favors DPA; this is NOT an unbiased benchmark.\n'
                 'All methods use the same selected IDs. Means exclude invalid solutions; n gives valid counts.\n'
                 'Hatched bars have failures. Time excludes graph construction and validation.',fontsize=10,color='#555',linespacing=1.6)
        for ext in ['png','pdf']:fig.savefig(a.output/(name+'.'+ext))
        plt.close(fig)
    print(json.dumps(means,indent=2))
    print(a.output)


if __name__=='__main__':main()
