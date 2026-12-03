"""Single-column case diagrams in the paper's Figure 1 style."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'build/case-studies'
OUT = ROOT.parent / 'DRS_latex/figures/showcase'
CASES = {
    'cfd': BASE / 'cfd-transfer-samples-20261122/case_00036/CGP',
    'patents': BASE / 'ratio10-real-20261122/Patents/case_00026',
    'wikipedia': BASE / 'ratio10-real-20261122/Wikipedia_computing_context/case_00279',
}
def esc(s):
    return str(s).replace('&',r'\&').replace('_',r'\_').replace('%',r'\%')

for name, folder in CASES.items():
    r = json.loads((folder/'result.json').read_text())
    audit = json.loads((folder/'independent_audit.json').read_text())
    assert audit['weights_match_source_exactly'] and audit['exact_induced_edges_match_source']
    labels = json.loads((folder/'semantic_labels.json').read_text()) if name=='patents' else {}
    key = lambda n: (n['layer'],n['local_id'])
    S = {key(n) for n in r['selected_nodes']}
    shown = set(S)
    for l,u,v in r['edges']:
        if (l,u) in S: shown.add((l+1,v))
        if (l+1,v) in S: shown.add((l,u))
    groups = [sorted([n for n in r['nodes'] if n['layer']==l and key(n) in shown],
                     key=lambda n:(key(n) not in S,n['local_id'])) for l in range(r['k'])]
    nodes = [n for g in groups for n in g]
    ids = {key(n):chr(97+i) for i,n in enumerate(nodes)}
    pitch=.81; step=2.05 if r['k']==4 else 2.9
    top=(max(map(len,groups))-1)*pitch/2+.63
    lines=[r'\begingroup',r'\begin{tikzpicture}[x=1cm,y=1cm,>=stealth,',
           r'graph node/.style={circle,draw,fill=white,minimum size=4.6mm,inner sep=0pt,font=\small},',
           r'selected/.style={graph node,fill=gray!25,thick},',
           r'neighbor/.style={graph node,dashed},',
           r'weight/.style={font=\scriptsize,inner sep=1pt,fill=white,anchor=south}]']
    for l,g in enumerate(groups):
        lines.append(rf'\node[font=\small] at ({l*step:.3f},{top:.3f}) {{$V_{l}$}};')
        for i,n in enumerate(g):
            y=((len(g)-1)/2-i)*pitch
            style='selected' if key(n) in S else 'neighbor'
            ident=ids[key(n)]
            lines.append(rf'\node[{style}] ({ident}) at ({l*step:.3f},{y:.3f}) {{$ {ident} $}};')
    for l,u,v in r['edges']:
        a,b=(l,u),(l+1,v)
        if a not in shown or b not in shown: continue
        style='->,thick' if a in S and b in S else '->,dashed,gray'
        lines.append(rf'\draw[{style}] ({ids[a]}) -- ({ids[b]});')
    for n in nodes:
        ident=ids[key(n)]
        value=str(n['metadata']['creceive']) if name=='patents' else (f"{n['weight']:.3f}" if n['weight'] else '0')
        lines.append(rf'\node[weight] at ([yshift=.6mm]{ident}.north) {{$ {value} $}};')
    lines += [r'\end{tikzpicture}',r'\par\smallskip',
              r'{\fontsize{7.5}{8.5}\selectfont\renewcommand{\arraystretch}{1.06}',
              r'\begin{tabular}{@{}p{.48\columnwidth}@{\hspace{.04\columnwidth}}p{.48\columnwidth}@{}}']
    entries=[]
    for n in nodes:
        meta=n['metadata']; ident=ids[key(n)]
        if name=='cfd': title=['I','M','O'][n['layer']]+str(n['parent_local_id'])
        elif name=='patents':
            patent=str(meta['patent']);title='US'+patent
            if patent in labels: title+=': '+labels[patent]['label']
        else:title=meta['title'].replace('_',' ')
        entries.append(rf'\raggedright\textbf{{{ident}}}: '+esc(title))
    for i in range(0,len(entries),2):
        lines.append(entries[i]+' & '+(entries[i+1] if i+1<len(entries) else '')+r'\tabularnewline')
    lines += [r'\end{tabular}}',r'\endgroup']
    (OUT/f'{name}_case.tikz').write_text('\n'.join(lines)+'\n')
    print(name,len(nodes),'nodes')
