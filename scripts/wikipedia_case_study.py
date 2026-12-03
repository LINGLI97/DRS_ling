"""Reproducible audit of a real full-graph DPA solution and its topic context.

The topic is annual Torneo Descentralizado pages. A local repeat uses ALL
weak components of this topic that have no neighbors outside the topic in
the cleaned graph. Their weights and full neighborhoods are unchanged.
No selected status is assigned by the visualization.
"""
import argparse
import hashlib
from itertools import islice
import json
from pathlib import Path
import time

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'datasets_preprocessed/Wikipedia_Clickstream'
HISTORY = ROOT / 'build/ndrs-bench/dataset-latest-20261010-070336/results/Wikipedia_Clickstream_DPA_parallel'


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 ** 2), b''):
            h.update(chunk)
    return h.hexdigest()


def extract(out):
    out.mkdir(parents=True, exist_ok=False)
    start = time.monotonic()
    pages = pd.read_csv(DATA / 'pages.csv', keep_default_na=False)
    topic = pages[pages.title.str.fullmatch(r'\d{4}_Torneo_Descentralizado')]
    page_info = {int(row.page_id): dict(page_id=int(row.page_id), title=row.title,
                  incoming_clicks=int(row.incoming_clicks), outgoing_clicks=int(row.outgoing_clicks),
                  state_weight=float(row.state_weight)) for row in topic.itertuples()}
    print(f'Topic rule selected {len(page_info)} annual pages', flush=True)
    candidates = {}
    for layer in range(4):
        for frame in pd.read_csv(DATA / f'nodes_layer_{layer}.csv', chunksize=500000):
            for row in frame[frame.page_id.isin(page_info)].itertuples():
                candidates[(layer, int(row.local_id))] = dict(page_info[int(row.page_id)],
                                                        layer=layer, parent_local_id=int(row.local_id))
    history_lines = (HISTORY / 'solution.txt').read_text().splitlines()
    selected = {tuple(map(int, line.split())) for line in history_lines[4:] if line.strip()}
    assert selected <= set(candidates)
    incident = []
    graph = DATA / 'graph_ndrs_local.txt'
    with graph.open() as stream:
        assert int(next(stream)) == -1
        k = int(next(stream)); assert k == 4
        sizes = [int(next(stream)) for _ in range(k)]
        offsets = np.r_[0, np.cumsum(sizes)]
        edge_count = int(next(stream))
        weights = np.fromiter(islice(stream, int(offsets[-1])), dtype=float, count=int(offsets[-1]))
        mask = np.zeros(len(weights), dtype=bool)
        global_to_state = {}
        for state, record in candidates.items():
            gid = int(offsets[state[0]]) + state[1]
            global_to_state[gid] = state
            mask[gid] = True
            assert np.isclose(weights[gid], record['state_weight'], rtol=1e-12)
        print(f'Scanning {edge_count:,} cleaned edges for {len(candidates)} candidate states', flush=True)
        seen = 0
        while seen < edge_count:
            chunk = np.loadtxt(stream, dtype=np.int64, max_rows=min(1000000, edge_count - seen), ndmin=2)
            us = offsets[chunk[:, 0]] + chunk[:, 1]
            vs = offsets[chunk[:, 0] + 1] + chunk[:, 2]
            kept = chunk[mask[us] | mask[vs]]
            incident.extend((int(l), int(a), int(b)) for l, a, b in kept)
            seen += len(chunk)
            if seen % 10000000 == 0:
                print(f'Scanned {seen:,} / {edge_count:,}', flush=True)
        assert not stream.read().strip()
    adjacency = {v: set() for v in candidates}
    internal = []
    for layer, a, b in incident:
        u, v = (layer, a), (layer + 1, b)
        if u in adjacency: adjacency[u].add(v)
        if v in adjacency: adjacency[v].add(u)
        if u in adjacency and v in adjacency: internal.append((u, v))
    unseen = set(candidates); components = []
    while unseen:
        root = min(unseen); unseen.remove(root); comp = {root}; todo = [root]
        while todo:
            u = todo.pop()
            for v in adjacency[u] & unseen:
                unseen.remove(v); comp.add(v); todo.append(v)
        neighbors = set().union(*(adjacency[v] for v in comp))
        closed = neighbors <= comp
        feasible = all((v[0] == 0 or any(u[0] == v[0]-1 for u in adjacency[v] & comp)) and
                       (v[0] == 3 or any(u[0] == v[0]+1 for u in adjacency[v] & comp)) for v in comp)
        components.append(dict(nodes=sorted(comp), closed=closed, feasible=feasible,
                               external_neighbors=len(neighbors-comp)))
    eligible = set().union(*(set(map(tuple, c['nodes'])) for c in components if c['closed'] and c['feasible']))
    assert selected <= eligible, 'Historical solution not in the full-neighborhood-preserving input'
    full_neighbors = set().union(*(adjacency[v] for v in selected))
    selected_weight = sum(candidates[v]['state_weight'] for v in selected)
    objective = selected_weight / len(full_neighbors)
    old_result = json.loads((HISTORY / 'result.json').read_text())
    assert np.isclose(objective, old_result['recomputed_objective'], rtol=1e-12)
    assert len(full_neighbors) == old_result['neighbor_nodes']
    layers = [sorted(v for v in eligible if v[0] == l) for l in range(4)]
    local_ids = {v: (l, i) for l, layer in enumerate(layers) for i, v in enumerate(layer)}
    repeat_edges = [(local_ids[u][0], local_ids[u][1], local_ids[v][1]) for u, v in internal
                    if u in eligible and v in eligible]
    repeat_graph = out / 'graph_ndrs_local.txt'
    with repeat_graph.open('x') as f:
        f.write('\n'.join(map(str, [-1, 4, *map(len, layers), len(repeat_edges)])) + '\n')
        for layer in layers:
            for state in layer: f.write(format(candidates[state]['state_weight'], '.17g') + '\n')
        for edge in sorted(repeat_edges): f.write(' '.join(map(str, edge)) + '\n')
    records = [dict(candidates[v], local_layer=local_ids[v][0], local_id=local_ids[v][1],
                    historical_selected=v in selected) for v in sorted(eligible)]
    report = dict(topic_rule=r'\d{4}_Torneo_Descentralizado', input_scope='All closed, feasible topic components',
                  parent_graph=str(graph), parent_sha256=digest(graph),
                  parent_manifest=json.loads((DATA / 'manifest.json').read_text()),
                  historical_result=old_result, historical_solution=str(HISTORY / 'solution.txt'),
                  historical_solution_sha256=digest(HISTORY / 'solution.txt'),
                  candidate_pages=len(page_info), candidate_states=len(candidates),
                  all_topic_components=components, repeat_nodes=len(eligible), repeat_edges=len(repeat_edges),
                  full_neighborhood_preserved=True, weights_unchanged=True,
                  selected_nodes=sorted(selected), selected_weight=selected_weight,
                  full_neighbors=sorted(full_neighbors), objective=objective,
                  nodes=records, edges=sorted(repeat_edges), repeat_graph_sha256=digest(repeat_graph),
                  extraction_seconds=time.monotonic()-start)
    (out / 'extraction.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({k:report[k] for k in ('candidate_pages','candidate_states','repeat_nodes','repeat_edges',
                      'selected_nodes','selected_weight','full_neighbors','objective','extraction_seconds')}, indent=2), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    extract(args.output)
