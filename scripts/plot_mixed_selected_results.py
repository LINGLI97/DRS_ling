"""Old random CFD/AML/XBlock and new outcome-conditioned Patents/Wikipedia."""
import csv
import argparse
import json
from pathlib import Path
from datetime import datetime,timezone,timedelta
from statistics import fmean
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

ROOT=Path('/mnt/cpfs_A100/ling/DRS_ling/ndrs-bench')
OLD=ROOT/'subgraphs-all-20261013-134156'
NEW=ROOT/'milp-dpa-selected500-20261014-091000'
SELECTED=ROOT/'dpa-conditioned-new-20261014-004500'
LATEST_THREE=ROOT/'conditioned-three-all-20261014-155900'
DATASETS=['CFD','AML','Patents','Wikipedia_Clickstream','XBlock-ETH']
METHODS=['MILP','DPA','SNP','SLP','CGP']
COLORS=['#8064a2','#2878b5','#e49b24','#41a57a','#d65f5f']


def number(s):return float(s) if s not in [None,'','None'] else None
def mean(values):
    values=[v for v in values if v is not None]
    return fmean(values) if values else None


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--latest-five',action='store_true')
    args=parser.parse_args()
    now=datetime.now(timezone.utc);out=ROOT/('mixed-selected-figures-'+now.strftime('%Y%m%d-%H%M%S'));out.mkdir()
    stats=[];cases=[];progress={}
    for d in DATASETS:
        refreshed=args.latest_five and d in ['CFD','AML','XBlock-ETH']
        conditioned=refreshed or d in ['Patents','Wikipedia_Clickstream'];expected=500 if conditioned else 1000
        milp_batch=LATEST_THREE/(d+'_milp') if refreshed else NEW
        selection_batch=LATEST_THREE if refreshed else SELECTED
        group=[]
        if not conditioned:
            for r in csv.DictReader((OLD/'summaries'/(d+'.csv')).open()):
                group.append(dict(dataset=d,method=r['method'],sample_id=int(r['sample_id']),valid=r['validated']=='True',
                                  status=r['status'],objective=number(r['objective']),query_seconds=number(r['query_seconds']),
                                  optimum=number(r['milp_optimum']),quality=number(r['solution_quality']),source=str(OLD)))
            progress[d]=json.loads((OLD/(d+'.progress.json')).read_text())
        else:
            refs={}
            for p in (milp_batch/'results').glob(d+'_sample_*_MILP_parallel/result.json'):
                r=json.loads(p.read_text());refs[r['sample_id']]=r
            result_path=selection_batch/'selected'/d/'results.csv'
            finalized=(selection_batch/'selected'/d/'manifest.json').exists()
            heuristic_rows=list(csv.DictReader(result_path.open())) if finalized else []
            for r in heuristic_rows:
                sid=int(r['selected_id']);ref=refs.get(sid,{})
                opt=ref.get('recomputed_objective') if ref.get('validation_passed') and ref.get('optimality_proved') else None
                value=float(r['objective'])
                group.append(dict(dataset=d,method=r['method'],sample_id=sid,valid=True,status='finished',objective=value,
                                  query_seconds=float(r['query_seconds']),optimum=opt,quality=value/opt if opt and opt>0 else None,source=str(selection_batch)))
            for sid,r in refs.items():
                opt=r.get('recomputed_objective') if r.get('validation_passed') and r.get('optimality_proved') else None
                group.append(dict(dataset=d,method='MILP',sample_id=sid,valid=bool(r.get('validation_passed')),status=r['status'],
                                  objective=r.get('recomputed_objective'),query_seconds=r.get('query_seconds'),optimum=opt,
                                  quality=1.0 if opt and opt>0 else None,source=str(milp_batch)))
            progress[d]={}
            for label,p in [('milp',milp_batch/(d+'.progress.json')),('screening',selection_batch/(d+'.progress.json'))]:
                progress[d][label]=json.loads(p.read_text()) if p.exists() else {'state':'not_started'}
        cases.extend(group)
        refs=[r for r in group if r['method']=='MILP']
        reference_complete=len(refs)==expected and all(r['optimum'] is not None for r in refs)
        for m in METHODS:
            rr=[r for r in group if r['method']==m];valid=[r for r in rr if r['valid']]
            qualities=[r['quality'] for r in valid if r['quality'] is not None]
            stats.append(dict(dataset=d,method=m,cohort='DPA-selected' if conditioned else 'Original random',expected=expected,
                              ended=len(rr),valid=len(valid),failed=len(rr)-len(valid),milp_ended=len(refs),
                              mean_query_seconds=mean([r['query_seconds'] for r in valid]),mean_objective=mean([r['objective'] for r in valid]),
                              quality_n=len(qualities),mean_quality=mean(qualities),reference_complete=reference_complete,
                              time_display='Running' if len(rr)<expected else 'Finished',
                              quality_display='Finished' if reference_complete else 'Running (MILP)'))
    for name,rows in [('means.csv',stats),('cases.csv',cases)]:
        with (out/name).open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    (out/'snapshot.json').write_text(json.dumps(dict(at_utc=now.isoformat(),progress=progress,summary=stats,
        note='New Patents/Wikipedia were selected on DPA outcomes. Their heuristic and MILP timings come from separate nodes. Quality is the mean of per-graph ratios, not a ratio of means. Incomplete MILP references are not plotted as final quality.'),indent=2))
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,'axes.spines.top':False,'axes.spines.right':False,'savefig.dpi':170})
    for field,name,title,ylabel in [('mean_query_seconds','mean_time','Mean Solve Time','Mean solve time (seconds, log scale; lower is better)'),
                                   ('mean_objective','solution_quality','Mean Objective','Mean objective (raw solution value; higher is better)')]:
        timing=field=='mean_query_seconds';fig,ax=plt.subplots(figsize=(17,7.5));fig.subplots_adjust(left=.075,right=.99,top=.77,bottom=.14 if args.latest_five else .27)
        if timing:
            ax.set_yscale('log');values=[r[field] for r in stats if r[field] is not None and r['time_display']=='Finished']
            ax.set_ylim(min(values)*.5,max(values)*5)
        else:
            values=[r[field] for r in stats if r[field] is not None and r['time_display']=='Finished']
            if args.latest_five:
                assert all(v>0 for v in values),'Log objective axis requires positive values'
                ax.set_yscale('log');ax.set_ylim(min(values)*.6,max(values)*1.6)
                ylabel='Mean objective (log scale; higher is better)'
            else:ax.set_ylim(0,max(values)*1.15)
        ax.grid(axis='y',alpha=.2);ax.set_axisbelow(True)
        for di,d in enumerate(DATASETS):
            conditioned=args.latest_five or d in ['Patents','Wikipedia_Clickstream']
            ax.axvspan(di-.48,di+.48,color='#fff1dc' if conditioned else '#f4f6f8',zorder=0)
            for mi,m in enumerate(METHODS):
                r=next(r for r in stats if r['dataset']==d and r['method']==m);x=di+(mi-2)*.165
                pending=r['time_display']!='Finished'
                if pending:
                    label='Running'
                    ax.text(x,.03,label,transform=ax.get_xaxis_transform(),rotation=90,ha='center',va='bottom',fontsize=9,color=COLORS[mi]);continue
                n=r['valid'];v=r[field]
                if v is None:continue
                ax.bar(x,v,width=.14,color=COLORS[mi],hatch='///' if n<r['expected'] else None,edgecolor='white',linewidth=.5)
        labels=[d+'\nSelected n=500' for d in ['CFD','AML','Patents','Wikipedia','XBlock']] if args.latest_five else ['CFD\nRandom n=1,000','AML\nRandom n=1,000','Patents\nDPA-selected n=500','Wikipedia\nDPA-selected n=500','XBlock\nRandom n=1,000']
        ax.set_xticks(range(5),labels)
        ax.set_xlim(-.5,4.5);ax.set_ylabel(ylabel)
        fig.suptitle(('Subgraph Results | ' if args.latest_five else 'Old Random + New DPA-selected Subgraphs | ')+title,fontsize=20,y=.98)
        stamp=now.astimezone(timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M')
        fig.text(.5,.92,'Target ~500 nodes | Parallel: 16 configured threads | '+stamp+' UTC+8',ha='center')
        fig.legend(handles=[Patch(facecolor=c,label=m) for c,m in zip(COLORS,METHODS)],loc='upper center',bbox_to_anchor=(.5,.89),ncol=5,frameon=False)
        note='Orange groups: outcome-conditioned selection favors DPA; NOT an unbiased random benchmark.\n'
        note+='Means use valid results only. Hatched bars exclude failed cases (SLP: AML 936/1,000; XBlock 883/1,000).\n'
        note+=('New selected datasets: MILP and heuristics ran on different nodes; no strict same-node speed comparison.\nSolve time excludes graph construction and validation; Running includes pending/license-cooldown tasks.' if timing else
               'Raw objectives are shown for all datasets, without MILP normalization; compare methods within each dataset.\nFinished heuristic results are shown immediately. Incomplete MILP runs are marked Running.')
        if args.latest_five:
            note='Outcome-conditioned selection favors DPA (ties allowed for CFD); NOT an unbiased random benchmark.\n'
            note+='Only completed 500-graph method groups are plotted. Running includes screening, queued and license-waiting tasks.\n'
            note+=('CFD/AML/XBlock: all methods on the same node per dataset. Patents/Wikipedia: MILP on separate nodes.\nSolve time excludes graph construction, validation and discarded-candidate screening costs.' if timing else
                   'Raw objectives, without MILP normalization; compare methods within each dataset.\nCFD/AML/XBlock use the new batch only; no earlier 1,000-graph results are substituted.')
        if not args.latest_five:fig.text(.075,.045,note,fontsize=10,color='#555',linespacing=1.6)
        for ext in ['png','pdf']:fig.savefig(out/(name+'.'+ext))
        plt.close(fig)
    print(out)
    print(json.dumps(stats,indent=2))


if __name__=='__main__':main()
