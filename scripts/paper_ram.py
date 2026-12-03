"""Recover full-graph and scalability process peak RSS; never infer missing peaks.

Default: emit an apply_patch patch for aggregate CSV and coverage JSON.
--plot: draw English RAM figures from the saved CSV, without running solvers.
"""
import argparse
import collections
import csv
import difflib
import io
import json
import math
from pathlib import Path
import statistics

P = Path('/mnt/workspace/ling/DRS_latex/figures/results')
OLD = Path('/mnt/workspace/ling_cpfs/DRS_ling/ndrs-bench')
NEW = Path('/mnt/spark/ling/DRS_ling/ndrs-bench')
FULL = Path('/mnt/workspace/ling/DRS_ling/build/ndrs-bench/baselines-three-new-resource-20261105')
BASE = NEW/'baselines-recovery-20261106'
DATASETS = ['CFD','AML','Patents','Wikipedia_Clickstream','XBlock-ETH']
METHODS = ['SNP','WRP','RRP','MILP','DPA','SLP','CGP']
CACHE = {}

def relocated(path):
    return Path(str(path).replace('/mnt/cpfs_A100/ling/DRS_ling/', '/mnt/workspace/ling_cpfs/DRS_ling/'))

def read(path):
    path=relocated(path)
    if path not in CACHE:
        CACHE[path]=json.loads(path.read_text()) if path.exists() else {}
    return CACHE[path]

def csvrows(path):
    return list(csv.DictReader(path.open()))

def peak(record):
    value=record.get('peak_rss_bytes')
    return float(value) if value not in [None,''] and float(value)>0 else None

def emit(path,new):
    if path.exists():
        old=path.read_text()
        if old==new:return
        print('*** Update File: '+str(path))
        for s in list(difflib.unified_diff(old.splitlines(),new.splitlines(),lineterm=''))[2:]:
            print('@@' if s.startswith('@@') else s)
    else:
        print('*** Add File: '+str(path));print('\n'.join('+'+s for s in new.splitlines()))

def collect():
    out=[]
    def add(experiment,setting,method,records,expected,sources):
        values=[peak(r) for r in records if peak(r) is not None]
        assert len(records)==expected,(experiment,setting,method,len(records),expected)
        out.append(dict(experiment=experiment,setting=setting,method=method,expected=expected,
            measured=len(values),missing=expected-len(values),
            mean_peak_rss_mib=statistics.mean(values)/2**20 if len(values)==expected else '',
            available_mean_peak_rss_mib=statistics.mean(values)/2**20 if values else '',
            status='complete' if len(values)==expected else 'missing' if not values else 'partial',
            run_status=records[0].get('status','unknown') if len(records)==1 else 'mixed',
            scope='whole algorithm process, including graph loading; excluding independent validation',
            sources=';'.join(map(str,sources))))
    full=csvrows(P/'fullgraph_merged.csv')
    for r in full:
        if r['method'] in METHODS:
            add('fullgraph',r['dataset'],r['method'],[r],1,[P/'fullgraph_merged.csv'])
    for r in csvrows(P/'scalability_merged.csv'):
        if r['method'] not in METHODS:continue
        root=relocated(r['source_batch']);key=r['result_key']
        if not key:
            cases=read(root/'manifest.json')['cases']
            matches=[c for c in cases if c['dimension']==r['dimension'] and c['method']==r['method'] and
                     c['graph_key']==r['graph'] and c['threads']==int(r['threads']) and c['repeat']==0]
            assert len(matches)==1,(r,matches)
            key=matches[0]['key']
        file=root/'results'/key/'result.json';record=read(file)
        assert record,(file,'missing result')
        if r['objective']:assert math.isclose(record['recomputed_objective'],float(r['objective']),rel_tol=1e-8)
        add('scale_'+r['dimension'],r['parameter'],r['method'],[record],1,[file])
    return out

