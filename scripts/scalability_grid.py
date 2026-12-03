"""Print a five-level one-factor-at-a-time plan; generation is opt-in.

Graph output is synthetic, never read from real datasets or selected by scores.
"""
import argparse
import hashlib
import json
import subprocess
import shutil
import time
from pathlib import Path

LEVELS = {
    'nodes': [200_000, 400_000, 600_000, 800_000, 1_000_000],
    'edges': [1_000_000, 2_000_000, 4_000_000, 6_000_000, 8_000_000],
    'layers': [2, 3, 4, 6, 8],
    'threads': [1, 2, 4, 8, 16],
}
BASE = dict(nodes=1_000_000, edges=6_000_000, layers=4, threads=16)
THREAD_SIZES = [1_000_000]


def plan(replicates=1):
    graphs = {}
    points = []
    for dimension, values in LEVELS.items():
        for size in (THREAD_SIZES if dimension=='threads' else [BASE['nodes']]):
            for value in values:
                cfg = dict(BASE, **{dimension: value})
                if dimension=='threads':cfg.update(nodes=size)
                keys = []
                for replicate in range(replicates):
                    key = f"n{cfg['nodes']}_m{cfg['edges']}_l{cfg['layers']}_r{replicate}"
                    graphs[key] = dict(nodes=cfg['nodes'], edges=cfg['edges'], layers=cfg['layers'],
                                       seed=2026101400+replicate, weight_max=1024)
                    keys.append(key)
                points.append(dict(dimension=dimension, value=value, threads=cfg['threads'], nodes=cfg['nodes'], graphs=keys))
    return dict(model='balanced-layer sparse random graph with coverage backbone',
                degree_definition='2m/n, not edge probability or per-layer degree',
                levels=LEVELS, baseline=BASE, replicates=replicates,
                note='All nodes lie on complete paths by construction. This is an explicit synthetic model, not uniform G(n,m). Thread levels reuse identical input files. Use the same parallel executable at every thread count.',
                graphs=graphs, points=points)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--replicates', type=int, default=1)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--generate', action='store_true')
    parser.add_argument('--generator', type=Path, default=Path('build/bin/generate_scalability_graph'))
    parser.add_argument('--validator', type=Path, default=Path('build/bin/validate_streamed_graph'))
    args = parser.parse_args()
    if not 1 <= args.replicates <= 1000:
        parser.error('replicates must be in [1,1000]')
    if args.generate and not args.output:
        parser.error('--generate requires a new --output directory')
    if args.generate and not all(p.is_file() for p in (args.generator,args.validator)):
        parser.error('build both generator and validator first')
    data = plan(args.replicates)
    if args.output:
        args.output.mkdir(parents=True, exist_ok=False)
        (args.output/'plan.json').write_text(json.dumps(data, indent=2)+'\n')
    if args.generate:
        generator = args.generator.resolve()
        validator = args.validator.resolve()
        repro=args.output/'repro';repro.mkdir()
        root=Path(__file__).resolve().parents[1]
        for p in [Path(__file__),root/'scripts/generate_scalability_graph.cpp',root/'scripts/validate_streamed_graph.cpp',root/'include/sparseSampling.h',generator,validator]:
            shutil.copy2(p,repro/p.name)
        compiler=subprocess.run(['g++','--version'],capture_output=True,text=True,check=True).stdout
        (repro/'compiler.txt').write_text(compiler)
        for key, cfg in data['graphs'].items():
            started=time.monotonic()
            path = args.output/(key+'.txt')
            result = subprocess.run([str(generator), str(cfg['nodes']), str(cfg['layers']),
                                     str(cfg['edges']), str(cfg['seed']), str(path),
                                     str(cfg['weight_max']),'--edges'], check=True, text=True, capture_output=True)
            metadata = json.loads(result.stdout)
            checked = subprocess.run([str(validator),str(path)],check=True,text=True,capture_output=True)
            metadata['validation'] = json.loads(checked.stdout)
            assert metadata['nodes']==cfg['nodes'] and metadata['edges']==cfg['edges'] and metadata['layers']==cfg['layers']
            assert metadata['validation']['passed'] and metadata['validation']['nodes']==cfg['nodes'] and metadata['validation']['edges']==cfg['edges']
            digest = hashlib.sha256()
            with path.open('rb') as f:
                for chunk in iter(lambda: f.read(8*1024*1024), b''):
                    digest.update(chunk)
            metadata['sha256'] = digest.hexdigest()
            metadata['bytes']=path.stat().st_size
            metadata['generation_validation_hash_seconds']=time.monotonic()-started
            (args.output/(key+'.json')).write_text(json.dumps(metadata, indent=2)+'\n')
            print(key, metadata, flush=True)
    else:
        print(json.dumps(data, indent=2))


if __name__ == '__main__':
    main()
