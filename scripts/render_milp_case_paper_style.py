"""Paper-style single-column TikZ diagrams, including every solution neighbor."""
import argparse
import csv
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'build/case-studies/milp-paper-cases-20261203'

def identifier(i):
    s=''
    while True:
        s=chr(97+i%26)+s;i=i//26-1
        if i<0:return s

def esc(s):
    return str(s).replace('\\',r'\textbackslash{}').replace('&',r'\&').replace('_',r'\_').replace('%',r'\%').replace('#',r'\#')

def prepare_amlsim():
    source=ROOT/'build/ndrs-bench/amlsim-local-case-search-v2-20261203/candidate_021/showcase'
    out=BASE/'AMLSim';out.mkdir(exist_ok=True)
    with (source/'nodes.csv').open() as f:rows=list(csv.DictReader(f))
    nodes=[dict(layer=int(r['layer']),local_id=int(r['local_id']),weight=float(r['weight']),metadata=r) for r in rows]
    with (source/'graph_ndrs_local.txt').open() as f:
        next(f);k=int(next(f));sizes=[int(next(f)) for _ in range(k)];m=int(next(f))
        for _ in nodes:next(f)
        edges=[list(map(int,next(f).split())) for _ in range(m)]
    summary=json.loads((source/'verified_summary.json').read_text())
    r=dict(dataset='AMLSim',k=k,nodes=nodes,edges=edges,
        selected_nodes=[n for n in nodes if n['metadata']['selected']=='1'],
        input_nodes=len(nodes),input_edges=m,input_layer_sizes=sizes,
        objective=summary['objective'],total_weight=summary['total_weight'],neighbor_count=summary['neighborhood_size'],
        complete_paths=summary['paths'],verified_optimal=True,source=str(source))
    (out/'result.json').write_text(json.dumps(r,indent=2)+'\n')
    return out

