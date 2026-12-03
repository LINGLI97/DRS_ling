"""Match HNSN_latex/graphs/runtimeVSV.pdf and runtimeVSE.pdf line style."""
import argparse
import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

METHODS=['MILP','DPA','SLP','SNP','CGP']
# First four styles follow the reference's black/blue/gray/peach palette.
# A muted green extends it to the fifth algorithm.
STYLES=[('black','--','o'),('#798dc2','-','o'),('#808080','-','^'),
        ('#e6a77b','--','^'),('#78a58c','-','s')]
PANELS=[('nodes','(a) Node count','|V|',[200000,400000,600000,800000,1000000],['200K','400K','600K','800K','1M']),
        ('edges','(b) Edge count','|E|',[1000000,2000000,4000000,6000000,8000000],['1M','2M','4M','6M','8M']),
        ('layers','(c) Layer count','Number of layers',[2,3,4,6,8],['2','3','4','6','8']),
        ('threads','(d) Thread count','Number of threads',[1,2,4,8,16],['1','2','4','8','16'])]


def handles():
    return [Line2D([0],[0],color=c,ls=ls,marker=mark,lw=2.7,ms=8,label=m)
            for m,(c,ls,mark) in zip(METHODS,STYLES)]


def draw(ax,rows,config,legend=False):
    dim,title,xlabel,values,labels=config
    rr=[r for r in rows if r['dimension']==dim]
    x=np.arange(5)
    for m,(color,ls,marker) in zip(METHODS,STYLES):
        data=[next(r for r in rr if r['method']==m and r['parameter']==v) for v in values]
        y=[r['solve_seconds'] if r['solve_seconds'] is not None else np.nan for r in data]
        ax.plot(x,y,color=color,ls=ls,marker=marker,lw=2.7,ms=8)
        for i,r in enumerate(data):
            if r.get('time_limit_reached') and not r['validated']:
                cap=r.get('wall_budget_seconds') or 43200
                ax.plot(i,cap,marker='x',color=color,ms=9,mew=2)
                ax.annotate('Time out',(i,cap),xytext=(9,5),textcoords='offset points',fontsize=11)
    ax.set_yscale('log');ax.set_ylim(.5,1e7 if legend else 200000)
    ax.set_xlim(-.2,4.2);ax.set_xticks(x,labels)
    ax.set_xlabel(xlabel,fontsize=22);ax.set_ylabel('Solve time (s) (logscale)',fontsize=19)
    ax.tick_params(axis='both',labelsize=18,width=1,length=4)
    ax.grid(False)
    for s in ax.spines.values():s.set_visible(True);s.set_linewidth(1)
    if legend:
        ax.legend(handles=handles(),loc='upper left',ncol=3,fontsize=13,
                  frameon=True,fancybox=True,framealpha=1,edgecolor='#d0d0d0',
                  columnspacing=.9,handlelength=1.8)
    else:ax.set_title(title,fontsize=18,pad=10)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--snapshot',type=Path,required=True)
    a=p.parse_args();data=json.loads(a.snapshot.read_text());rows=data['rows']
    out=a.snapshot.parent/'hnsn_style_legend_2x3';out.mkdir(exist_ok=False)
    plt.rcParams.update({'font.family':'DejaVu Sans','font.weight':'normal','axes.labelweight':'normal',
        'axes.titleweight':'normal','pdf.fonttype':42,'ps.fonttype':42,'savefig.dpi':220})
    fig,axs=plt.subplots(2,2,figsize=(13,9))
    fig.subplots_adjust(left=.105,right=.98,bottom=.1,top=.86,wspace=.29,hspace=.43)
    for ax,cfg in zip(axs.flat,PANELS):draw(ax,rows,cfg)
    fig.legend(handles=handles(),ncol=3,loc='upper center',bbox_to_anchor=(.54,.985),
               frameon=True,fancybox=True,edgecolor='#d0d0d0',fontsize=18,
               columnspacing=1.4,handlelength=2.2)
    for ext in ['png','pdf']:fig.savefig(out/f'scalability_time.{ext}',bbox_inches='tight',pad_inches=.08)
    plt.close(fig)
    for cfg in PANELS:
        fig,ax=plt.subplots(figsize=(6.2,4.6));draw(ax,rows,cfg,legend=True)
        fig.tight_layout(pad=.5)
        for ext in ['png','pdf']:fig.savefig(out/f'time_{cfg[0]}.{ext}',bbox_inches='tight',pad_inches=.06)
        plt.close(fig)
    (out/'snapshot.json').write_text(json.dumps(data,indent=2))
    (out/'figure_notes.json').write_text(json.dumps(dict(
        references=['/mnt/workspace/ling/HNSN_latex/graphs/runtimeVSV.pdf',
                    '/mnt/workspace/ling/HNSN_latex/graphs/runtimeVSE.pdf'],
        source_snapshot=str(a.snapshot),data_changed=False,
        x_axis='Equally spaced categorical parameter settings, as in the reference PDFs',
        timeout='Cross marks 12-hour cap; not a completed solve time',
        missing='Missing MILP points are unfinished or invalid, not zero',
        provenance='Four CGP timings are user-reported on another machine; thread heuristics reused. Disclose in manuscript text/caption.',
        fixed_parameters=dict(nodes=dict(m=6000000,L=4,p=16),edges=dict(n=1000000,L=4,p=16),
                              layers=dict(n=1000000,m=6000000,p=16),threads=dict(n=1000000,m=6000000,L=4))),indent=2))
    print(out)


if __name__=='__main__':main()
