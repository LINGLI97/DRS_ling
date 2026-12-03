"""Compact top-to-bottom layout of an audited CFD solver output."""
import argparse,json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch,FancyArrowPatch
import numpy as np
p=argparse.ArgumentParser();p.add_argument('run',type=Path);a=p.parse_args()
r=json.loads((a.run/'result.json').read_text());audit=json.loads((a.run/'independent_audit.json').read_text())
assert audit['no_postprocessing'] and audit['weights_match_source_exactly']
groups=[[n for n in r['selected_nodes'] if n['layer']==l] for l in range(3)]
colors=['#197f8a','#4c8a43','#c38729'];bg=['#eef7f7','#f0f6ed','#fcf5e9']
plt.rcParams.update({'font.family':'DejaVu Serif','font.weight':'bold','pdf.fonttype':42})
fig,ax=plt.subplots(figsize=(12,4.1));pos={}
for l,g in enumerate(groups):
    y=2.6-l*1.1
    ax.add_patch(FancyBboxPatch((-.6,y-.36),11.2,.72,boxstyle='round,pad=0.01,rounding_size=.04',facecolor=bg[l],edgecolor='none'))
    ax.text(-.42,y,rf'$V_{l}$',fontsize=14,ha='center',va='center')
    xs=np.linspace(.4,10,len(g)) if len(g)>1 else [5.2]
    for n,x in zip(g,xs):pos[l,n['local_id']]=(x,y)
for l,u,v in r['selected_edges']:
    x1,y1=pos[l,u];x2,y2=pos[l+1,v]
    ax.add_patch(FancyArrowPatch((x1,y1-.25),(x2,y2+.25),arrowstyle='-|>',mutation_scale=13,color='#454545',linewidth=1.3,zorder=1))
for l,g in enumerate(groups):
    for n in g:
        x,y=pos[l,n['local_id']];width=2.2 if len(g)==1 else 1.02
        ax.add_patch(FancyBboxPatch((x-width/2,y-.25),width,.5,boxstyle='round,pad=0,rounding_size=.025',facecolor=colors[l],edgecolor=colors[l],zorder=2))
        label=f"{['I','M','O'][l]}{n['parent_local_id']}"
        weight=f"w={n['weight']:.6f}" if n['weight'] else 'w=0'
        ax.text(x,y+.105,weight,ha='center',va='center',fontsize=12,color='white',zorder=3)
        ax.text(x,y-.11,label,ha='center',va='center',fontsize=12,color='white',zorder=3)
ax.set(xlim=(-.65,10.65),ylim=(-.03,3));ax.axis('off');fig.subplots_adjust(left=0,right=1,bottom=0,top=1)
for ext in ['pdf','png']:fig.savefig(a.run/'figures'/f'solution_compact.{ext}',dpi=240,bbox_inches='tight',pad_inches=.025)
plt.close(fig)