def render(folder,selected_only=False):
    r=json.loads((folder/'result.json').read_text());name=r['dataset']
    assert r['verified_optimal']
    key=lambda n:(n['layer'],n['local_id'])
    selected={key(n) for n in r['selected_nodes']};shown=set(selected)
    for l,u,v in r['edges']:
        if (l,u) in selected:shown.add((l+1,v))
        if (l+1,v) in selected:shown.add((l,u))
    if selected_only:shown=set(selected)
    stem='case_selected' if selected_only else 'case'
    groups=[sorted((n for n in r['nodes'] if n['layer']==l and key(n) in shown),
                   key=lambda n:(key(n) not in selected,n['local_id'])) for l in range(r['k'])]
    nodes=[n for group in groups for n in group];ids={key(n):identifier(i) for i,n in enumerate(nodes)}
    pitch=.70 if max(map(len,groups))>9 else .81;step=2.05
    positions={}
    for l,g in enumerate(groups):
        chosen=[n for n in g if key(n) in selected];other=[n for n in g if key(n) not in selected]
        for i,n in enumerate(chosen):positions[key(n)]=((len(chosen)-1)/2-i)*pitch
        half=(len(chosen)-1)*pitch/2
        for i,n in enumerate(other):
            positions[key(n)]=(half+(i//2+1)*pitch)*(1 if i%2==0 else -1)
    top=max(positions.values())+.63
    lines=[r'\begingroup',r'\begin{tikzpicture}[x=1cm,y=1cm,>=stealth,',
        r'graph node/.style={circle,draw,fill=white,minimum size=4.6mm,inner sep=0pt,font=\small},',
        r'selected/.style={graph node,fill=gray!25,thick},',r'neighbor/.style={graph node,dashed},',
        r'weight/.style={font=\scriptsize,inner sep=1pt,fill=white,anchor=south}]']
    for l,g in enumerate(groups):
        lines.append(rf'\node[font=\small] at ({l*step:.3f},{top:.3f}) {{$V_{l}$}};')
        for i,n in enumerate(g):
            style='selected' if key(n) in selected else 'neighbor';ident=ids[key(n)]
            lines.append(rf'\node[{style}] ({ident}) at ({l*step:.3f},{positions[key(n)]:.3f}) {{$ {ident} $}};')
    lines.append(r'\begin{pgfonlayer}{background}')
    for l,u,v in r['edges']:
        a,b=(l,u),(l+1,v)
        if a not in shown or b not in shown:continue
        if a not in selected and b not in selected:continue
        style='->,thick' if a in selected and b in selected else '->,dashed,gray'
        lines.append(rf'\draw[{style}] ({ids[a]}) -- ({ids[b]});')
    lines.append(r'\end{pgfonlayer}')
    for n in nodes:
        ident=ids[key(n)];value=str(n['metadata']['creceive']) if name=='Patents' else f'{n["weight"]:.3f}'
        lines.append(rf'\node[weight] at ([yshift=.6mm]{ident}.north) {{$ {value} $}};')
    lines += [r'\end{tikzpicture}',r'\par\smallskip',
        r'{\fontsize{7.5}{8.5}\selectfont\renewcommand{\arraystretch}{1.06}',
        r'\begin{tabular}{@{}p{.48\columnwidth}@{\hspace{.04\columnwidth}}p{.48\columnwidth}@{}}']
    labels=json.loads((folder/'semantic_labels.json').read_text()) if (folder/'semantic_labels.json').exists() else {}
    entries=[]
    for n in nodes:
        m=n['metadata'];ident=ids[key(n)]
        if name=='AMLSim':title='Account '+m['account_id']+(' (SAR)' if m['is_sar']=='1' else '')
        elif name=='Patents':
            patent=str(m['patent']);title='US'+patent
            if patent in labels:title+=': '+labels[patent]['label']
        else:title=m['title'].replace('_',' ')
        entries.append(rf'\raggedright\textbf{{{ident}}}: '+esc(title))
    for i in range(0,len(entries),2):lines.append(entries[i]+' & '+(entries[i+1] if i+1<len(entries) else '')+r'\tabularnewline')
    lines += [r'\end{tabular}}',r'\endgroup']
    (folder/(stem+'.tikz')).write_text('\n'.join(lines)+'\n')
    # Ship a measured minipage directly: tight PDF, no standalone package needed.
    wrapper=r'''\documentclass[10pt]{article}
\usepackage{tikz}
\usepackage[T1]{fontenc}
\usetikzlibrary{arrows,backgrounds}
\pagestyle{empty}
\begin{document}
\setbox0=\vbox{\hsize=8.5cm\parindent=0pt\noindent\begin{minipage}{8.5cm}\centering\input{case.tikz}\end{minipage}}
\pdfpagewidth=\dimexpr\wd0+4pt\relax
\pdfpageheight=\dimexpr\ht0+\dp0+4pt\relax
\hoffset=-1in\voffset=-1in
\shipout\vbox{\kern2pt\hbox{\kern2pt\box0}}
\end{document}
'''
    wrapper=wrapper.replace('case.tikz',stem+'.tikz')
    (folder/(stem+'.tex')).write_text(wrapper)
    with (folder/(stem+'_compile.log')).open('w') as f:
        subprocess.run(['pdflatex','-interaction=nonstopmode','-halt-on-error',stem+'.tex'],cwd=folder,stdout=f,stderr=subprocess.STDOUT,check=True)
    subprocess.run(['pdftoppm','-png','-scale-to','1800','-singlefile',stem+'.pdf',stem],cwd=folder,check=True)
    caption=f'The MILP solution on the {name} case: {len(selected)} selected nodes and {r["complete_paths"]} complete paths, with w(S)={r["total_weight"]:.6f}, |N(S)|={r["neighbor_count"]}, and objective value {r["objective"]:.6f}. Shaded circles with solid borders are selected nodes; white circles with dashed borders are unselected neighbors. '
    caption+=('Numbers above nodes are citation counts c; weights are ln(1+c).' if name=='Patents' else 'Numbers above nodes are weights.')
    if selected_only:
        caption=caption.replace(' white circles with dashed borders are unselected neighbors.',' only selected nodes are shown.')
        caption+=' The neighborhood size includes unselected neighbors not displayed in this compact diagram.'
    else:caption+=' All neighbors of selected nodes are shown; only edges incident to selected nodes are drawn.'
    caption+=' The key identifies '+('accounts; SAR denotes an account label, not a label on every displayed transfer.' if name=='AMLSim' else ('patents.' if name=='Patents' else 'pages.'))
    (folder/(stem+'_caption.txt')).write_text(caption+'\n')
    (folder/(stem+'_audit.json')).write_text(json.dumps(dict(displayed_nodes=len(shown),selected_nodes=len(selected),
        all_solution_neighbors_displayed=not selected_only,source='Current main_pvldb.tex Figure 2/3/4 TikZ style'),indent=2)+'\n')
    print(folder/(stem+'.pdf'))

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('folder',nargs='?',type=Path);ap.add_argument('--amlsim',action='store_true');ap.add_argument('--selected-only',action='store_true');a=ap.parse_args()
    render(prepare_amlsim() if a.amlsim else a.folder.resolve(),a.selected_only)
