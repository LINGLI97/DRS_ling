"""Render audited case solutions and their complete sampled-input neighborhoods."""
import json
import textwrap
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import to_rgb
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'build/case-studies'
OUT = BASE / 'paper-style-20261123'
CASES = {
    'CFD': BASE / 'cfd-transfer-samples-20261122/case_00036/CGP',
    'Patents': BASE / 'ratio10-real-20261122/Patents/case_00026',
    'Wikipedia': BASE / 'ratio10-real-20261122/Wikipedia_computing_context/case_00279',
}
COLORS = ['#197f8a', '#4c8a43', '#c38729', '#6078bb']
BG = ['#eef7f7', '#f0f6ed', '#fcf5e9', '#eef1fa']
CITES = {'CFD': 'DBLP:conf/sdm/ChenLGP23', 'Patents': 'hall2001nber', 'Wikipedia': 'wulczyn2015clickstream'}
plt.rcParams.update({'font.family': 'DejaVu Serif', 'font.weight': 'bold',
                     'pdf.fonttype': 42, 'mathtext.fontset': 'dejavuserif'})
OUT.mkdir(exist_ok=True)
paragraphs = []
summary = []
for name, case in CASES.items():
    r = json.loads((case / 'result.json').read_text())
    audit = json.loads((case / 'independent_audit.json').read_text())
    assert audit['weights_match_source_exactly'] and audit['exact_induced_edges_match_source']
    labels = json.loads((case / 'semantic_labels.json').read_text()) if (case / 'semantic_labels.json').exists() else {}
    key = lambda node: (node['layer'], node['local_id'])
    selected = {key(v) for v in r['selected_nodes']}
    neighborhood = set()
    for layer, u, v in r['edges']:
        a, b = (layer, u), (layer + 1, v)
        if a in selected: neighborhood.add(b)
        if b in selected: neighborhood.add(a)
    shown = selected | neighborhood
    groups = [[v for v in r['nodes'] if v['layer'] == layer and key(v) in shown] for layer in range(r['k'])]
    for group in groups:
        group.sort(key=lambda v: (key(v) not in selected, v['local_id']))
    horizontal = name == 'CFD'
    rows = max(map(len, groups))
    fig, ax = plt.subplots(figsize=(14.4, 4.5) if horizontal else (12, rows * 1.04 + .55))
    positions = {}
    width, height = (1.34, .66) if horizontal else (2.40, .83)
    for layer, group in enumerate(groups):
        if horizontal:
            center = (rows - 1) * 1.6 / 2
            ax.add_patch(FancyBboxPatch((-.82, -layer * 1.3 - .47), rows * 1.6 + .04, .94,
                         boxstyle='round,pad=0.02', facecolor=BG[layer], edgecolor='none'))
            ax.text(-1.02, -layer * 1.3, rf'$V_{layer}$', ha='right', va='center', fontsize=16)
            for i, node in enumerate(group): positions[key(node)] = (center + (i - (len(group)-1)/2)*1.6, -layer*1.3)
        else:
            ax.add_patch(FancyBboxPatch((layer * 3.05 - 1.37, -.58), 2.74, rows * 1.08 + .1,
                         boxstyle='round,pad=0.02', facecolor=BG[layer], edgecolor='none'))
            ax.text(layer * 3.05, -.85, rf'$V_{layer}$', ha='center', va='center', fontsize=17)
            for i, node in enumerate(group): positions[key(node)] = (layer * 3.05, (rows-1)*1.08/2 + ((len(group)-1)/2-i)*1.08)
    for layer, u, v in r['edges']:
        a, b = (layer, u), (layer+1, v)
        if a not in shown or b not in shown: continue
        x1, y1 = positions[a]; x2, y2 = positions[b]
        if horizontal: start, end = (x1, y1-height/2), (x2, y2+height/2)
        else: start, end = (x1+width/2, y1), (x2-width/2, y2)
        solid = a in selected and b in selected
        ax.add_patch(FancyArrowPatch(start, end, arrowstyle='-|>', mutation_scale=10,
                     linewidth=1.15 if solid else .9, color='#50565c' if solid else '#9ba1a7',
                     linestyle='-' if solid else '--', zorder=2))
    for group in groups:
        for node in group:
            layer = node['layer']; x, y = positions[key(node)]; chosen = key(node) in selected
            fill = tuple(.2+.8*c for c in to_rgb(COLORS[layer])) if chosen else BG[layer]
            ax.add_patch(FancyBboxPatch((x-width/2,y-height/2),width,height,
                         boxstyle='round,pad=0.015,rounding_size=0.05', facecolor=fill,
                         edgecolor=COLORS[layer], linewidth=1.6 if chosen else 1.2,
                         linestyle='-' if chosen else '--', zorder=3))
            meta = node['metadata']
            if name == 'CFD':
                weight = '0' if not node['weight'] else f"{node['weight']:.6f}"
                lines = [f'w = {weight}', ['I','M','O'][layer]+str(node['parent_local_id'])]
            elif name == 'Patents':
                patent = str(meta['patent'])
                title = labels.get(patent, {}).get('label', '')
                lines = [f"c = {meta['creceive']}"] + textwrap.wrap(title, 24) + [f'US{patent}']
            else:
                title = meta['title'].replace('_', ' ')
                lines = [f"w = {node['weight']:.3f}"] + textwrap.wrap(title, 24)
            ax.text(x,y,'\n'.join(lines),ha='center',va='center',fontsize=10.5 if name=='CFD' else 11,
                    fontweight='bold',linespacing=1.12,zorder=4)
    ax.autoscale_view(); ax.margins(.015); ax.axis('off')
    fig.tight_layout(pad=.1)
    for ext in ('pdf','png'): fig.savefig(OUT/f'{name.lower()}_case.{ext}',dpi=240,bbox_inches='tight',pad_inches=.025)
    plt.close(fig)
    ranges = []
    for layer in range(r['k']):
        weights = [v['weight'] for v in r['nodes'] if v['layer']==layer]
        ranges.append(f'$[{min(weights):.6f}, {max(weights):.6f}]$')
    n, m = len(r['nodes']), len(r['edges'])
    sentence = (f"We used a subgraph of the {name} dataset " +
                (f"preprocessed as in~\\cite{{{CITES[name]}}}" if name=='CFD' else f"from~\\cite{{{CITES[name]}}}") +
                f", with $|V|={n}$, $|E|={m}$, and $k={r['k']}$. The weights in layers " +
                ', '.join(f'$V_{i}$' for i in range(r['k'])) + ' are in ' + ', '.join(ranges) + ', respectively.')
    method = 'CGP' if name=='CFD' else 'DPA'
    w = sum(v['weight'] for v in r['selected_nodes'])
    caption = (f"The {method} solution on the {name} case input: {len(selected)} selected nodes and "
               f"{r['complete_paths']} complete paths, with $w(S)={w:.6f}$, $|N(S)|={len(neighborhood)}$, "
               f"and objective value ${w/len(neighborhood):.6f}$. Colors indicate layers. "
               "Selected nodes have darker fills and solid borders; unselected neighbors have lighter fills and dashed borders. "
               "Solid arrows join selected nodes; dashed arrows connect to unselected neighbors. "
               "The figure shows the solution and its complete neighborhood in the sampled input, not the entire input graph. ")
    if name=='CFD': caption += 'Labels I, M, and O identify incoming-transfer nodes, middle-account nodes, and outgoing-transfer nodes in the preprocessed graph; their numbers are graph identifiers. First- and last-layer weights are zero.'
    elif name=='Patents': caption += 'Labels show citation counts $c$ and patent identifiers; node weights are $w=\\ln(1+c)$. Short descriptions summarize the patent titles.'
    else: caption += 'Labels show page names and node weights. Edges represent aggregated transitions between page states, not a single browsing session.'
    paragraphs.append(f'% {name}\n{sentence}\n\n\\begin{{figure}}[t]\n\\centering\n\\includegraphics[width=\\columnwidth]{{{name.lower()}_case.pdf}}\n\\caption{{{caption}}}\n\\label{{fig:case-{name.lower()}-new}}\n\\end{{figure}}\n')
    summary.append(dict(dataset=name,method=method,input_nodes=n,input_edges=m,layers=r['k'],
                        input_layer_sizes=list(map(lambda l:sum(v['layer']==l for v in r['nodes']),range(r['k']))),
                        selected_nodes=len(selected),displayed_nodes=len(shown),neighborhood=len(neighborhood),
                        paths=r['complete_paths'],weight=w,objective=w/len(neighborhood),source=str(case)))
(OUT/'case_descriptions.tex').write_text('% Weight ranges are rounded to six decimal places.\n% Use references.bib from DRS_latex.\n\n'+'\n'.join(paragraphs))
(OUT/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps(summary,indent=2))
