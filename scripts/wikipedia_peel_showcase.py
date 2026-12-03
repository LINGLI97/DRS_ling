"""Auditable residual-graph showcase search, with explicit semantic review.

Deletion changes the optimization instance, not the weights. Nothing in this
search claims optimality or representativeness of the complete Wikipedia graph.
"""
import argparse
from collections import defaultdict
import json
import os
from pathlib import Path
import subprocess
import time

from fullgraph_12h import validate
from wikipedia_multiroute_case import digest, topology, ROOT


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')


def path_core(active, edges):
    forward = {v for v in active if v[0] == 0}
    backward = {v for v in active if v[0] == 3}
    for layer in range(3):
        forward.update((l+1,b) for l,a,b in edges if l == layer and (l,a) in forward and (l+1,b) in active)
    for layer in reversed(range(3)):
        backward.update((l,a) for l,a,b in edges if l == layer and (l+1,b) in backward and (l,a) in active)
    return forward & backward


def main(args):
    source = args.source.resolve()
    original = json.loads(source.read_text())
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    nodes = {(v['layer'], v['local_id']): v for v in original['nodes']}
    edges = original['edges']
    binary = ROOT/'build/bin/greedySinglePathsNDRSParallel.exe'
    config = dict(source=str(source), source_sha256=digest(source), binary=str(binary),
                  binary_sha256=digest(binary), min_nodes=args.min_nodes, max_nodes=args.max_nodes,
                  threads=16, skip_initial_solution=True,
                  initial_rejection='Previous preview has three disconnected components and mixed topics',
                  deletion_unit='selected layer-page states, not all copies of a page',
                  prune_rule='Remove isolated states only; retain all remaining neighbors even if not selectable',
                  objective_scope='current residual induced graph only; not original/full graph')
    config_file = out/'config.json'
    if config_file.exists():
        assert json.loads(config_file.read_text()) == config, 'Source/configuration changed'
    else:
        save(config_file, config)
    active = set(nodes) - {tuple(v) for v in original['selected']}
    summary = []
    for iteration in range(1, args.max_rounds+1):
        case = out/f'round_{iteration:03d}'
        result_file = case/'result.json'
        if result_file.exists():
            result = json.loads(result_file.read_text())
            if result['decision'] == 'needs_semantic_review' and args.accept_candidate:
                result.update(decision='accepted', reason=args.accept_candidate)
                save(result_file, result)
                args.accept_candidate = None
            if result['decision'] in ('needs_semantic_review', 'accepted') and args.reject_candidate:
                result.setdefault('decision_history', []).append(dict(decision=result['decision'], reason=result['reason']))
                result.update(decision='rejected', reason=args.reject_candidate)
                save(result_file, result)
                args.reject_candidate = None
            summary.append(result)
            if result['decision'] != 'rejected':
                print(json.dumps(result, ensure_ascii=False), flush=True)
                break
            active -= {tuple(v) for v in result['selected_source_ids']}
            active -= {tuple(v) for v in result['path_pruned_source_ids']}
            continue
        if not path_core(active, edges):
            save(out/'stop.json', {'reason': 'No complete path remains', 'round': iteration})
            break
        # A state on no complete path may still contribute to N(S). Removing
        # such states changes the objective. Only degree-zero states are safe.
        incident = set()
        for l,a,b in edges:
            if (l,a) in active and (l+1,b) in active:
                incident.update(((l,a),(l+1,b)))
        dropped = active-incident
        active = incident
        case.mkdir(exist_ok=False)
        groups = [sorted(v for v in active if v[0] == l) for l in range(4)]
        remap = {v: (l,i) for l,g in enumerate(groups) for i,v in enumerate(g)}
        reverse = {v:k for k,v in remap.items()}
        residual_edges = [(l,remap[(l,a)][1],remap[(l+1,b)][1]) for l,a,b in edges
                          if (l,a) in active and (l+1,b) in active]
        records = [dict(nodes[v], source_local_id=v[1], local_id=remap[v][1]) for g in groups for v in g]
        graph = case/'graph_ndrs_local.txt'
        with graph.open('x') as f:
            f.write('\n'.join(map(str, [-1,4,*map(len,groups),len(residual_edges)]))+'\n')
            for r in records: f.write(f"{r['weight']:.17g}\n")
            for e in residual_edges: f.write(' '.join(map(str,e))+'\n')
        save(case/'input.json', dict(nodes=records, edges=residual_edges,
                                     source=str(source), graph_sha256=digest(graph)))
        env = dict(os.environ, OMP_NUM_THREADS='16', OMP_DYNAMIC='FALSE', OMP_PROC_BIND='TRUE',
                   OMP_PLACES='cores', NDRS_BENCH_PHASES='1')
        command = [str(binary), '-i', str(graph), '-o', str(case/'solution.txt')]
        start = time.monotonic()
        print(f'Round {iteration}: {len(active)} nodes, {len(residual_edges)} edges', flush=True)
        try:
            with (case/'run.log').open('x') as log:
                subprocess.run(command, cwd=case, env=env, stdout=log, stderr=subprocess.STDOUT,
                               timeout=args.timeout, check=True)
        except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as exc:
            save(case/'failure.json', dict(error=str(exc), command=command))
            raise
        checked = validate(graph, case/'solution.txt')
        assert checked['validation_passed'], checked
        lines = (case/'solution.txt').read_text().splitlines()
        selected = {tuple(map(int,line.split())) for line in lines[4:] if line.strip()}
        selected_source = {reverse[v] for v in selected}
        topo = topology(selected, residual_edges)
        neighbors = set()
        for l,a,b in residual_edges:
            if (l,a) in selected: neighbors.add((l+1,b))
            if (l+1,b) in selected: neighbors.add((l,a))
        page_layers = defaultdict(set)
        for v in selected | neighbors:
            page_layers[nodes[reverse[v]]['title']].add(v[0])
        repeated = {title:sorted(layers) for title,layers in page_layers.items()
                    if len(layers) > args.max_page_layers}
        reasons = []
        if not args.min_nodes <= len(selected) <= args.max_nodes: reasons.append('size outside target range')
        if topo['weak_components'] != 1: reasons.append('multiple connected components')
        if topo['complete_paths'] < 2: reasons.append('only one complete path')
        if repeated: reasons.append('same page repeated across too many layers in solution/neighborhood')
        if len(selected | neighbors) > args.max_display_nodes: reasons.append('solution plus full neighborhood too large to display')
        result = dict(round=iteration, input_nodes=len(active), input_edges=len(residual_edges),
                      selected=sorted(selected), selected_source_ids=sorted(selected_source),
                      path_pruned_source_ids=sorted(dropped),
                      selected_nodes=[dict(nodes[v], source_local_id=v[1], local_id=remap[v][1])
                                      for v in sorted(selected_source)],
                      topology=topo, validation=checked, command=command,
                      visual_screen=dict(max_page_layers=args.max_page_layers,
                                         max_display_nodes=args.max_display_nodes,
                                         display_nodes=len(selected | neighbors),
                                         repeated_pages=repeated),
                      wall_seconds=time.monotonic()-start, solve_seconds=float(lines[1].split(':')[1]),
                      decision='rejected' if reasons else 'needs_semantic_review',
                      reason='; '.join(reasons) if reasons else 'Structural criteria passed; human topic review needed')
        save(result_file, result)
        summary.append(result)
        save(out/'summary.json', summary)
        print(json.dumps({k:v for k,v in result.items() if k not in ['path_pruned_source_ids', 'command']}, ensure_ascii=False), flush=True)
        if not reasons: break
        active -= selected_source
    save(out/'summary.json', summary)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--source', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--min-nodes', type=int, default=6)
    p.add_argument('--max-nodes', type=int, default=20)
    p.add_argument('--max-rounds', type=int, default=40)
    p.add_argument('--timeout', type=int, default=300)
    p.add_argument('--max-page-layers', type=int, default=4)
    p.add_argument('--max-display-nodes', type=int, default=1000000)
    p.add_argument('--reject-candidate', help='Explicit semantic rejection of the pending candidate, then resume')
    p.add_argument('--accept-candidate', help='Explicit semantic acceptance, with review rationale')
    main(p.parse_args())
