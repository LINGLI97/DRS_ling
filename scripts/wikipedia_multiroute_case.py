"""Exploratory, topic-induced Wikipedia cases; retain every candidate/result.

All four position layers and frozen weights come from the cleaned input.
Local and full-input neighborhoods are separately recorded; neither an
induced-topic objective nor a visual excerpt is a full-graph optimum claim.
"""
import argparse
from collections import defaultdict
import csv
import hashlib
from itertools import islice
import json
import math
import os
from pathlib import Path
import subprocess
import time

import numpy as np
import pandas as pd

from fullgraph_12h import validate

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'datasets_preprocessed/Wikipedia_Clickstream'
TOPICS = {
    'solar_system': ['Sun', 'Mercury_(planet)', 'Venus', 'Earth', 'Moon', 'Mars', 'Solar_System'],
    'apollo_11': ['Apollo_program', 'Apollo_11', 'Neil_Armstrong', 'Buzz_Aldrin',
                  'Michael_Collins_(astronaut)', 'Saturn_V', 'Apollo_Lunar_Module', 'Moon', 'Earth'],
    'harry_potter': ['Harry_Potter', 'Harry_Potter_(character)', 'Hogwarts',
                    'Hermione_Granger', 'Ron_Weasley', 'Albus_Dumbledore',
                    'Lord_Voldemort', 'Severus_Snape', 'Draco_Malfoy'],
    'european_football': ['Premier_League', 'UEFA_Champions_League', 'UEFA_Europa_League',
                          '2025–26_Premier_League', '2025–26_UEFA_Champions_League',
                          '2025–26_UEFA_Europa_League', 'Arsenal_F.C.', 'Liverpool_F.C.',
                          'Manchester_City_F.C.', 'Chelsea_F.C.'],
}


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(8*1024**2), b''): h.update(chunk)
    return h.hexdigest()


def topology(selected, edges):
    pred = defaultdict(set); succ = defaultdict(set); und = defaultdict(set)
    for l, a, b in edges:
        u, v = (l, a), (l+1, b)
        if u in selected and v in selected:
            succ[u].add(v); pred[v].add(u); und[u].add(v); und[v].add(u)
    counts = {v: 1 for v in selected if v[0] == 0}
    for l in range(1, 4):
        for v in selected:
            if v[0] == l: counts[v] = sum(counts.get(u, 0) for u in pred[v])
    total = sum(counts[v] for v in selected if v[0] == 3)
    components = 0; unseen = set(selected)
    while unseen:
        components += 1; todo = [unseen.pop()]
        while todo:
            for v in und[todo.pop()] & unseen:
                unseen.remove(v); todo.append(v)
    return dict(complete_paths=total, branching_nodes=sum(len(succ[v]) > 1 for v in selected),
                merging_nodes=sum(len(pred[v]) > 1 for v in selected), weak_components=components)


