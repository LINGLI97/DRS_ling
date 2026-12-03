"""Static scientific figures, honoring replacement batches and run policy."""
import csv
import json
from collections import Counter
from datetime import datetime, timezone, timedelta
from pathlib import Path
from statistics import fmean
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

B=Path('/mnt/cpfs_A100/ling/DRS_ling/ndrs-bench/scalability-four-legacy-20261015-092200')
METHODS=['MILP','DPA','SNP','SLP','CGP']
COLORS=['#8064a2','#2878b5','#e49b24','#41a57a','#d65f5f']


def main():
    now=datetime.now(timezone.utc)
    out=B/('figures_'+now.strftime('%Y%m%d-%H%M%S'));out.mkdir()
    m=json.loads((B/'manifest.json').read_text())
    results={p.parent.name:json.loads(p.read_text()) for p in (B/'results').glob('*/result.json')}
    batches={d:B for d in ['nodes','edges','layers','threads']}
    replacement=B/'nodes_replacement.json'
    if replacement.exists():
        nb=Path(json.loads(replacement.read_text())['replacement'])
        nm=json.loads((nb/'manifest.json').read_text())
        m['cases']=[c for c in m['cases'] if c['dimension']!='nodes']+nm['cases']
        m['datasets'].update(nm['datasets'])
        results={k:v for k,v in results.items() if not k.startswith('nodes_')}
        results.update({p.parent.name:json.loads(p.read_text()) for p in (nb/'results').glob('*/result.json')})
        batches['nodes']=nb
    single_dims=set()
    for d,b in batches.items():
        policy=b/'single_run_policy.json'
        if policy.exists() and d in json.loads(policy.read_text())['dimensions']:
            single_dims.add(d)
    m['cases']=[c for c in m['cases'] if c['dimension'] not in single_dims or c['repeat']==0]
    report_keys={c['key'] for c in m['cases']}
    results={k:v for k,v in results.items() if k in report_keys}
    single=len(single_dims)==4
    panels=[('nodes',None,'Node count','Nodes (millions)'),('edges',None,'Edge count','Edges (millions)'),
            ('layers',None,'Layer count','Layers')]+[('threads',n,f'Threads | {n//1000000}M nodes, {6*n//1000000}M edges','Threads') for n in [1000000,5000000,10000000]]
    rows=[]
    for dim,size,title,xlabel in panels:
        cases=[c for c in m['cases'] if c['dimension']==dim and (size is None or m['datasets'][c['dataset']]['nodes']==size)]
        for value in sorted({c['parameter_value'] for c in cases}):
            for method in METHODS:
                cc=[c for c in cases if c['parameter_value']==value and c['method']==method]
                rr=[results[c['key']] for c in cc if c['key'] in results]
                valid=[r for r in rr if r.get('validation_passed') and r.get('status')=='finished' and r.get('query_seconds') is not None]
                rows.append(dict(panel=title,dimension=dim,nodes=size,parameter=value,method=method,
                    expected=len(cc),ended=len(rr),valid=len(valid),
                    mean_solve_seconds=fmean(r['query_seconds'] for r in valid) if valid else None,
                    mean_objective=fmean(r['recomputed_objective'] for r in valid) if valid else None,
                    statuses=json.dumps(dict(Counter(r['status'] for r in rr)))))
    with (out/'means.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    progress={}
    for d in ['nodes','edges','layers','threads']:
        p=batches[d]/(d+'.progress.json');progress[d]=json.loads(p.read_text()) if p.exists() else {}
    (out/'snapshot.json').write_text(json.dumps(dict(time=now.isoformat(),results=len(results),
        valid=sum(bool(r.get('validation_passed')) for r in results.values()),progress=progress,rows=rows),indent=2))
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False,'savefig.dpi':180})
    for field,name,heading,ylabel in [('mean_solve_seconds','mean_solve_time','Mean Solve Time','Mean solve time (seconds; log scale)'),
                                     ('mean_objective','mean_objective','Mean Objective','Mean objective')]:
        if single:
            heading=heading.replace('Mean ','')
            ylabel=ylabel.replace('Mean solve','Solve').replace('Mean objective','Objective')
        fig,axes=plt.subplots(2,3,figsize=(17,10));fig.subplots_adjust(top=.83,bottom=.19,hspace=.4,wspace=.27)
        for ax,(dim,size,title,xlabel) in zip(axes.flat,panels):
            subset=[r for r in rows if r['panel']==title];values=sorted({r['parameter'] for r in subset})
            scale=1e6 if dim in ['nodes','edges'] else 1
            ax.set_xticks(range(len(values)),[f'{v/scale:g}' for v in values]);ax.set_xlim(-.3,len(values)-.7)
            ax.set_title(title);ax.set_xlabel(xlabel);ax.set_ylabel(ylabel);ax.grid(axis='y',alpha=.2)
            present=[r[field] for r in subset if r[field] is not None]
            if field=='mean_solve_seconds':
                ax.set_yscale('log');ax.set_ylim((min(present)*.5,max(present)*3) if present else (.1,10000))
            elif present:ax.set_ylim(0,max(present)*1.2)
            else:ax.set_ylim(0,1)
            for method,color in zip(METHODS,COLORS):
                rr=[next(r for r in subset if r['method']==method and r['parameter']==v) for v in values]
                yy=[r[field] if r[field] is not None else float('nan') for r in rr]
                ax.plot(range(len(values)),yy,color=color,lw=1.5,alpha=.8)
                for x,r in enumerate(rr):
                    if r[field] is None:continue
                    full=r['valid']==r['expected']
                    ax.plot(x,r[field],marker='o',ms=6,mec=color,mfc=color if full else 'white',mew=1.4)
                    if not full:ax.annotate(f"{r['valid']}/{r['expected']}",(x,r[field]),xytext=(6,5),textcoords='offset points',fontsize=8,color=color)
            done=sum(r['ended'] for r in subset);total=sum(r['expected'] for r in subset)
            ax.text(.98,.97,f'{done}/{total} runs ended',transform=ax.transAxes,ha='right',va='top',fontsize=9,color='#555')
            if not present:ax.text(.5,.5,'Pending',transform=ax.transAxes,ha='center',va='center',fontsize=19,color='#888')
        stamp=now.astimezone(timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M UTC+8')
        fig.suptitle('Scalability Progress | '+heading,fontsize=21,y=.98)
        run_note='one run per method/configuration' if single else 'repeated runs per recorded policy'
        fig.text(.5,.936,stamp+' | One graph per configuration, '+run_note+' | Same node within each experiment',ha='center')
        handles=[Line2D([0],[0],color=c,marker='o',label=k) for k,c in zip(METHODS,COLORS)]
        fig.legend(handles=handles,loc='upper center',bbox_to_anchor=(.5,.914),ncol=5,frameon=False)
        point_note='Points: first run only; archived repeats excluded.' if single else 'Filled points: all planned runs valid. Hollow points: partial valid runs.'
        fig.text(.075,.06,point_note+'\nMissing points: no valid completed results yet; no zero substitution. MILP runs after all heuristics in each job.\nSolve time excludes input construction and independent validation; line segments do not imply unmeasured results.',fontsize=10,color='#555',linespacing=1.6)
        for ext in ['png','pdf']:fig.savefig(out/(name+'.'+ext))
        plt.close(fig)
    print(out)
    print('ended',len(results),'valid',sum(bool(r.get('validation_passed')) for r in results.values()))


if __name__=='__main__':main()