def plot():
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch
    rows=csvrows(P/'ram_summary.csv');out=P/'ram';out.mkdir(exist_ok=True)
    styles=[('white','/'),('#b59bc2','\\'),('#82b8bd','+'),('black',''),('#798dc2','-'),('#808080',''),('#b5c9bb','xx')]
    label=lambda m:'CGP$^{-}$' if m=='SNP' else 'FlowScope' if m=='FL' else m
    plt.rcParams.update({'font.family':'DejaVu Sans','pdf.fonttype':42,'savefig.dpi':220})
    for exp in ['fullgraph']:
        rr=[r for r in rows if r['experiment']==exp];methods=METHODS;sts=styles
        settings=DATASETS;lookup={(r['setting'],r['method']):r for r in rr}
        vals=[float(r['mean_peak_rss_mib']) for r in rr if r['status']=='complete'];bottom=min(vals)/2;top=max(vals)*30
        fig,ax=plt.subplots(figsize=(8.5,5.7));ax.set_yscale('log');ax.set_ylim(bottom,top)
        for i,s in enumerate(settings):
            for j,(m,(c,h)) in enumerate(zip(methods,sts)):
                r=lookup[s,m];x=i+(j-(len(methods)-1)/2)*.10
                if r['status']=='complete':
                    v=float(r['mean_peak_rss_mib']);ax.bar(x,v-bottom,bottom=bottom,width=.10,color=c,hatch=h,edgecolor='black',linewidth=1.1)
                    if r['run_status']!='finished':ax.plot(x,v,marker='x',color='#a52222',ms=7,mew=2)
                else:ax.text(x,.03,'N/A',rotation=90,ha='center',transform=ax.get_xaxis_transform(),fontsize=12)
        ax.set_xticks(range(len(settings)),['CFD','AML','Patents','Wikipedia','XBlock'])
        ax.set_ylabel('Peak RAM (MiB)',fontsize=21);ax.tick_params(labelsize=17)
        handles=[Patch(facecolor=c,hatch=h,edgecolor='black',label=label(m))for m,(c,h)in zip(methods,sts)]
        order=[0,4,1,5,2,6,3] if len(methods)==7 else [0,4,1,5,2,6,3,7]
        ax.legend(handles=[handles[i]for i in order],ncol=4,loc='upper left',fontsize=13)
        fig.tight_layout()
        for ext in ['png','pdf']:fig.savefig(out/f'{exp}_ram.{ext}',bbox_inches='tight')
        plt.close(fig)
    colors=['#e6a77b','#b59bc2','#82b8bd','black','#798dc2','#808080','#78a58c']
    for dim,xlabel in [('nodes','Number of vertices'),('edges','Number of edges'),('layers','Number of layers'),('threads','Number of threads')]:
        rr=[r for r in rows if r['experiment']=='scale_'+dim];settings=sorted({int(r['setting'])for r in rr});fig,ax=plt.subplots(figsize=(6.2,4.6))
        lookup={(int(r['setting']),r['method']):r for r in rr};handles=[]
        for m,c in zip(METHODS,colors):
            yy=[float(lookup[s,m]['mean_peak_rss_mib']) if lookup[s,m]['status']=='complete' else float('nan')for s in settings]
            h,=ax.plot(range(5),yy,color=c,marker='x' if m=='MILP' else 'o',ls='--' if m in ['MILP','SNP']else '-',label=label(m),lw=2,ms=7);handles.append(h)
        ax.set_yscale('log');lo,hi=ax.get_ylim();ax.set_ylim(lo,hi*8)
        ax.set_xticks(range(5),[f'{s/1e6:g}M'if s>=1e6 else f'{s//1000}K'if s>=1000 else str(s)for s in settings]);ax.tick_params(labelsize=14)
        ax.set_xlabel(xlabel,fontsize=18);ax.set_ylabel('Peak RAM (MiB)',fontsize=18)
        ax.legend(handles=[handles[i]for i in [0,4,1,5,2,6,3]],ncol=4,loc='upper left',fontsize=9,columnspacing=.8,handlelength=1.5)
        fig.tight_layout()
        for ext in ['png','pdf']:fig.savefig(out/f'{dim}_ram.{ext}',bbox_inches='tight')
        plt.close(fig)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--plot',action='store_true');args=parser.parse_args()
    if args.plot:plot()
    else:
        rows=collect();f=io.StringIO();w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
        coverage={e:dict(expected=sum(r['expected']for r in rows if r['experiment']==e),measured=sum(r['measured']for r in rows if r['experiment']==e),missing=sum(r['missing']for r in rows if r['experiment']==e)) for e in dict.fromkeys(r['experiment']for r in rows)}
        print('*** Begin Patch');emit(P/'ram_summary.csv',f.getvalue());emit(P/'ram_coverage.json',json.dumps(dict(date='2026-11-15',unit='MiB = 2^20 bytes',metric='peak resident set size of algorithm process',coverage=coverage,notes=['No allocation sizes substituted for measurements.','Timeout/terminated runs report observed peaks, not successful-solve requirements.','Four user-supplied CGP timings have no matching RAM; scalability RAM uses the preserved original DLC runs.']),indent=2)+'\n');print('*** End Patch')
