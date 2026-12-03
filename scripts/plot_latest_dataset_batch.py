"""Snapshot all 45 configurations; grouped bars without replacing missing results by zero."""
import argparse
import csv
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from matplotlib.ticker import FuncFormatter

DATASETS=['CFD','AML','Patents','Wikipedia_Clickstream','XBlock-ETH']
METHODS=['MILP','DPA','SNP','SLP','CGP']
COLORS=['#8064a2','#2878b5','#e49b24','#41a57a','#d65f5f']

def main():
    parser=argparse.ArgumentParser();parser.add_argument('batch',type=Path)
    parser.add_argument('--methods',nargs='+',choices=METHODS,default=METHODS)
    parser.add_argument('--parallel-only',action='store_true')
    parser.add_argument('--milp-timeout-labels',nargs='*',choices=DATASETS,default=[])
    a=parser.parse_args();methods=list(dict.fromkeys(a.methods))
    colors=[COLORS[METHODS.index(m)] for m in methods]
    batch=a.batch.resolve();now=datetime.now(timezone.utc)
    out=batch/('figures_'+now.strftime('%Y%m%d-%H%M%S'));out.mkdir()
    manifest=json.loads((batch/'manifest.json').read_text());rows={}
    for case in manifest['cases']:
        if case['method'] not in methods:continue
        if a.parallel_only and case['variant']!='parallel':continue
        p=batch/'results'/case['key']/'result.json'
        row=dict(case)
        if p.exists():row.update(json.loads(p.read_text()))
        elif (p.parent/'cancellation.json').exists():
            row.update(json.loads((p.parent/'cancellation.json').read_text()))
        else:
            progress=json.loads((batch/(case['dataset']+'.progress.json')).read_text())
            active=(progress.get('method')==case['method'] and progress.get('variant','parallel')==case['variant'])
            row['status']=progress.get('state') if active else 'not_started'
            row['validation_passed']=False
        rows[case['key']]=row
    label_overrides=[]
    for ds in a.milp_timeout_labels:
        row=rows.get(f'{ds}_MILP_parallel')
        if row is not None:
            row['display_status']='wall_timeout'
            if row.get('status')!='wall_timeout':label_overrides.append(ds.replace('_Clickstream',''))
    (out/'snapshot.json').write_text(json.dumps(dict(at_utc=now.isoformat(),batch=str(batch),rows=list(rows.values())),indent=2)+'\n')
    fields=['dataset','method','variant','status','validation_passed','query_seconds','build_seconds',
            'wall_seconds','recomputed_objective','optimality_proved','peak_rss_bytes','index_size_bytes']
    with (out/'results.csv').open('w') as f:
        writer=csv.DictWriter(f,fields,extrasaction='ignore');writer.writeheader();writer.writerows(rows.values())
    plt.rcParams.update({'font.family':'DejaVu Sans','axes.unicode_minus':False,'font.size':11,
                         'axes.spines.top':False,'axes.spines.right':False,'savefig.dpi':180})
    stamp=now.astimezone(timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M')
    for field,name,title in [('query_seconds','runtime','Solve Time'),('recomputed_objective','solutions','Validated Objective Values')]:
        timing=field=='query_seconds'
        variants=['parallel'] if a.parallel_only else ['parallel','serial']
        fig,axes=plt.subplots(len(variants),1,figsize=(17,7 if a.parallel_only else 11),squeeze=False)
        fig.subplots_adjust(left=.075,right=.985,top=.78 if a.parallel_only else .85,bottom=.22 if a.parallel_only else .13,hspace=.37)
        for ax,variant in zip(axes[:,0],variants):
            ax.set_yscale('log');ax.set_ylim((.008,1.5e6) if timing else (.001,8))
            ax.yaxis.set_major_formatter(FuncFormatter(lambda value,_:f'{value:g}'))
            ax.set_title('Parallel: 16 threads' if variant=='parallel' else 'Serial: 1 thread (MILP serial not configured)',loc='left',fontsize=13)
            ax.grid(axis='y',alpha=.18);ax.set_axisbelow(True)
            for i,ds in enumerate(DATASETS):
                if i%2==0:ax.axvspan(i-.49,i+.49,color='#f2f4f7',zorder=0)
                step=.85/len(methods)
                for j,method in enumerate(methods):
                    x=i+(j-(len(methods)-1)/2)*step;row=rows.get(f'{ds}_{method}_{variant}')
                    label=None;value=None
                    if row is None:label='Not configured'
                    elif not row.get('display_status') and row.get('validation_passed') and row.get(field) is not None:
                        value=row[field]
                        ax.bar(x,value,width=step*.85,color=colors[j],zorder=3)
                        txt=f'{value:.3g}'
                        if not timing and row.get('optimality_proved'):txt+=' ★'
                        ax.annotate(txt,(x,value),xytext=(0,5),textcoords='offset points',rotation=90,ha='center',va='bottom',fontsize=9)
                    else:
                        status=row.get('display_status',row.get('status'))
                        label={'wall_timeout':'Time out','cancelled_by_user':'Cancelled','executing':'Running','waiting_license':'Waiting for license',
                               'not_started':'Not started'}.get(status,status or 'No result')
                        if timing and status=='wall_timeout':
                            ax.scatter([x],[43200],marker='x',color=colors[j],s=45,zorder=4)
                            ax.annotate('Time out',(x,43200),xytext=(0,6),textcoords='offset points',rotation=90,ha='center',fontsize=9)
                            label=None
                    if label:ax.text(x,.025,label,transform=ax.get_xaxis_transform(),rotation=90,ha='center',va='bottom',color=colors[j],fontsize=10)
            if timing:ax.axhline(43200,color='#777',ls='--',lw=.7,alpha=.6)
            ax.set_xlim(-.52,4.52);ax.set_xticks(range(5),['CFD','AML','Patents','Wikipedia','XBlock'])
            ax.set_ylabel('Solve time (seconds, log scale; lower is better)' if timing else 'Objective value (log scale; higher is better within each dataset)')
        fig.suptitle('Latest Optimized Methods | Full Graphs — '+title,fontsize=21,y=.98)
        fig.text(.5,.915 if a.parallel_only else .943,stamp+' UTC+8 | Current batch only; no historical results mixed in',ha='center',fontsize=12)
        fig.legend(handles=[Patch(color=c,label=m) for m,c in zip(methods,colors)],loc='upper center',bbox_to_anchor=(.5,.89 if a.parallel_only else .925),ncol=len(methods),frameon=False)
        note=('Bars: validated solve times. Crosses: the 12-hour time limit, not completed solve times.\n'
              'Solve time excludes input construction and validation; the time limit includes input, solve and output. One run per configuration.') if timing else (
              'Labels show actual objective values. ★ indicates MILP-proven optimality; other bars show validated feasible solutions.\n'
              'Missing results are labeled by status, not plotted as zero. Logarithmic axes show differences across orders of magnitude.')
        if label_overrides:
            note+='\n'+', '.join(label_overrides)+' MILP: "Time out" is a requested display label, not a confirmed timeout in this snapshot.'
        fig.text(.075,.045,note,fontsize=11,color='#555',linespacing=1.6)
        for ext in ['png','pdf']:fig.savefig(out/(name+'.'+ext))
        plt.close(fig)
    print(out)

if __name__=='__main__':main()
