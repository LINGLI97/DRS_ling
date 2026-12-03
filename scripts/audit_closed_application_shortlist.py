"""Audit selected DPA cases and compare their constituent complete paths."""
from collections import defaultdict
import json
import math
from pathlib import Path
import pandas as pd
from fullgraph_12h import ROOT, save

BASE=ROOT/'build/case-studies/closed-weight-search-20261120'
shortlist=[]
for dataset,c in [('Patents',18),('Wikipedia_Clickstream',21),('CFD',1038)]:
    case=BASE/dataset/f'component_{c:06d}'
    r=json.loads((case/'result.json').read_text())
    with (case/'graph_ndrs_local.txt').open() as f:
        assert int(next(f))==-1
        k=int(next(f));sizes=[int(next(f)) for _ in range(k)];m=int(next(f))
        weights={(l,a):float(next(f)) for l in range(k) for a in range(sizes[l])}
        edges=[tuple(map(int,next(f).split())) for _ in range(m)]
    selected={(n['layer'],n['local_id']) for n in r['selected_nodes']}
    adjacency=defaultdict(set);succ=defaultdict(list)
    for l,a,b in edges:
        u,v=(l,a),(l+1,b);adjacency[u].add(v);adjacency[v].add(u);succ[u].append(v)
    paths=[]
    def visit(path):
        if path[-1][0]==k-1:
            neighbors=set().union(*(adjacency[v] for v in path))
            weight=math.fsum(weights[v] for v in path)
            paths.append(dict(nodes=path,weight=weight,neighbors=len(neighbors),objective=weight/len(neighbors)))
        else:
            for v in succ[path[-1]]:
                if v in selected:visit(path+[v])
    for v in sorted(selected):
        if v[0]==0:visit([v])
    best=max(paths,key=lambda p:p['objective'])
    assert len(paths)==r['complete_paths']
    neighbors=set().union(*(adjacency[v] for v in selected))
    weight=math.fsum(weights[v] for v in selected)
    assert math.isclose(weight/len(neighbors),r['validation']['recomputed_objective'],rel_tol=1e-12)
    if dataset=='Wikipedia_Clickstream':
        ids={n['metadata']['page_id'] for n in r['selected_nodes']}
        lookup={}
        for chunk in pd.read_csv(ROOT/'datasets_preprocessed/Wikipedia_Clickstream/pages.csv',chunksize=500000):
            for row in chunk[chunk.page_id.isin(ids)].to_dict('records'):lookup[int(row['page_id'])]=row
        for n in r['selected_nodes']:n['page']=lookup[n['metadata']['page_id']]
        r['distinct_pages']=len(ids)
    r.update(dataset=dataset,selected_weight=weight,neighbor_count=len(neighbors),
        selected_layer_sizes=[sum(v[0]==l for v in selected) for l in range(k)],
        best_constituent_path=best,complete_constituent_paths=paths,
        improvement_over_best_constituent_path=weight/len(neighbors)/best['objective']-1,
        input_scope='A complete weak component, extracted without changing weights or removing neighbors',
        comparison_scope='Best complete path contained in this DPA output, not all paths in the full graph',
        source_result=str(case/'result.json'))
    save(case/'shortlist_audit.json',r);shortlist.append(r)
save(BASE/'shortlist.json',shortlist)
print('Audited three shortlisted cases; original result files unchanged.')
