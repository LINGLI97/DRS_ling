"""Validate and draw an equal-objective extension of the CFD DPA output."""
from pathlib import Path
import json
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch

ROOT = Path(__file__).resolve().parents[1]
CASE = ROOT / 'build/case-studies/closed-weight-search-20261120/CFD/component_001038'
OUT = CASE / 'equal_objective_extension'
OUT.mkdir(exist_ok=True)
with (ROOT / 'datasets_preprocessed/CFD/graph_ndrs_local.txt').open() as f:
    assert int(next(f)) == -1
    k = int(next(f))
    sizes = [int(next(f)) for _ in range(k)]
    m = int(next(f))
    offsets = np.r_[0, np.cumsum(sizes)]
    weights = np.loadtxt(f, max_rows=sum(sizes))
    edges = np.loadtxt(f, dtype=int)
u = offsets[edges[:, 0]] + edges[:, 1]
v = offsets[edges[:, 0]+1] + edges[:, 2]
old = json.loads((CASE / 'result.json').read_text())
original = {int(offsets[x['layer']]+x['parent_local_id']) for x in old['selected_nodes']}
center = int(offsets[1]+1038)
incoming = sorted(map(int, u[v == center]))
outgoing = sorted(map(int, v[u == center]))
def extend(pool, count):
    chosen = sorted(original.intersection(pool))
    chosen += [x for x in pool if x not in chosen][:count-len(chosen)]
    return sorted(chosen)
left, right = extend(incoming, 3), extend(outgoing, 4)
selected = set(left + [center] + right)
mask = np.isin(u, list(selected)) & np.isin(v, list(selected))
selected_edges = set(zip(map(int, u[mask]), map(int, v[mask])))
assert all((x, center) in selected_edges for x in left)
assert all((center, x) in selected_edges for x in right)
def objective(nodes):
    near = set(map(int, v[np.isin(u, list(nodes))])) | set(map(int, u[np.isin(v, list(nodes))]))
    weight = float(weights[list(nodes)].sum())
    return weight, len(near), weight/len(near)
w, nn, score = objective(selected)
assert objective(original) == (w, nn, score)
assert len(selected) == 8 and nn == 122
report = dict(description='Equal-objective extension of the DPA output, not raw DPA output',
    selection_rule='Preserve original nodes; add neighbors in increasing input node identifier order',
    selected_nodes=[dict(layer=int(np.searchsorted(offsets[1:], x, side='right')),
                         input_global_id=x, weight=float(weights[x])) for x in sorted(selected)],
    selected_edges=sorted(selected_edges), layer_counts=[3,1,4], complete_paths=12,
    total_weight=w, neighborhood_size=nn, objective_value=score,
    original_nodes=sorted(original), validated_on_full_input=True,
    omitted_neighbors=dict(incoming=len(incoming)-3, outgoing=len(outgoing)-4))
(OUT / 'validation.json').write_text(json.dumps(report, indent=2)+'\n')

plt.rcParams.update({'font.family':'DejaVu Sans', 'font.size':13, 'pdf.fonttype':42})
fig, ax = plt.subplots(figsize=(10, 6))
pos = {**{x:(0,y) for x,y in zip(left, [1.5,0,-1.5])}, center:(2.4,0),
       **{x:(4.8,y) for x,y in zip(right, [2.1,.7,-.7,-2.1])}}
for a,b in selected_edges:
    ax.add_patch(FancyArrowPatch(pos[a],pos[b],arrowstyle='-|>',mutation_scale=18,
                 shrinkA=34,shrinkB=34,linewidth=1.8,color='#718096',zorder=1))
for group,color in [(left,'#3974aa'),([center],'#b45f28'),(right,'#348675')]:
    ax.scatter([pos[x][0] for x in group],[pos[x][1] for x in group],s=2600,
               c=color,edgecolors='#243447',linewidths=1.5,zorder=3)
    for i,x in enumerate(group):
        label = '$a$' if x==center else ('$u_{%d}$'%(i+1) if x in left else '$v_{%d}$'%(i+1))
        ax.text(*pos[x],label,color='white',ha='center',va='center',fontsize=23,fontweight='bold',zorder=4)
        delta = .76 if x==center else (-.73 if x in left else .73)
        ax.text(pos[x][0]+delta,pos[x][1], 'w = 0.796747' if x==center else 'w = 0',
                ha='left' if delta>0 else 'right',va='center',fontsize=12,
                bbox=dict(facecolor='white',alpha=.9,edgecolor='none',pad=1),zorder=5)
for x,title in [(0,'Incoming transaction nodes'),(2.4,'Account'),(4.8,'Outgoing transaction nodes')]:
    ax.text(x,-2.85,title,ha='center',fontsize=12,fontweight='bold')
ax.set(xlim=(-1.5,6.25),ylim=(-3.15,2.8))
ax.axis('off')
fig.suptitle('CFD: equal-objective extension of the DPA output',fontsize=16,fontweight='bold',y=.97)
fig.text(.5,.105,'8 selected nodes  |  12 complete paths  |  w(S) = 0.796747',ha='center',fontsize=13)
fig.text(.5,.061,'Full-graph |N(S)| = 122  |  Objective value = 0.006531',ha='center',fontsize=13)
fig.text(.5,.018,'Only selected nodes are drawn; 31 incoming and 83 outgoing neighbors are omitted.',ha='center',fontsize=10,color='#555555')
fig.subplots_adjust(top=.89,bottom=.17,left=.025,right=.975)
for ext in ['png','pdf']:
    fig.savefig(OUT / ('cfd_equal_objective_extension.'+ext),dpi=220,bbox_inches='tight')
print(json.dumps(report,indent=2))
print(OUT)
