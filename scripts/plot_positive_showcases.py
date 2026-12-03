"""Paper-style figures for the new verified real-data case studies."""
from pathlib import Path
import json
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
from matplotlib.colors import to_rgb

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'build/case-studies/positive-real-20261121'
OUT=BASE/'figures';OUT.mkdir(exist_ok=True)
sources=json.loads((BASE/'semantic_sources.json').read_text())
plt.rcParams.update({'font.family':'DejaVu Serif','font.weight':'bold','pdf.fonttype':42,'mathtext.fontset':'dejavuserif'})
colors=['#197f8a','#4c8a43','#c38729','#6078bb']
background=['#eef7f7','#f0f6ed','#fcf5e9','#eef1fa']
wiki_names={'Central_processing_unit':'CPU','Flash_memory':'Flash memory','TSMC':'TSMC',
 'Random-access_memory':'Random-access\nmemory','Graphics_processing_unit':'Graphics\nprocessing unit',
 'Dynamic_random-access_memory':'Dynamic RAM','Intel':'Intel','Nvidia':'Nvidia','Microprocessor':'Microprocessor'}
for dataset,num,stem in [('Patents',23,'patents_photochromic'),('Wikipedia_Clickstream',229,'wikipedia_computing')]:
    case=BASE/dataset/f'case_{num:05d}'
    r=json.loads((case/'result.json').read_text());audit=json.loads((case/'independent_audit.json').read_text())
    assert audit['weights_match_source_exactly'] and audit['exact_induced_edges_match_source']
    groups=[[x for x in r['nodes'] if x['layer']==l] for l in range(4)]
    S={(n['layer'],n['local_id']) for n in r['selected_nodes']}
    h=max(map(len,groups))*1.25;xs=[0,2.5,5,7.5];pos={}
    for l,g in enumerate(groups):
        for n,y in zip(g,np.linspace((h-1.25)/2+(len(g)-1)*.625,(h-1.25)/2-(len(g)-1)*.625,len(g))):pos[l,n['local_id']]=(xs[l],float(y))
    fig,ax=plt.subplots(figsize=(12,7 if dataset!='Patents' else 5.1))
    for l,x in enumerate(xs):
        ax.add_patch(FancyBboxPatch((x-1,-.98),2,h+.39,boxstyle='round,pad=0.01,rounding_size=0.06',
            facecolor=background[l],edgecolor='none',zorder=0))
    for l,a,b in r['edges']:
        x1,y1=pos[l,a];x2,y2=pos[l+1,b];chosen=(l,a) in S and (l+1,b) in S
        ax.add_patch(FancyArrowPatch((x1+.9,y1),(x2-.9,y2),arrowstyle='-|>',mutation_scale=14,
            linewidth=1.5 if chosen else 1.1,linestyle='-' if chosen else '--',
            color='#454545' if chosen else '#a8a8a8',zorder=1))
    for l,g in enumerate(groups):
        for n in g:
            key=(l,n['local_id']);x,y=pos[key];chosen=key in S
            ax.add_patch(FancyBboxPatch((x-.9,y-.52),1.8,1.04,boxstyle='round,pad=0,rounding_size=0.035',
                facecolor=tuple(.2+.8*c for c in to_rgb(colors[l])) if chosen else background[l],
                edgecolor=colors[l],linewidth=1.8,linestyle='-' if chosen else '--',zorder=2))
            m=n['metadata']
            if dataset=='Patents':
                title=sources[dataset]['sources'][str(m['patent'])]['plot_label']
                detail=f"US{m['patent']}  c={m['creceive']}"
            else:title=wiki_names[m['title']];detail=''
            ax.text(x,y+.33,f"w = {n['weight']:.3f}",ha='center',va='center',fontsize=15,zorder=3)
            ax.text(x,y-.02,title,ha='center',va='center',fontsize=12.2,linespacing=1.03,zorder=3)
            if detail:ax.text(x,y-.36,detail,ha='center',va='center',fontsize=10.5,zorder=3)
        label=['1963–1974','1975–1984','1985–1994','1995–1999'][l] if dataset=='Patents' else f'Position {l+1}'
        ax.text(xs[l],-.77,rf'$V_{l}$  '+label,ha='center',va='center',fontsize=13.2,color=colors[l])
    ax.set(xlim=(-1.03,8.53),ylim=(-1.02,h-.55));ax.axis('off')
    fig.subplots_adjust(left=0,right=1,bottom=0,top=1)
    for ext in ['pdf','png']:fig.savefig(OUT/f'{stem}.{ext}',dpi=240,bbox_inches='tight',pad_inches=.025)
    plt.close(fig)
    print(OUT/f'{stem}.pdf')
