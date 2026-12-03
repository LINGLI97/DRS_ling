"""Verify constituent paths and the retained solution's original full neighborhood."""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path


def main(case):
    data=json.loads((case/'display_graph.json').read_text())
    result=json.loads((case/'result.json').read_text())
    config=json.loads((case.parent/'config.json').read_text())
    nodes={(v['layer'],v['local_id']):v for v in data['nodes']}
    selected=set(map(tuple,result['selected']))
    assert len({v['patent'] for v in nodes.values()})==len(nodes)
    adj=defaultdict(set);succ=defaultdict(set)
    for l,a,b in data['edges']:
        u,v=(l,a),(l+1,b);adj[u].add(v);adj[v].add(u)
        if u in selected and v in selected:succ[u].add(v)
    def score(s):
        neighbors=set().union(*(adj[v] for v in s))
        weight=math.fsum(nodes[v]['weight'] for v in s)
        return dict(weight=weight,neighbor_count=len(neighbors),objective=weight/len(neighbors))
    paths=[]
    def walk(path):
        if path[-1][0]==3:
            paths.append(dict(nodes=path,patents=[nodes[v]['patent'] for v in path],**score(path)))
        else:
            for v in sorted(succ[path[-1]]):walk(path+[v])
    for v in sorted(selected):
        if v[0]==0:walk([v])
    assert len(paths)==result['topology']['complete_paths']
    paths.sort(key=lambda p:p['objective'],reverse=True)
    metrics=score(selected)
    assert math.isclose(metrics['objective'],result['validation']['recomputed_objective'],abs_tol=1e-12)
    source_selected={(nodes[v]['layer'],nodes[v]['parent_local_id']) for v in selected}
    source_neighbors=set();source_weights=[]
    with open(config['input']) as f:
        assert int(next(f))==-1 and int(next(f))==4
        sizes=[int(next(f)) for _ in range(4)];m=int(next(f))
        for l,size in enumerate(sizes):
            for a in range(size):
                w=float(next(f))
                if (l,a) in source_selected:source_weights.append(w)
        for _ in range(m):
            l,a,b=map(int,next(f).split())
            if (l,a) in source_selected:source_neighbors.add((l+1,b))
            if (l+1,b) in source_selected:source_neighbors.add((l,a))
        assert not f.read().strip()
    residual_neighbors=set().union(*(adj[v] for v in selected))
    residual_original_ids={(nodes[v]['layer'],nodes[v]['parent_local_id']) for v in residual_neighbors}
    assert math.isclose(math.fsum(source_weights),metrics['weight'],abs_tol=1e-12)
    analysis=dict(selected_metrics=metrics,complete_constituent_paths=paths,
                  improvement_over_best_constituent_path=metrics['objective']/paths[0]['objective']-1,
                  full_original_neighbor_count=len(source_neighbors),
                  full_original_objective=math.fsum(source_weights)/len(source_neighbors),
                  same_neighborhood_before_any_peeling=source_neighbors==residual_original_ids,
                  original_weights_verified=True,distinct_patent_identities_verified=True,
                  caveat='DPA heuristic, not a proven optimum. Path comparison only considers paths within this selected subgraph.')
    (case/'analysis.json').write_text(json.dumps(analysis,indent=2)+'\n')
    print(json.dumps(analysis,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('case',type=Path);a=p.parse_args();main(a.case.resolve())