def main(out):
    out.mkdir(parents=True, exist_ok=False)
    print('Reading exact cleaned page metadata', flush=True)
    pages = pd.read_csv(DATA / 'pages.csv', keep_default_na=False)
    titles = set().union(*map(set, TOPICS.values()))
    pages = pages[pages.title.isin(titles)]
    info = {int(r.page_id): dict(page_id=int(r.page_id), title=r.title,
            incoming_clicks=int(r.incoming_clicks), outgoing_clicks=int(r.outgoing_clicks),
            weight=float(r.state_weight)) for r in pages.itertuples()}
    states = {}
    for l in range(4):
        for chunk in pd.read_csv(DATA / f'nodes_layer_{l}.csv', chunksize=1000000):
            for r in chunk[chunk.page_id.isin(info)].itertuples():
                states[(l, int(r.local_id))] = dict(info[int(r.page_id)], layer=l,
                                                   parent_local_id=int(r.local_id))
    parent = DATA / 'graph_ndrs_local.txt'
    incident = []
    with parent.open() as f:
        assert int(next(f)) == -1 and int(next(f)) == 4
        sizes = [int(next(f)) for _ in range(4)]; offsets = np.r_[0, np.cumsum(sizes)]
        m = int(next(f))
        weights = np.fromiter(islice(f, int(offsets[-1])), dtype=float, count=int(offsets[-1]))
        mask = np.zeros(len(weights), dtype=bool)
        for (l, v), r in states.items():
            mask[offsets[l]+v] = True
            assert math.isclose(weights[offsets[l]+v], r['weight'], rel_tol=1e-12)
        seen = 0
        print(f'Scanning {m:,} edges for {len(states)} topic states', flush=True)
        while seen < m:
            chunk = np.loadtxt(f, dtype=np.int64, max_rows=min(1000000, m-seen), ndmin=2)
            us = offsets[chunk[:,0]] + chunk[:,1]; vs = offsets[chunk[:,0]+1] + chunk[:,2]
            incident.extend(tuple(map(int, row)) for row in chunk[mask[us] | mask[vs]])
            seen += len(chunk)
            if seen % 10000000 == 0: print(f'Scanned {seen:,} / {m:,}', flush=True)
        assert not f.read().strip()
    parent_hash = digest(parent)
    assert parent_hash == json.loads((DATA/'manifest.json').read_text())['graph_sha256']
    binary = ROOT/'build/bin/greedySinglePathsNDRSParallel.exe'
    all_results = []
    for name, names in TOPICS.items():
        case = out/name; case.mkdir()
        chosen = {v for v, r in states.items() if r['title'] in names}
        edges = [(l,a,b) for l,a,b in incident if (l,a) in chosen and (l+1,b) in chosen]
        used = {(l,a) for l,a,b in edges} | {(l+1,b) for l,a,b in edges}
        chosen &= used  # Only completely isolated states are removed.
        layers = [sorted(v for v in chosen if v[0] == l) for l in range(4)]
        ids = {v:(l,i) for l, group in enumerate(layers) for i,v in enumerate(group)}
        inverse = {local:parent_state for parent_state,local in ids.items()}
        local_edges = [(l,ids[(l,a)][1],ids[(l+1,b)][1]) for l,a,b in edges]
        graph = case/'graph_ndrs_local.txt'
        with graph.open('x') as f:
            f.write('\n'.join(map(str,[-1,4,*map(len,layers),len(edges)]))+'\n')
            for layer in layers:
                for v in layer:f.write(format(states[v]['weight'],'.17g')+'\n')
            for edge in sorted(local_edges):f.write(' '.join(map(str,edge))+'\n')
        nodes = [dict(states[v],local_id=ids[v][1]) for v in sorted(chosen)]
        command = [str(binary),'-i',str(graph),'-o',str(case/'solution.txt')]
        env = dict(os.environ,OMP_NUM_THREADS='16',OMP_DYNAMIC='FALSE',
                   OMP_PROC_BIND='TRUE',OMP_PLACES='cores',NDRS_BENCH_PHASES='1')
        print(f'Running DPA: {name}, {len(chosen)} states, {len(edges)} edges', flush=True)
        t0=time.monotonic()
        with (case/'run.log').open('x') as log:
            proc=subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,env=env,
                                cwd=case,timeout=300,check=True)
        checked=validate(graph,case/'solution.txt')
        assert checked['validation_passed'],checked
        lines=(case/'solution.txt').read_text().splitlines()
        selected={tuple(map(int,line.split())) for line in lines[4:] if line.strip()}
        selected_parent={inverse[v] for v in selected}
        full_neighbors=set()
        for l,a,b in incident:
            u,v=(l,a),(l+1,b)
            if u in selected_parent:full_neighbors.add(v)
            if v in selected_parent:full_neighbors.add(u)
        weight=sum(states[v]['weight'] for v in selected_parent)
        neighbors=set()
        for l,a,b in local_edges:
            if (l,a) in selected:neighbors.add((l+1,b))
            if (l+1,b) in selected:neighbors.add((l,a))
        result=dict(name=name,requested_titles=names,missing_titles=sorted(set(names)-set(pages.title)),
             scope='Topic-induced subgraph of the cleaned four-position Wikipedia input',
             parent_graph=str(parent),parent_sha256=parent_hash,graph_sha256=digest(graph),
             binary=str(binary),binary_sha256=digest(binary),command=command,threads=16,
             wall_seconds=time.monotonic()-t0,solve_seconds=float(lines[1].split(':')[1]),
             input_nodes=len(chosen),input_edges=len(local_edges),nodes=nodes,edges=sorted(local_edges),
             selected=sorted(selected),selected_weight=weight,local_neighbors=sorted(neighbors),
             full_neighbor_count=len(full_neighbors),full_graph_objective=weight/len(full_neighbors),
             validation=checked,topology=topology(selected,local_edges),
             output_source='Unmodified DPA output; no manual union of paths',
             same_page_at_multiple_positions_allowed=True,observed_user_sessions=False)
        (case/'result.json').write_text(json.dumps(result,indent=2)+'\n')
        with (case/'nodes.csv').open('x',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(nodes[0])+['selected']);writer.writeheader()
            writer.writerows(dict(r,selected=(r['layer'],r['local_id']) in selected) for r in nodes)
        all_results.append(result)
        print(json.dumps({k:result[k] for k in ('name','input_nodes','input_edges','selected',
                            'validation','topology','full_neighbor_count','full_graph_objective')}),flush=True)
    (out/'summary.json').write_text(json.dumps(all_results,indent=2)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    main(p.parse_args().output.resolve())
