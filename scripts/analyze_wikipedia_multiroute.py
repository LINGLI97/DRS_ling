"""Enumerate every complete single path; compare it with the saved DPA output."""
import argparse
from collections import defaultdict
import json
from pathlib import Path


def analyze(path):
    r=json.loads(path.read_text())
    nodes={(n['layer'],n['local_id']):n for n in r['nodes']}
    succ=defaultdict(set); adj=defaultdict(set)
    for l,a,b in r['edges']:
        u,v=(l,a),(l+1,b);succ[u].add(v);adj[u].add(v);adj[v].add(u)
    paths=[]
    def extend(prefix):
        if prefix[-1][0]==3:
            neighbors=set().union(*(adj[v] for v in prefix))
            value=sum(nodes[v]['weight'] for v in prefix)/len(neighbors)
            paths.append((value,prefix,len(neighbors)))
        else:
            for v in sorted(succ[prefix[-1]]):extend(prefix+[v])
    for v in sorted(nodes):
        if v[0]==0:extend([v])
    assert paths
    best=max(paths,key=lambda row:row[0])
    selected=set(map(tuple,r['selected']))
    selected_paths=[p for p in paths if set(p[1])<=selected]
    assert len(selected_paths)==r['topology']['complete_paths']
    value=r['validation']['recomputed_objective']
    analysis=dict(topic=r['name'],enumerated_complete_paths=len(paths),
        best_single_path_objective=best[0],best_single_path=best[1],
        best_single_path_titles=[nodes[v]['title'] for v in best[1]],
        best_single_path_neighbors=best[2],dpa_objective=value,
        dpa_over_best_single_path=value/best[0],selected_paths=len(selected_paths),
        selected_unique_pages=len({nodes[v]['page_id'] for v in selected}),
        selected_titles=sorted({nodes[v]['title'] for v in selected}),
        selected_edges=[e for e in r['edges'] if (e[0],e[1]) in selected and (e[0]+1,e[2]) in selected],
        best_single_path_exhaustively_verified=True,
        dpa_global_optimality_claimed=False,
        comparison_scope='Same topic-induced graph, unchanged original weights')
    (path.parent/'path_analysis.json').write_text(json.dumps(analysis,indent=2)+'\n')
    print(json.dumps(dict(name=r['name'],selected_nodes=len(selected),
                          topology=r['topology'],**analysis),indent=2),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('batch',type=Path)
    for path in sorted(parser.parse_args().batch.glob('*/result.json')):analyze(path)
