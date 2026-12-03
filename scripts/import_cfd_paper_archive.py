"""Rebuild the supplied CFD C++ reference, then adapt its graph to NDRS."""
import argparse
from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path
import subprocess
import zipfile


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, default=Path('CFD_MHNSN.zip'))
    parser.add_argument('--output', type=Path, default=Path('datasets/CFD/processed/v4_paper_archive'))
    a = parser.parse_args()
    out = a.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    source = out / 'reference'
    source.mkdir()
    # Explicit allowlist: no archive executables and no arbitrary archive paths.
    with zipfile.ZipFile(a.archive) as archive:
        for name in ['generateBankData.cpp', 'trans_filtered.csv', 'Readme.txt', 'clean.py', 'cfd_three_layers.txt']:
            (source / name).write_bytes(archive.read('CFD_MHNSN/' + name))
    cpp = source / 'generateBankData.cpp'
    exe = source / 'generateBankData_rebuilt'
    build = subprocess.run(['g++', '-std=c++17', '-O2', str(cpp), '-o', str(exe)], capture_output=True, text=True, check=True)
    (source / 'build.log').write_text(build.stdout + build.stderr)
    # This program was inspected before use. The package's prebuilt binaries are not run.
    run = subprocess.run([str(exe), str(source / 'trans_filtered.csv')], cwd=source,
                         capture_output=True, text=True, check=True, timeout=180)
    (source / 'run.log').write_text(run.stdout + run.stderr)
    original = source / 'graph_bankClean'
    with original.open() as f:
        sizes = [int(f.readline()) for _ in range(3)]
        first_edges = int(f.readline())
        middle_weights = [float(f.readline()) for _ in range(sizes[1])]
        pairs = [tuple(map(int, line.split())) for line in f if line.strip()]
    assert all(len(p) == 2 for p in pairs)
    edges = [(0, u, v) for u, v in pairs[:first_edges]] + [(1, u, v) for u, v in pairs[first_edges:]]
    assert len(set(edges)) == len(edges)
    assert all(math.isfinite(w) and w >= 0 for w in middle_weights)
    used = [set() for _ in range(3)]
    for l, u, v in edges:
        assert 0 <= u < sizes[l] and 0 <= v < sizes[l + 1]
        used[l].add(u)
        used[l + 1].add(v)
    maps = [{v: i for i, v in enumerate(sorted(s))} for s in used]
    assert len(used[1]) == sizes[1]
    weights = [[0.0] * len(used[0]), [middle_weights[i] for i in sorted(used[1])], [0.0] * len(used[2])]
    converted = sorted((l, maps[l][u], maps[l + 1][v]) for l, u, v in edges)
    graph = out / 'graph_ndrs_local.txt'
    with graph.open('x') as f:
        f.write('-1\n3\n' + ''.join(f'{len(s)}\n' for s in used) + f'{len(converted)}\n')
        for layer in weights:
            for w in layer:
                f.write(f'{w:.17g}\n')
        for l, u, v in converted:
            f.write(f'{l} {u} {v}\n')
    with (out / 'reference_node_mapping.csv').open('x', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['layer', 'reference_id', 'ndrs_local_id'])
        for l, mp in enumerate(maps):
            writer.writerows((l, old, new) for old, new in sorted(mp.items()))
    din = Counter(v for l, u, v in converted if l == 0)
    dout = Counter(u for l, u, v in converted if l == 1)
    source_degree = Counter(u for l, u, v in converted if l == 0)
    target_degree = Counter(v for l, u, v in converted if l == 1)
    assert len(din) == len(dout) == len(used[1])
    assert all(x == 1 for x in source_degree.values()) and all(x == 1 for x in target_degree.values())
    optimum = max(w / (din[i] + dout[i] + 1) for i, w in enumerate(weights[1]))
    manifest = dict(archive=str(a.archive.resolve()), archive_sha256=digest(a.archive),
                    reference_cpp_sha256=digest(cpp), reference_input_sha256=digest(source / 'trans_filtered.csv'),
                    reference_output_sha256=digest(original), graph_sha256=digest(graph),
                    converter_sha256=digest(Path(__file__)),
                    compiler=subprocess.check_output(['g++', '--version'], text=True).splitlines()[0],
                    reference_declared_sizes=sizes, actual_sizes=list(map(len, used)),
                    removed_isolated_reference_ids=[sorted(set(range(sizes[l]))-used[l]) for l in range(3)],
                    edges=len(converted), interface_edges=[first_edges, len(pairs)-first_edges],
                    components=len(used[1]), no_isolated_nodes=True, all_nodes_on_complete_paths=True,
                    weight_rule='Exact emitted weights from unmodified generateBankData.cpp; endpoints zero',
                    balance_rule='Reference initializes moneyIn with balance at first incoming transfer, then adds later incoming amounts; moneyOut sums outgoing amounts',
                    outer_identity='One source/target node per incoming/outgoing transfer, not unique counterparty account',
                    adaptation='Remove unused IDs introduced by source+1/target+1, reindex, add zero endpoint weights and NDRS header',
                    precision='Reference C++ uses stof and default stream precision; preserved, not recomputed',
                    objective_caveat='NDRS objective differs from HNSN/MHNSN; graph and emitted middle weights preserved',
                    exact_ndrs_optimum_from_disjoint_stars=optimum,
                    reference_node_mapping_note='Maps compiled reference IDs to NDRS IDs; raw transaction identity not exported by original C++')
    (out / 'manifest.json').write_text(json.dumps(manifest, indent=2))
    print(json.dumps(manifest, indent=2))


if __name__ == '__main__':
    main()
