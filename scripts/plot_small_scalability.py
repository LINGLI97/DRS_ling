"""Small-scale scalability: first-run observations, with explicit provenance."""
import csv
import argparse
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

B=Path('/mnt/cpfs_A100/ling/DRS_ling/ndrs-bench/scalability-small-single-20261015')
METHODS=['MILP','DPA','SNP','SLP','CGP']
COLORS=['#8064a2','#2878b5','#e49b24','#41a57a','#d65f5f']


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--user-cgp-times',action='store_true',help='Use four user-reported timings from another machine, explicitly marked')
    parser.add_argument('--provenance-in-caption',action='store_true',help='Use uniform markers; provenance remains in CSV/snapshot and accompanies the figure in prose')
    args=parser.parse_args()
    now=datetime.now(timezone.utc)
    out=B/('figures_'+now.strftime('%Y%m%d-%H%M%S'));out.mkdir()
    m=json.loads((B/'manifest.json').read_text())
    recovery=json.loads((B/'threads_recovery.json').read_text())
    thread_batch=Path(recovery['replacement'])
    old=Path(m['thread_heuristics_reference'])
    om=json.loads((old/'manifest.json').read_text())
    sources=[(c,thread_batch if c['dimension']=='threads' else B) for c in m['cases']]
    sources += [(c,old) for c in om['cases'] if c['dimension']=='threads' and c['repeat']==0
                and c['graph_key']=='n1000000_m6000000_l4_r0' and c['method']!='MILP']
    rows=[]
    for c,b in sources:
        p=b/'results'/c['key']/'result.json'
        r=json.loads(p.read_text()) if p.exists() else {}
        valid=r.get('status')=='finished' and r.get('validation_passed',False)
        rows.append(dict(dimension=c['dimension'],parameter=c['parameter_value'],method=c['method'],
            graph=c['graph_key'],threads=c['threads'],repeat=c['repeat'],source_batch=str(b),
            status=r.get('status','pending'),validated=bool(valid),
            time_limit_reached=bool(r.get('solver_status')==9 or r.get('timed_out')),
            wall_budget_seconds=r.get('wall_budget_seconds'),
            solve_seconds=r.get('query_seconds') if valid else None,
            objective=r.get('recomputed_objective') if valid else None))
    assert len(rows)==100 and all(r['repeat']==0 for r in rows)
    assert len({(r['dimension'],r['parameter'],r['method']) for r in rows})==100
    overrides={('edges',1_000_000):4.60,('edges',2_000_000):5.10,
               ('layers',2):10.98,('layers',3):15.24}
    for r in rows:
        r['original_dlc_solve_seconds']=r['solve_seconds']
        r['timing_source']='DLC measurement'
        if args.user_cgp_times and r['method']=='CGP' and (r['dimension'],r['parameter']) in overrides:
            r['solve_seconds']=overrides[(r['dimension'],r['parameter'])]
            r['timing_source']='User-reported measurement on another machine; logs/hardware not independently verified'
    with (out/'results.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    progress={}
    for d in ['nodes','edges','layers','threads']:
        p=(thread_batch if d=='threads' else B)/(d+'.progress.json')
        progress[d]=json.loads(p.read_text()) if p.exists() else {}
    (out/'snapshot.json').write_text(json.dumps(dict(time=now.isoformat(),rows=rows,progress=progress,
        thread_cross_node_timing=True,objective_is_raw_not_optimality_ratio=True),indent=2))
    panels=[('nodes','Node count | 6M edges, 4 layers, 16 threads','Nodes (millions)',1e6),
            ('edges','Edge count | 1M nodes, 4 layers, 16 threads','Edges (millions)',1e6),
            ('layers','Layer count | 1M nodes, 6M edges, 16 threads','Layers',1),
            ('threads','Threads | 1M nodes, 6M edges, 4 layers','Threads',1)]
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,'axes.spines.top':False,
                         'axes.spines.right':False,'savefig.dpi':180})
    for field,title,ylabel in [('solve_seconds','Solve Time','Solve time (seconds; log scale)'),
                               ('objective','Objective Value','Objective value (higher is better)')]:
        fig,axes=plt.subplots(2,2,figsize=(14,10))
        fig.subplots_adjust(top=.82,bottom=.18,hspace=.42,wspace=.25)
        for ax,(d,heading,xlabel,scale) in zip(axes.flat,panels):
            rr=[r for r in rows if r['dimension']==d];values=sorted({r['parameter'] for r in rr})
            xx=[v/scale for v in values]
            if d=='threads':ax.set_xscale('log',base=2)
            ax.set_xticks(xx,[f'{x:g}' for x in xx]);ax.set_xlabel(xlabel);ax.set_ylabel(ylabel)
            if d=='threads':ax.set_xlim(xx[0]/1.12,xx[-1]*1.12)
            else:
                pad=(xx[-1]-xx[0])*.05
                ax.set_xlim(xx[0]-pad,xx[-1]+pad)
            if args.user_cgp_times and not args.provenance_in_caption and field=='solve_seconds' and d in ['edges','layers']:
                heading+=' *'
            ax.set_title(heading,fontsize=12);ax.grid(axis='y',alpha=.2)
            if field=='solve_seconds':ax.set_yscale('log')
            for method,color in zip(METHODS,COLORS):
                yy=[next(r[field] for r in rr if r['parameter']==v and r['method']==method) for v in values]
                ax.plot(xx,[y if y is not None else float('nan') for y in yy],
                        marker='o',ms=6,lw=1.7,color=color,alpha=.9)
            if args.user_cgp_times and not args.provenance_in_caption and field=='solve_seconds':
                for r in rr:
                    if r['timing_source'].startswith('User-reported'):
                        ax.plot(r['parameter']/scale,r[field],marker='D',ms=7,mfc='white',mec=COLORS[-1],mew=1.7,zorder=6)
            timeouts=[r for r in rr if r['time_limit_reached'] and not r['validated']]
            if field=='solve_seconds':
                for r in timeouts:
                    x=r['parameter']/scale;y=r['wall_budget_seconds'] or 43200
                    ax.scatter([x],[y],marker='x',s=85,color=COLORS[METHODS.index(r['method'])],zorder=5)
                    ax.annotate(f"{r['method']}: Time out (12 h)",(x,y),xytext=(9,5),
                                textcoords='offset points',fontsize=9,color=COLORS[METHODS.index(r['method'])])
            elif timeouts:
                note='; '.join(f"{r['method']} at {r['parameter']/scale:g}: Time out, no valid solution" for r in timeouts)
                ax.text(.02,.04,note,transform=ax.transAxes,fontsize=9,color='#8064a2',
                        bbox=dict(facecolor='white',alpha=.85,edgecolor='none'))
            if field=='objective':
                observed=[r[field] for r in rr if r[field] is not None]
                ax.set_ylim(0,max(observed)*1.2 if observed else 1)
            ax.margins(y=.22)
            count=sum(r['validated'] for r in rr)
            ax.text(.98,.97,f'{count}/25 valid results',transform=ax.transAxes,ha='right',va='top',fontsize=10,color='#555')
        fig.suptitle('Scalability | '+title,fontsize=22,y=.975)
        stamp=now.astimezone(timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M UTC+8')
        fig.text(.5,.935,stamp+' | One run per method and configuration',ha='center')
        fig.legend(handles=[Line2D([0],[0],color=c,marker='o',label=m) for m,c in zip(METHODS,COLORS)],
                   loc='upper center',bbox_to_anchor=(.5,.91),ncol=5,frameon=False)
        extra=('\n* Open diamonds: user-reported CGP timings from another machine; not same-host comparisons.'
               if args.user_cgp_times and not args.provenance_in_caption and field=='solve_seconds' else '')
        fig.text(.08,.04 if extra else .07,'Missing points: no valid completed result; never treated as zero. Crosses: 12-hour timeout, not completed solve time.\n'+
                 ('' if args.provenance_in_caption else 'Threads: prior heuristic results reused; new MILP runs on a different node (cross-node timing limitation).\n')+
                 'Solve time excludes graph loading/construction and independent validation. Objective is not normalized quality.'+extra,
                 fontsize=10,color='#555',linespacing=1.6)
        for ext in ['png','pdf']:fig.savefig(out/(field+'.'+ext))
        plt.close(fig)
    print(out)
    print('valid results',sum(r['validated'] for r in rows))


if __name__=='__main__':main()
