"""Compact showcase with original citation counts as node labels."""
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

OUT = Path('/mnt/workspace/ling/DRS_latex/figures/showcase')
plt.rcParams.update({'font.family': 'DejaVu Serif', 'pdf.fonttype': 42})
# Citation counts verified against datasets_preprocessed/Patents/nodes_layer_*.csv
# (creceive column). Membership, positions and edges remain unchanged.
nodes = [
    (0, 1, 8, 'Pump suction\nbend', 'US3421446', True),
    (1, 1, 8, 'Offset-chamber\npump', 'US3859008', True),
    (2, 0, 3, 'Fluid-machine\ncasing', 'US4799857', True),
    (2, 1, 1, 'Turbocharger\nturbine', 'US4648790', False),
    (2, 2, 5, 'Centrifugal\nliquid pump', 'US4880352', True),
    (3, 0, 0, 'Inlet flow\ndivider', 'US5397216', True),
    (3, 1, 2, 'Axial-turbine\nrunner', 'US5425617', True),
    (3, 2, 0, 'Pump output\nregulation', 'US5833434', True),
]
edges = [(0, 1), (1, 2), (1, 3), (1, 4), (2, 5), (4, 6), (4, 7)]
colors = ['#197f8a', '#4c8a43', '#c38729', '#6078bb']
background = ['#eef7f7', '#f0f6ed', '#fcf5e9', '#eef1fa']
fig, ax = plt.subplots(figsize=(7.6, 4.05))
fig.subplots_adjust(left=.005, right=.995, bottom=.005, top=.995)
ax.set_xlim(-.68, 4.88); ax.set_ylim(-.44, 3.16); ax.axis('off')
positions = [(col*1.4, 2.64-row*1.04) for col,row,*_ in nodes]
for col in range(4):
    ax.add_patch(FancyBboxPatch((col*1.4-.67, -.40), 1.34, 3.53,
                               boxstyle='round,pad=0.0,rounding_size=0.06',
                               facecolor=background[col], edgecolor='none', zorder=0))
for a,b in edges:
    sx,sy=positions[a]; ex,ey=positions[b]
    start,end=(sx+.59,sy),(ex-.59,ey)
    selected=nodes[a][-1] and nodes[b][-1]
    ax.annotate('',xy=end,xytext=start,arrowprops=dict(arrowstyle='-|>',
        color='#444444' if selected else '#999999',lw=1.25,
        linestyle='-' if selected else '--',shrinkA=1,shrinkB=1),zorder=1)
for index,(col,row,citations,name,patent,selected) in enumerate(nodes):
    x,y=positions[index]
    from matplotlib.colors import to_rgb
    fill = tuple(.20 + .80*c for c in to_rgb(colors[col])) if selected else background[col]
    ax.add_patch(FancyBboxPatch((x-.59,y-.47),1.18,.94,
        boxstyle='round,pad=0,rounding_size=0.035',facecolor=fill,
        edgecolor=colors[col],linewidth=1.6,linestyle='-' if selected else '--',zorder=2))
    label = f'c = {citations}'
    ax.text(x,y+.39,label,ha='center',va='top',fontsize=13.5,fontweight='bold')
    ax.text(x,y+.16,name,ha='center',va='top',fontsize=13.5,fontweight='bold',linespacing=1.0)
    ax.text(x,y-.24,patent,ha='center',va='top',fontsize=12.7,color='#222222',fontweight='bold')
for col,years in enumerate(['1963–1974','1975–1984','1985–1994','1995–1999']):
    ax.text(col*1.4,-.24,rf'$V_{col}$  '+years,ha='center',va='center',fontsize=12.8,fontweight='bold',color=colors[col])
for ext in ['pdf','png']:
    fig.savefig(OUT / ('patents_fluid_machinery_compact.'+ext),dpi=220,bbox_inches='tight',pad_inches=.01)
plt.close(fig)
