"""Prepare a nodes-only replacement; preserve the other three running jobs.

Uses the original frozen algorithms and runner. The original layers job waits
on a symlink to this replacement's MILP completion marker (same WLS lane).
"""
import argparse
import copy
from datetime import datetime, timezone
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

from fullgraph_12h import digest, save

ROOT = Path(__file__).resolve().parents[1]
SIZES = [1_000_000, 2_500_000, 5_000_000, 7_500_000, 10_000_000]


def prepare(old, graphs, batch):
    os.umask(0o077)
    original = json.loads((old/'manifest.json').read_text())
    graphs.mkdir(parents=True, exist_ok=False)
    repro = graphs/'repro'
    repro.mkdir()
    for p in [Path(__file__), ROOT/'scripts/generate_scalability_graph.cpp',
              ROOT/'scripts/validate_streamed_graph.cpp', ROOT/'include/sparseSampling.h',
              ROOT/'build/bin/generate_scalability_graph', ROOT/'build/bin/validate_streamed_graph']:
        shutil.copy2(p, repro/p.name)
    plan = dict(dimension='nodes', replicates=1, levels=dict(nodes=SIZES),
                baseline=dict(edges=60_000_000, layers=4, threads=16),
                model='balanced-layer sparse random graph with coverage backbone',
                graphs={}, points=[])
    datasets = {}
    for n in SIZES:
        key = f'n{n}_m60000000_l4_r0'
        p = graphs/(key+'.txt')
        cfg = dict(nodes=n, edges=60_000_000, layers=4, seed=2026101400, weight_max=1024)
        plan['graphs'][key] = cfg
        plan['points'].append(dict(dimension='nodes', value=n, nodes=n, threads=16, graphs=[key]))
        start = time.monotonic()
        if key in original['datasets']:
            src = Path(original['datasets'][key]['path'])
            assert digest(src) == original['datasets'][key]['sha256']
            p.symlink_to(src)
            meta = dict(cfg, reused_from=str(src))
        else:
            q = subprocess.run([str(repro/'generate_scalability_graph'),str(n),'4','60000000',
                                '2026101400',str(p),'1024','--edges'],
                               capture_output=True,text=True,check=True)
            meta = json.loads(q.stdout)
        q = subprocess.run([str(repro/'validate_streamed_graph'),str(p)],
                           capture_output=True,text=True,check=True)
        checked = json.loads(q.stdout)
        assert checked['passed'] and checked['nodes']==n and checked['edges']==60_000_000
        with p.open() as f:
            assert int(next(f)) == -1 and int(next(f)) == 4
            assert sum(int(next(f)) for _ in range(4)) == n
            assert int(next(f)) == 60_000_000
        meta.update(validation=checked,sha256=digest(p),bytes=p.stat().st_size,
                    generation_validation_hash_seconds=time.monotonic()-start)
        save(graphs/(key+'.json'),meta)
        datasets[key] = dict(path=str(p),sha256=meta['sha256'],nodes=n,edges=60_000_000,layers=4,memory_gib=1600)
        print(key,'validated',round(time.monotonic()-start,1),'seconds',flush=True)
    save(graphs/'plan.json',plan)
    batch.mkdir(parents=True,exist_ok=False)
    for name in ['launcher.py','fullgraph_12h.py','submit_ndrs_dlc.py']:
        assert digest(old/name)==original['scripts_sha256'][name]
        shutil.copy2(old/name,batch/name)
    # Immutable binaries are reused, not rebuilt or changed mid-experiment.
    for b in original['binaries'].values():
        assert digest(Path(b['path']))==b['sha256']
    m = copy.deepcopy(original)
    m['cases'] = [c for c in m['cases'] if c['dimension']=='nodes']
    for c in m['cases']:
        c['graph_key'] = c['dataset'] = f'n{c["parameter_value"]}_m60000000_l4_r0'
        assert c['threads']==16 and c['graph_key'] in datasets
    assert len(m['cases'])==75
    assert all(c['phase']=='heuristics' for c in m['cases'][:60])
    assert all(c['method']=='MILP' for c in m['cases'][60:])
    m.update(datasets=datasets,expected_jobs=1,expected_cases=75,
             created_utc=datetime.now(timezone.utc).isoformat(),replaces_nodes_batch=str(old),
             frozen_code_from=str(old),predecessors={'nodes':None},not_before_epoch=time.time()+360)
    save(batch/'input_plan.json',plan)
    m['input_plan_sha256']=digest(batch/'input_plan.json')
    save(batch/'manifest.json',m)
    save(batch/'schedule_checks.json',dict(passed=True,expected_cases=75,
         per_dimension=dict(nodes=dict(total=75,heuristics=60,milp=15)),
         heuristic_before_milp=True,graph_count=5,graph_replicates=1,run_repeats=3,
         fixed_edges=60_000_000,fixed_layers=4,fixed_threads=16))
    gate=old/'nodes.milp_done.json'
    assert not gate.exists() and not gate.is_symlink(), 'Inspect existing WLS gate before replacing'
    gate.symlink_to(batch/'nodes.milp_done.json')
    save(old/'nodes_replacement.json',dict(replacement=str(batch),graphs=str(graphs),
         reason='Single-variable nodes experiment: fixed 60M edges, 4 layers, 16 threads',
         old_job='dlcxumia36ouv77a',old_job_status='Stopped',
         layers_license_gate=str(gate),note='Old results retained; other jobs unchanged.'))
    print('Prepared',batch,flush=True)


def submit(batch):
    spec=importlib.util.spec_from_file_location('frozen_scalability_launcher',batch/'launcher.py')
    runner=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    runner.DIMENSIONS=['nodes']
    runner.submit(batch)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['prepare','submit'])
    p.add_argument('--old',type=Path)
    p.add_argument('--graphs',type=Path)
    p.add_argument('--batch',type=Path,required=True)
    a=p.parse_args()
    if a.action=='prepare':
        assert a.old and a.graphs
        prepare(a.old.resolve(),a.graphs.resolve(),a.batch.resolve())
    else:
        submit(a.batch.resolve())
