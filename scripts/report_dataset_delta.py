"""Measure Delta on the exact full-graph and paper scalability inputs."""
import concurrent.futures
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SYN = Path('/mnt/workspace/ling_cpfs/DRS_ling/datasets_preprocessed/scalability_small_single_20261015')
OUT = ROOT / 'build/dataset-delta-20261119'

def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(8*1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()

def measure(item):
    name, kind, path = item
    result = json.loads(subprocess.check_output([str(OUT/'measure_graph_delta'), str(path)], text=True))
    result.update(name=name, kind=kind, path=str(path), sha256=digest(path))
    if kind == 'synthetic':
        meta = json.loads(path.with_suffix('.json').read_text())
        assert result['sha256'] == meta['sha256'], name
        for key in ['nodes', 'edges', 'layers']:
            assert result[key] == meta[key], (name, key)
    else:
        meta = json.loads((path.parent/'manifest.json').read_text())
        assert result['sha256'] == meta['graph_sha256'], name
    print(name, result['delta'], flush=True)
    return result

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    subprocess.run(['g++','-O3','-std=c++17',str(ROOT/'scripts/measure_graph_delta.cpp'),'-o',str(OUT/'measure_graph_delta')],check=True)
    items = [(name,'full',ROOT/'datasets_preprocessed'/directory/'graph_ndrs_local.txt')
             for name,directory in [('CFD','CFD'),('AML','AML'),('Patents','Patents'),
                                    ('Wikipedia','Wikipedia_Clickstream'),('XBlock','XBlock-ETH')]]
    plan=json.loads((SYN/'plan.json').read_text())
    items += [(key,'synthetic',SYN/(key+'.txt')) for key in plan['graphs']]
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        rows=list(pool.map(measure,items))
    report=dict(definition='Delta = max_v max(in_degree(v), out_degree(v)); not total degree',
                input_assumption='Previously validated simple graphs; counting input edges without changing files.',
                rows=rows,synthetic_points=plan['points'])
    (OUT/'delta_report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(OUT/'delta_report.json',flush=True)

if __name__=='__main__':
    main()
