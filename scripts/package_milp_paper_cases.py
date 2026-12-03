"""Package audited case inputs, MILP outputs and both paper-style figure variants."""
import csv
import hashlib
import json
import math
from pathlib import Path
import shutil
from fullgraph_12h import validate
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'build/case-studies/milp-paper-cases-20261203'
OUT=BASE/'deliverables';OUT.mkdir(exist_ok=True)
folders={'AMLSim':BASE/'AMLSim',
 'Patents':BASE/'Patents_search/case_002/Patents',
 'Wikipedia':BASE/'Wikipedia_context_search/case_003/Wikipedia'}
summary=[]
for name,source in folders.items():
    r=json.loads((source/'result.json').read_text());out=OUT/name;out.mkdir(exist_ok=True)
    raw=Path(r['source']) if name=='AMLSim' else source
    graph=raw/'graph_ndrs_local.txt';solution=raw/'solution.txt'
    checked=validate(graph,solution);assert checked['validation_passed']
    for src,dest in [(graph,'graph_ndrs_local.txt'),(solution,'solution.txt'),
        (source/'result.json','result.json'),(source/'case_selected.pdf','figure.pdf'),
        (source/'case_selected.png','figure.png'),(source/'case_selected.tikz','figure.tikz'),
        (source/'case_selected_caption.txt','caption.txt'),(source/'case.pdf','full_neighborhood.pdf'),
        (source/'case.png','full_neighborhood.png'),(source/'case.tikz','full_neighborhood.tikz'),
        (source/'case_caption.txt','full_neighborhood_caption.txt')]:shutil.copy2(src,out/dest)
    if (source/'semantic_labels.json').exists():shutil.copy2(source/'semantic_labels.json',out/'semantic_labels.json')
    if name=='AMLSim':shutil.copy2(raw/'selected_transfers.csv',out/'selected_transfers.csv')
    with graph.open() as f:
        assert int(next(f))==-1
        k=int(next(f));sizes=[int(next(f)) for _ in range(k)];m=int(next(f))
        nodes=[(l,i) for l,s in enumerate(sizes) for i in range(s)]
        weights={v:float(next(f)) for v in nodes}
        adj={v:set() for v in nodes};succ={v:set() for v in nodes}
        ee=[]
        for _ in range(m):
            l,u,v=map(int,next(f).split());a,b=(l,u),(l+1,v)
            adj[a].add(b);adj[b].add(a);succ[a].add(b);ee.append((a,b))
    selected={tuple(map(int,line.split())) for line in solution.read_text().splitlines()[4:] if line.strip()}
    count=0;best_path=0.;best_nodes=None
    def walk(path):
        global count,best_path,best_nodes
        if path[-1][0]==k-1:
            count+=1;nb=set().union(*(adj[v] for v in path));value=math.fsum(weights[v] for v in path)/len(nb)
            if value>best_path:best_path=value;best_nodes=path
        else:
            for v in sorted(succ[path[-1]]):walk(path+[v])
    for v in nodes:
        if v[0]==0:walk([v])
    todo=[next(iter(selected))];seen=set(todo)
    while todo:
        for v in adj[todo.pop()]&selected-seen:seen.add(v);todo.append(v)
    assert seen==selected
    metadata={(n['layer'],n['local_id']):n['metadata'] for n in r['nodes']}
    identity=lambda v: metadata[v]['account_id'] if name=='AMLSim' else (metadata[v]['patent'] if name=='Patents' else metadata[v]['page_id'])
    assert len({identity(v) for v in selected})==len(selected)
    with (out/'selected_nodes.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['layer','local_id','identity','weight','metadata'])
        for v in sorted(selected):w.writerow([*v,identity(v),weights[v],json.dumps(metadata[v])])
    proof=json.loads((raw/'verified_summary.json').read_text())['independent_fixed_ratio_milp'] if name=='AMLSim' else r['independent_optimality_check']
    assert proof['status']==2 and abs(proof.get('residual',proof.get('maximum_residual')))<1e-8 and proof['bound']<1e-8
    report=dict(dataset=name,input_nodes=len(nodes),input_edges=m,input_layers=sizes,
        input_weight_ranges=[[min(weights[l,i] for i in range(sizes[l])),max(weights[l,i] for i in range(sizes[l]))] for l in range(k)],
        selected_nodes=len(selected),selected_layers=[sum(v[0]==l for v in selected) for l in range(k)],
        selected_edges=sum(a in selected and b in selected for a,b in ee),selected_paths=r['complete_paths'],
        all_input_paths=count,best_single_path_objective=best_path,best_single_path=best_nodes,
        gain_over_best_single_path=checked['recomputed_objective']/best_path-1,
        objective=checked['recomputed_objective'],total_weight=math.fsum(weights[v] for v in selected),
        neighborhood=checked['neighbor_nodes'],connected=True,distinct_identities=len(selected),
        independently_verified_optimal=True,alternative_milp=proof,
        graph_sha256=hashlib.sha256(graph.read_bytes()).hexdigest(),validation=checked)
    (out/'verification.json').write_text(json.dumps(report,indent=2)+'\n');summary.append(report)
    print(name,report['objective'],report['selected_nodes'],'gain',report['gain_over_best_single_path'])
(OUT/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
manifest={str(p.relative_to(OUT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in OUT.rglob('*') if p.is_file() and p.name!='sha256.json'}
(OUT/'sha256.json').write_text(json.dumps(manifest,indent=2)+'\n')
