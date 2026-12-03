"""Draw the verified selected-account case, grouping leaves by parent."""
import csv
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'build/amlsim_plot_deps'))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch
OUT=ROOT/'build/ndrs-bench/amlsim-local-case-search-v2-20261203/candidate_021/showcase'
with (OUT/'nodes.csv').open() as f:
    rows={r['account_id']:r for r in csv.DictReader(f) if r['selected']=='1'}
with (OUT/'selected_transfers.csv').open() as f: edges=list(csv.DictReader(f))
parents={a:[] for a in rows}
for r in edges: parents[r['target_account']].append(int(r['source_account']))
colors=['#c45b39','#287f88','#4b6caa','#80559b']
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,'pdf.fonttype':42})
fig,ax=plt.subplots(figsize=(11,6)); pos={}
for l in range(4):
    layer=sorted((a for a,r in rows.items() if int(r['layer'])==l),
                 key=lambda a:(min(parents[a],default=-1),int(a)))
    for i,a in enumerate(layer): pos[a]=(l*3,(len(layer)-1)/2-i)
    ax.axvspan(l*3-.75,l*3+.75,color=colors[l],alpha=.055,zorder=0)
    ax.text(l*3,-2.75,f'$V_{l}$',ha='center',fontsize=16,fontweight='bold')
for r in edges:
    a,b=pos[r['source_account']],pos[r['target_account']]; sar=int(r['sar_transaction_count'])>0
    ax.add_patch(FancyArrowPatch(a,b,arrowstyle='-|>',mutation_scale=13,shrinkA=45,shrinkB=45,
        color='#b52b30' if sar else '#777777',lw=2 if sar else 1.2,zorder=1))
    ax.text((a[0]+b[0])/2,(a[1]+b[1])/2,f'{float(r["total_amount"]):,.2f}\nt={r["first_step"]}',
        ha='center',va='center',fontsize=8,color='#a3292e' if sar else '#444444',
        bbox=dict(facecolor='white',edgecolor='none',alpha=.9,pad=1),zorder=2)
for a,(x,y) in pos.items():
    r=rows[a]; mark=' *' if r['is_sar']=='1' else ''; color=colors[int(r['layer'])]
    ax.text(x,y,f'A{a}{mark}\nw={float(r["weight"]):.3f}',ha='center',va='center',color='white',
        fontweight='bold',fontsize=11,bbox=dict(boxstyle='round,pad=.5',facecolor=color,edgecolor=color),zorder=3)
ax.set_xlim(-1,10);ax.set_ylim(-3,2.7);ax.axis('off');fig.tight_layout(pad=.4)
fig.savefig(OUT/'solution.pdf',bbox_inches='tight');fig.savefig(OUT/'solution.png',dpi=200,bbox_inches='tight')
