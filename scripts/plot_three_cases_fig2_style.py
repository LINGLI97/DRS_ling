"""Draw verified selected subgraphs; preserve all selected nodes and edges."""
from pathlib import Path
import json
import shutil
import subprocess
import sys
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
from matplotlib.colors import to_rgb

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'build/case-studies/closed-weight-search-20261120'
OUT=BASE/'fig2_style'
OUT.mkdir(exist_ok=True)
plt.rcParams.update({'font.family':'DejaVu Serif','font.weight':'bold',
                     'mathtext.fontset':'dejavuserif','pdf.fonttype':42})
colors=['#197f8a','#4c8a43','#c38729','#6078bb']
background=['#eef7f7','#f0f6ed','#fcf5e9','#eef1fa']
# Short descriptive labels; full patent identifiers are retained.
names={3150782:'High-capacity\ndraft gear',3386597:'Railway friction\ndraft gear',
4305514:'Plate-type\nfriction draft gear',4809419:'Draft-gear\nreconditioning',
4960215:'Friction elastomer\ndraft gear',5152409:'Draft-gear\nassembly',
5443170:'Variable-angle\nfriction clutch',5495957:'Variable-angle\nfriction clutch',
5501347:'Variable-angle\nfriction clutch',5590797:'Friction clutch /\nreconditioning'}
manifest={}
for dataset,component,stem in [('Patents',18,'patents'),('Wikipedia_Clickstream',21,'wikipedia')]:
    case=BASE/dataset/f'component_{component:06d}'
    r=json.loads((case/'shortlist_audit.json').read_text())
    wiki=stem=='wikipedia'
    groups=[[n for n in r['selected_nodes'] if n['layer']==i] for i in range(4)]
    for g in groups:
        g.sort(key=lambda n:int(n['page']['title'][-4:]) if wiki else n['metadata']['grant_year'])
    height=max(map(len,groups))*1.25
    xs=[i*2.65 for i in range(4)]
    pos={}
    for i,g in enumerate(groups):
        ys=np.linspace((height-1.25)/2+(len(g)-1)*.625,
                       (height-1.25)/2-(len(g)-1)*.625,len(g))
        for n,y in zip(g,ys):pos[i,n['local_id']]=(xs[i],float(y))
    fig,ax=plt.subplots(figsize=(13,10 if wiki else 6.6))
    for i,x in enumerate(xs):
        ax.add_patch(FancyBboxPatch((x-1.06,-.95),2.12,height+.36,
            boxstyle='round,pad=0.015,rounding_size=0.07',facecolor=background[i],edgecolor='none',zorder=0))
    # Side-to-side straight arrows stay in the gaps between columns.
    for layer,a,b in r['selected_edges']:
        x1,y1=pos[layer,a];x2,y2=pos[layer+1,b]
        ax.add_patch(FancyArrowPatch((x1+.96,y1),(x2-.96,y2),
            arrowstyle='-|>',mutation_scale=12,linewidth=1.15 if wiki else 1.5,
            color='#555555',alpha=.8 if wiki else 1,zorder=1))
    for i,g in enumerate(groups):
        for n in g:
            x,y=pos[i,n['local_id']]
            ax.add_patch(FancyBboxPatch((x-.96,y-.51),1.92,1.02,
                boxstyle='round,pad=0,rounding_size=0.035',
                facecolor=tuple(.2+.8*c for c in to_rgb(colors[i])),
                edgecolor=colors[i],linewidth=1.8,zorder=2))
            if wiki:
                lines=[f"w = {n['weight']:.3f}","Rock'n'Roll Hits",n['page']['title'][-4:]]
                fonts=[15,13,17]
            else:
                m=n['metadata']
                lines=[f"c = {m['creceive']}",names[m['patent']],f"US{m['patent']}"]
                fonts=[17,12.5,13]
            for dy,line,fs in zip([.32,0,-.34],lines,fonts):
                ax.text(x,y+dy,line,ha='center',va='center',fontsize=fs,linespacing=1.05,zorder=3)
        label=('Position '+str(i+1)) if wiki else ['1963–1974','1975–1984','1985–1994','1995–1999'][i]
        ax.text(xs[i],-.75,rf'$V_{i}$  '+label,ha='center',va='center',fontsize=14,color=colors[i])
    ax.set(xlim=(-1.1,xs[-1]+1.1),ylim=(-1,height-.55));ax.axis('off')
    fig.subplots_adjust(left=0,right=1,bottom=0,top=1)
    for ext in ['png','pdf']:fig.savefig(OUT/f'{stem}_fig2_style.{ext}',dpi=220,bbox_inches='tight',pad_inches=.03)
    plt.close(fig)
    manifest[stem]=dict(source=str(case/'shortlist_audit.json'),nodes=len(r['selected_nodes']),
        edges=len(r['selected_edges']),complete_paths=r['complete_paths'],
        objective=r['validation']['recomputed_objective'],neighborhood=r['validation']['neighbor_nodes'],
        display='All selected nodes and edges; unselected neighbors omitted',
        labels='Citation count c; weight ln(1+c); shortened patent titles' if not wiki else
        "Rounded state weights; Rock'n'Roll Hits YYYY abbreviates Billboard Top Rock'n'Roll Hits: YYYY")
subprocess.run([sys.executable,str(ROOT/'scripts/plot_cfd_extension_fig2_style.py')],check=True)
cfd=BASE/'CFD/component_001038/equal_objective_extension'
for ext in ['png','pdf']:shutil.copy2(cfd/f'cfd_extension_fig2_style.{ext}',OUT/f'cfd_fig2_style.{ext}')
manifest['cfd']=dict(source=str(cfd/'validation.json'),display='Equal-objective extension of DPA output; selected nodes only',nodes=8,complete_paths=12)
(OUT/'provenance.json').write_text(json.dumps(manifest,indent=2)+'\n')
print(OUT)
