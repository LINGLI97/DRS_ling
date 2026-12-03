"""Render the validated CFD extension using the paper's Fig. 2 style."""
from pathlib import Path
import json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
from matplotlib.colors import to_rgb

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'build/case-studies/closed-weight-search-20261120/CFD/component_001038/equal_objective_extension'
data = json.loads((OUT / 'validation.json').read_text())
assert data['validated_on_full_input']
plt.rcParams.update({'font.family':'DejaVu Serif', 'font.weight':'bold',
                     'mathtext.fontset':'dejavuserif', 'pdf.fonttype':42})
fig, ax = plt.subplots(figsize=(9, 6.4))
colors = ['#188997', '#548e45', '#c78a24']
background = ['#eef7f7', '#f0f6ed', '#fcf5e9']
xs = [0, 2.3, 4.6]
positions = {}
groups = [[x for x in data['selected_nodes'] if x['layer']==i] for i in range(3)]
ys = [[2.85,1.65,.45], [1.65], [3.3,2.2,1.1,0]]
for i in range(3):
    ax.add_patch(FancyBboxPatch((xs[i]-.92,-.98),1.84,4.85,
                 boxstyle='round,pad=0.025,rounding_size=0.08',
                 facecolor=background[i],edgecolor='none',zorder=0))
    for node,y in zip(groups[i],ys[i]):
        positions[node['input_global_id']] = (xs[i],y)
for a,b in data['selected_edges']:
    x1,y1=positions[a];x2,y2=positions[b]
    # Clip straight arrows to rectangle sides.
    dx=x2-x1;dy=y2-y1
    t=min(.81/abs(dx),.46/abs(dy) if dy else float('inf'))
    ax.add_patch(FancyArrowPatch((x1+t*dx,y1+t*dy),(x2-t*dx,y2-t*dy),
                 arrowstyle='-|>',mutation_scale=17,linewidth=1.7,color='#454545',zorder=1))
for i,group in enumerate(groups):
    for j,node in enumerate(group):
        x,y=positions[node['input_global_id']]
        fill=tuple(.20+.80*c for c in to_rgb(colors[i]))
        ax.add_patch(FancyBboxPatch((x-.81,y-.46),1.62,.92,
                     boxstyle='round,pad=0.01,rounding_size=0.045',
                     facecolor=fill,edgecolor=colors[i],linewidth=2,zorder=2))
        ax.text(x,y+.25,'0.796747' if i==1 else '0',ha='center',va='center',fontsize=19,zorder=3)
        ax.text(x,y-.02,'Account' if i==1 else ('Incoming' if i==0 else 'Outgoing'),
                ha='center',va='center',fontsize=16,zorder=3)
        # Display input layer-local identifiers, not invented account identities.
        local_id=node['input_global_id']-[0,60605,62101][i]
        ax.text(x,y-.27,('ID ' if i==1 else 'node ')+str(local_id),
                ha='center',va='center',fontsize=13,zorder=3)
for x,i,title in zip(xs,range(3),['Incoming','Account','Outgoing']):
    ax.text(x,-.76,rf'$V_{i}$  '+title,ha='center',va='center',
            fontsize=16,color=colors[i],fontweight='bold')
ax.set(xlim=(-.97,5.57),ylim=(-1.02,3.91))
ax.axis('off')
fig.subplots_adjust(left=0,right=1,bottom=0,top=1)
for ext in ['png','pdf']:
    fig.savefig(OUT / ('cfd_extension_fig2_style.'+ext),dpi=240,bbox_inches='tight',pad_inches=.025)
print(OUT / 'cfd_extension_fig2_style.png')
