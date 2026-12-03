"""Describe labeled AML structures without changing data, weights, or solutions."""
import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

from evaluate_aml_labels import evaluate, read_graph, save_json


def components(edges):
    adjacency = defaultdict(set)
    for a, b in edges:
        adjacency[a].add(b)
        adjacency[b].add(a)
    unseen = set(adjacency)
    result = []
    while unseen:
        start = min(unseen)
        seen, stack = {start}, [start]
        unseen.remove(start)
        while stack:
            for v in adjacency[stack.pop()]:
                if v in unseen:
                    unseen.remove(v)
                    seen.add(v)
                    stack.append(v)
        result.append(seen)
    return sorted(result, key=lambda c: (-len(c), min(c)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    data = Path('datasets_preprocessed/AML')
    sizes, weights, full_edges = read_graph(data / 'graph_ndrs_local.txt')
    with (data / 'edge_attributes.csv').open() as f:
        attrs = {(int(r['layer']), int(r['src_local']), int(r['dst_local'])):
                 {key:int(value) for key,value in r.items()} for r in csv.DictReader(f)}
    positive = {e:a for e,a in attrs.items() if a['positive_transactions_for_evaluation_only'] > 0}
    successors = defaultdict(set)
    identity_to_node = {}
    nodes = {}
    for l in range(4):
        with (data / f'nodes_layer_{l}.csv').open() as f:
            for r in csv.DictReader(f):
                key = (l, int(r['local_id']))
                nodes[key] = r
                identity_to_node[(r['bank'], r['account'])] = key
    for l,u,v in positive:
        successors[(l,u)].add((l+1,v))
    comps = components([((l,u),(l+1,v)) for l,u,v in positive])
    paths = []
    def extend(path):
        if path[-1][0] == 3:
            paths.append(path)
        else:
            for v in sorted(successors[path[-1]]):
                extend(path+[v])
    for v in sorted(v for c in comps for v in c if v[0]==0):
        extend([v])
    path_records = []
    for path in paths:
        evaluation, chosen_edges, core = evaluate(set(path),sizes,weights,full_edges,attrs)
        assert evaluation['ndrs_feasible']
        path_records.append(dict(nodes=path, evaluation=evaluation,
                                 edges=[dict(layer=l,src_local=u,dst_local=v,**{
                                     k:a[k] for k in ['paid_usd_cents','transactions','positive_transactions_for_evaluation_only']})
                                     for l,u,v in sorted(chosen_edges) for a in [attrs[l,u,v]]]))
    component_records = []
    for index, comp in enumerate(comps):
        ce=[e for e in positive if (e[0],e[1]) in comp]
        component_records.append(dict(component_id=index, nodes=len(comp),
            nodes_by_layer=[sum(v[0]==l for v in comp) for l in range(4)], edges=len(ce),
            positive_transactions=sum(positive[e]['positive_transactions_for_evaluation_only'] for e in ce),
            full_positive_paths=sum(tuple(p[0]) in comp for p in paths),
            max_positive_out_degree=max(len(successors[v]) for v in comp),
            node_ids=sorted(comp)))
    all_positive_path_edges={(a[0],a[1],b[1]) for path in paths for a,b in zip(path,path[1:])}
    stats=dict(positive_transactions=sum(a['positive_transactions_for_evaluation_only'] for a in positive.values()),
        positive_edges=len(positive), positive_nodes=sum(len(c) for c in comps),
        weak_components=len(comps), component_node_size_histogram=dict(sorted(Counter(map(len,comps)).items())),
        complete_four_layer_positive_paths=len(paths),
        positive_edges_on_complete_all_positive_paths=len(all_positive_path_edges),
        positive_transactions_on_complete_all_positive_paths=sum(attrs[e]['positive_transactions_for_evaluation_only'] for e in all_positive_path_edges),
        components_containing_full_positive_paths=sum(c['full_positive_paths']>0 for c in component_records))
    # Scan the original positive transactions for graph statistics and time checks.
    manifest=json.loads((data/'manifest.json').read_text())
    raw_edges=set();raw_positive_count=0;raw_usd_count=0;raw_usd_edges=set()
    retained_positive_records=defaultdict(list)
    with Path(manifest['input']).open() as f:
        reader=csv.reader(f);next(reader)
        for row_index,r in enumerate(reader,2):
            if r[10]!='1':continue
            raw_positive_count+=1
            a=(r[1].strip(),r[2].strip());b=(r[3].strip(),r[4].strip())
            raw_edges.add((a,b))
            if r[6]=='US Dollar' and r[8]=='US Dollar' and a!=b and float(r[5])>0 and float(r[7])>0:
                raw_usd_count+=1;raw_usd_edges.add((a,b))
                u,v=identity_to_node.get(a),identity_to_node.get(b)
                if u is not None and v is not None and v[0]==u[0]+1:
                    edge=(u[0],u[1],v[1])
                    if edge in positive:
                        retained_positive_records[edge].append(dict(csv_row=row_index,timestamp=r[0],
                            amount_paid=r[7],amount_received=r[5],currency=r[8],payment_format=r[9],label=1))
    assert raw_positive_count==5177 and raw_usd_count==1912
    for e in positive:
        assert len(retained_positive_records[e])==positive[e]['positive_transactions_for_evaluation_only']
    for record in path_records:
        sequence=[]
        for edge in record['edges']:
            edge['original_positive_transactions']=retained_positive_records[edge['layer'],edge['src_local'],edge['dst_local']]
            sequence.append(sorted(t['timestamp'] for t in edge['original_positive_transactions']))
        last=''
        temporal=True
        for times in sequence:
            possible=[t for t in times if t>=last]
            if not possible:
                temporal=False;break
            last=possible[0]
        record['has_nondecreasing_timestamp_positive_path']=temporal
    raw_components=components(raw_edges);usd_components=components(raw_usd_edges)
    raw_stats=dict(raw_positive_transactions=raw_positive_count,raw_positive_unique_account_pairs=len(raw_edges),
        raw_positive_accounts=sum(len(c) for c in raw_components),raw_positive_weak_components=len(raw_components),
        raw_positive_component_sizes=sorted(map(len,raw_components),reverse=True),
        filtered_usd_positive_transactions=raw_usd_count,filtered_usd_positive_unique_pairs=len(raw_usd_edges),
        filtered_usd_positive_weak_components=len(usd_components))
    result=dict(preprocessed_label_graph=stats, raw_label_graph=raw_stats,
        components=component_records, complete_positive_paths=path_records,
        note='An edge is positive if it contains at least one labeled transaction. Connected components are structural groups, not provided laundering-case IDs. Labels are synthetic ground truth. No data or weights changed.')
    save_json(args.output/'structures.json',result)
    with (args.output/'components.csv').open('x',newline='') as f:
        fields=[k for k in component_records[0] if k!='node_ids']
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(component_records)
    print(json.dumps(dict(preprocessed=stats,raw=raw_stats,paths=path_records),indent=2),flush=True)


if __name__=='__main__':main()
