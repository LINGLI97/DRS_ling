"""Paper-style plots matching DRS_latex/exp_plot/whole PDFs.

Input is an existing plot snapshot; all timing provenance is retained.
"""
import argparse
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
import numpy as np

METHODS=['MILP','DPA','SNP','SLP','CGP']
STYLES=[('black',''),('#7b8fbb','-'),('#808080',''),('white','/'),('white','xx')]
PANELS=[('nodes','(a) Node count',r'$n$ (millions)',1e6),
        ('edges','(b) Edge count',r'$m$ (millions)',1e6),
        ('layers','(c) Layer count',r'$L$',1),
        ('threads','(d) Thread count',r'$p$',1)]


def panel(ax,rows,dim,label,xlabel,scale):
    rr=[r for r in rows if r['dimension']==dim]
    values=sorted({r['parameter'] for r in rr})
    x=np.arange(len(values));width=.15
    ax.set_yscale('log')
    # Fixed common scale makes comparisons across the four panels meaningful.
    ax.set_ylim(.5,150000)
    ax.set_axisbelow(True)
    ax.grid(axis='y',which='major',linestyle=':',color='#c4c4c4',linewidth=.8)
    for j,(method,(color,hatch)) in enumerate(zip(METHODS,STYLES)):
        for i,v in enumerate(values):
            r=next(r for r in rr if r['parameter']==v and r['method']==method)
            pos=x[i]+(j-2)*width
            if r['solve_seconds'] is not None:
                ax.bar(pos,r['solve_seconds'],width=width*.94,color=color,hatch=hatch,
                       edgecolor='black',linewidth=1,zorder=3)
            elif r.get('time_limit_reached'):
                # A cross at the cap is censoring, never a successful-runtime bar.
                ax.plot(pos,r.get('wall_budget_seconds') or 43200,marker='x',color='black',ms=7,mew=1.6)
                ax.annotate('TO',(pos,43200),xytext=(0,7),textcoords='offset points',
                            ha='center',fontsize=10,fontweight='bold')
    ax.set_xlim(-.5,len(values)-.5)
    ax.set_xticks(x,[f'{v/scale:g}' for v in values])
    ax.set_xlabel(xlabel,fontsize=22,fontweight='bold',labelpad=3)
    ax.set_ylabel('Solve Time (s)',fontsize=21,fontweight='bold',labelpad=2)
    ax.set_title(label,fontsize=18,fontweight='bold',pad=9)
    ax.tick_params(axis='both',which='major',labelsize=17,width=1.1,length=4)
    for tick in ax.get_xticklabels()+ax.get_yticklabels():tick.set_fontweight('bold')
    for spine in ax.spines.values():spine.set_visible(True);spine.set_linewidth(1.1)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--snapshot',type=Path,required=True)
    a=p.parse_args();data=json.loads(a.snapshot.read_text());rows=data['rows']
    out=a.snapshot.parent/'latex_style';out.mkdir(exist_ok=False)
    plt.rcParams.update({'font.family':'DejaVu Sans','font.weight':'bold','axes.labelweight':'bold',
        'axes.titleweight':'bold','mathtext.default':'regular','mathtext.fontset':'dejavusans',
        'pdf.fonttype':42,'ps.fonttype':42,'hatch.linewidth':1.1,'savefig.dpi':220})
    handles=[Patch(facecolor=c,edgecolor='black',hatch=h,label=m) for m,(c,h) in zip(METHODS,STYLES)]
    fig,axs=plt.subplots(2,2,figsize=(13,9))
    fig.subplots_adjust(left=.09,right=.985,bottom=.09,top=.875,wspace=.25,hspace=.39)
    for ax,(d,label,xlabel,scale) in zip(axs.flat,PANELS):panel(ax,rows,d,label,xlabel,scale)
    fig.legend(handles=handles,ncol=5,loc='upper center',bbox_to_anchor=(.53,.99),
               frameon=False,fontsize=18,handlelength=1.8,columnspacing=1.3)
    for ext in ['png','pdf']:fig.savefig(out/f'scalability_time.{ext}',bbox_inches='tight',pad_inches=.08)
    plt.close(fig)
    for d,label,xlabel,scale in PANELS:
        fig,ax=plt.subplots(figsize=(5.2,4.1));panel(ax,rows,d,label,xlabel,scale)
        ax.set_title('')
        fig.tight_layout(pad=.4)
        for ext in ['png','pdf']:fig.savefig(out/f'time_{d}.{ext}',bbox_inches='tight',pad_inches=.05)
        plt.close(fig)
    fig=plt.figure(figsize=(10,.65))
    fig.legend(handles=handles,ncol=5,loc='center',frameon=False,fontsize=20)
    fig.savefig(out/'legend.pdf',bbox_inches='tight',pad_inches=.04);plt.close(fig)
    # Keep the complete snapshot: alternate-machine times are never relabeled
    # as the original DLC observations. Disclosure belongs in the paper caption.
    (out/'snapshot.json').write_text(json.dumps(data,indent=2))
    (out/'figure_notes.json').write_text(json.dumps(dict(
        reference_style=['/mnt/workspace/ling/DRS_latex/exp_plot/whole/time_CFD.pdf',
                         '/mnt/workspace/ling/DRS_latex/exp_plot/whole/legend.pdf'],
        input_snapshot=str(a.snapshot),
        timeout='TO: 12-hour limit; cross is not a completed runtime measurement',
        missing='No bar means no valid completed result; never interpreted as zero',
        x_axis='Five categorical parameter settings, equally spaced',
        provenance='Four CGP timings are user-reported from another machine; thread heuristics reuse prior runs. State this in paper text/caption.',
        fixed_parameters=dict(nodes=dict(m=6000000,L=4,p=16),edges=dict(n=1000000,L=4,p=16),
            layers=dict(n=1000000,m=6000000,p=16),threads=dict(n=1000000,m=6000000,L=4))),indent=2))
    print(out)


if __name__=='__main__':main()
