"""Draw the real sampled input and the unchanged solver output separately."""
import argparse
import json
import textwrap
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

p=argparse.ArgumentParser()
p.add_argument('case',type=Path)
p.add_argument('--labels',type=Path)
a=p.parse_args()
r=json.loads((a.case/'result.json').read_text())
audit=json.loads((a.case/'independent_audit.json').read_text())
assert audit['weights_match_source_exactly'] and audit['exact_induced_edges_match_source']
labels=json.loads(a.labels.read_text()) if a.labels else {}
out=a.case/'figures';out.mkdir(exist_ok=True)
colors=['#197f8a','#4c8a43','#c38729','#6078bb']
background=['#eef7f7','#f0f6ed','#fcf5e9','#eef1fa']
plt.rcParams.update({'font.family':'DejaVu Serif','font.weight':'bold','pdf.fonttype':42,'mathtext.fontset':'dejavuserif'})
S={(n['layer'],n['local_id']) for n in r['selected_nodes']}
for mode in ['input','solution']:
    nodes=r['nodes'] if mode=='input' else r['selected_nodes']
    groups=[[n for n in nodes if n['layer']==l] for l in range(r['k'])]
    max_rows=max(map(len,groups));half=min(.095,.28/max(1,max_rows-1)) if mode=='solution' else .095
    scale=half/.095
    pos={}
    for l,g in enumerate(groups):
        for n,y in zip(g,np.linspace(.85,.15,len(g)) if len(g)>1 else [.5]):pos[l,n['local_id']]=(l*3,float(y))
    fig,ax=plt.subplots(figsize=(12,max(5,max_rows*1.2) if mode=='solution' else 6))
    for l in range(r['k']):
        ax.add_patch(FancyBboxPatch((l*3-1.15,.04),2.3,.92,boxstyle='round,pad=0.01,rounding_size=0.015',facecolor=background[l],edgecolor='none',zorder=0))
        ax.text(l*3,.01,rf'$V_{l}$',ha='center',va='center',fontsize=16)
    for l,u,v in r['edges']:
        x=(l,u);y=(l+1,v)
        if x not in pos or y not in pos:continue
        chosen=x in S and y in S
        x1,y1=pos[x];x2,y2=pos[y]
        offset=1.03 if mode=='solution' else .03
        ax.add_patch(FancyArrowPatch((x1+offset,y1),(x2-offset,y2),arrowstyle='-|>' if mode=='solution' else '-',mutation_scale=13,
            color='#454545' if chosen else '#bac2c9',linewidth=1.5 if chosen else .5,alpha=1 if chosen else .45,zorder=1))
    for n in nodes:
        key=(n['layer'],n['local_id']);x,y=pos[key];l=n['layer'];m=n['metadata']
        if mode=='input':
            ax.scatter([x],[y],s=32 if key in S else 13,c=[colors[l] if key in S else '#d1d8dc'],edgecolors=colors[l] if key in S else '#acb7bd',linewidths=.6,zorder=2)
            continue
        ax.add_patch(FancyBboxPatch((x-1.03,y-half),2.06,2*half,boxstyle='round,pad=0,rounding_size=0.005',facecolor=colors[l],edgecolor=colors[l],linewidth=1.5,zorder=2))
        if 'patent' in m:
            title=labels.get(str(m['patent']),{}).get('label',f"US{m['patent']}")
            top=f"c = {m['creceive']}"
            bottom=f"US{m['patent']}"
        elif 'title' in m:
            title=m['title'].replace('_',' ')
            top=f"w = {n['weight']:.3f}";bottom=''
        else:
            title=['Incoming transfer','Middle account','Outgoing transfer'][l]
            top=f"w = {n['weight']:.6f}" if n['weight'] else 'w = 0'
            bottom=f"{['I','M','O'][l]}{n['parent_local_id']}"
        title='\n'.join(textwrap.wrap(title,22))
        ax.text(x,y+.064*scale,top,ha='center',va='center',fontsize=14,color='white',zorder=3)
        ax.text(x,y-.005*scale,title,ha='center',va='center',fontsize=11.5,color='white',linespacing=1,zorder=3)
        if bottom:ax.text(x,y-.067*scale,bottom,ha='center',va='center',fontsize=10.5,color='white',zorder=3)
    ax.set(xlim=(-1.22,(r['k']-1)*3+1.22),ylim=(-.025,1));ax.axis('off')
    fig.subplots_adjust(left=0,right=1,bottom=0,top=1)
    for ext in ['pdf','png']:fig.savefig(out/f'{mode}.{ext}',dpi=220,bbox_inches='tight',pad_inches=.025)
    plt.close(fig)
print(out)
