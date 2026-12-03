"""Export the verified case-study neighborhoods as native, full-width TikZ."""
import json
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'build/case-studies'
OUT = ROOT.parent / 'DRS_latex/figures/showcase'
CASES = {
    'cfd': BASE / 'cfd-transfer-samples-20261122/case_00036/CGP',
    'patents': BASE / 'ratio10-real-20261122/Patents/case_00026',
    'wikipedia': BASE / 'ratio10-real-20261122/Wikipedia_computing_context/case_00279',
}
COLORS = ['197F8A', '4C8A43', 'C38729', '6078BB']

def escape(s):
    return s.replace('&', r'\&').replace('_', r'\_').replace('%', r'\%').replace('#', r'\#')

for name, folder in CASES.items():
    data = json.loads((folder / 'result.json').read_text())
    audit = json.loads((folder / 'independent_audit.json').read_text())
    assert audit['weights_match_source_exactly'] and audit['exact_induced_edges_match_source']
    labels = json.loads((folder / 'semantic_labels.json').read_text()) if name == 'patents' else {}
    key = lambda n: (n['layer'], n['local_id'])
    selected = {key(n) for n in data['selected_nodes']}
    neighbors = set()
    for layer, u, v in data['edges']:
        a, b = (layer, u), (layer+1, v)
        if a in selected: neighbors.add(b)
        if b in selected: neighbors.add(a)
    shown = selected | neighbors
    groups = [sorted([n for n in data['nodes'] if n['layer']==layer and key(n) in shown],
                     key=lambda n: (key(n) not in selected, n['local_id'])) for layer in range(data['k'])]
    rows = max(map(len, groups))
    pitch = 1.90 if name != 'cfd' else 1.02
    boxheight = 1.68 if name != 'cfd' else .80
    step = 4.35 if name != 'cfd' else 6.5
    width = 3.35 if name != 'cfd' else 3.0
    lines = ['% Generated from verified result.json; no weights or edges are modified.',
             r'\begingroup']
    for i, color in enumerate(COLORS): lines.append(r'\definecolor{caseLayer'+str(i)+'}{HTML}{'+color+'}')
    lines += [r'\begin{tikzpicture}[x=1cm,y=1cm,',
              r'casebox/.style={rounded corners=2pt,align=center,inner sep=3pt,outer sep=1pt,',
              rf'text width={width}cm,minimum height={boxheight}cm,font=\linespread{{1}}\fontsize{{10}}{{11}}\selectfont\bfseries}},',
              r'caseedge/.style={->,>=stealth,line width=.65pt,draw=black!65}]']
    top = (rows-1)*pitch/2 + boxheight/2+.16
    bottom = -top
    pos = {}
    for layer, group in enumerate(groups):
        x = layer*step
        lines.append(rf'\fill[caseLayer{layer}!7,rounded corners=4pt] ({x-width/2-.22:.3f},{bottom:.3f}) rectangle ({x+width/2+.22:.3f},{top:.3f});')
        lines.append(rf'\node[font=\large\bfseries] at ({x:.3f},{bottom-.35:.3f}) {{$V_{layer}$}};')
        for i, n in enumerate(group): pos[key(n)] = (x, ((len(group)-1)/2-i)*pitch)
    # Invisible anchors establish the exact box boundaries before drawing edges.
    for group in groups:
        for n in group:
            layer, local = key(n); x,y = pos[key(n)]
            lines.append(rf'\node[casebox,opacity=0] (n{layer}x{local}) at ({x:.3f},{y:.3f}) {{\strut}};')
    edgecount = 0
    for layer,u,v in data['edges']:
        a,b = (layer,u),(layer+1,v)
        if a not in shown or b not in shown: continue
        style = '' if a in selected and b in selected else ',dashed,draw=black!40'
        lines.append(rf'\draw[caseedge{style}] (n{layer}x{u}.east) -- (n{layer+1}x{v}.west);')
        edgecount += 1
    for group in groups:
        for n in group:
            layer,local = key(n); x,y = pos[key(n)]; meta=n['metadata']
            if name=='cfd':
                w = f"{n['weight']:.6f}" if n['weight'] else '0'
                text = rf'$w={w}$\\'+['I','M','O'][layer]+str(n['parent_local_id'])
            elif name=='patents':
                patent = str(meta['patent'])
                title = labels.get(patent,{}).get('label','')
                text = rf'$c={meta["creceive"]}$\\' + (r'\\'.join(escape(t) for t in textwrap.wrap(title,20))+r'\\' if title else '') + 'US'+patent
            else:
                text = rf'$w={n["weight"]:.3f}$\\' + r'\\'.join(escape(t) for t in textwrap.wrap(meta['title'].replace('_',' '),20))
            style = f'fill=caseLayer{layer}!80,line width=1pt' if key(n) in selected else f'fill=caseLayer{layer}!7,dashed,line width=.8pt'
            lines.append(rf'\node[casebox,draw=caseLayer{layer},{style}] at ({x:.3f},{y:.3f}) {{{text}}};')
    lines += [r'\end{tikzpicture}',r'\endgroup']
    (OUT/f'{name}_case.tikz').write_text('\n'.join(lines)+'\n')
    print(f'{name}: {len(shown)} displayed nodes, {len(selected)} selected nodes, {edgecount} displayed edges')
