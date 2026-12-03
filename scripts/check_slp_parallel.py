"""Regression checks for serial/parallel equivalence, including parallel branches."""
import os
import math
from pathlib import Path
import random
import subprocess
import tempfile

from benchmark_slp import ROOT, read_solution


def main():
    rng = random.Random(20261004)
    cases = []
    for layers in (2, 3, 5):
        sizes = [16] * layers
        edges = [(layer, u, v) for layer in range(layers - 1)
                 for u in range(16) for v in range(16) if u == v or rng.random() < .15]
        cases.append((sizes, [rng.randrange(1, 10) for _ in range(sum(sizes))], edges))
    # Exercises >=4096 source initialization, Top-K copies and forward/backward sections.
    sizes = [4500, 16, 64]
    edges = [(0, u, u % 16) for u in range(4500)] + [(1, u, v) for u in range(16) for v in range(64)]
    cases.append((sizes, [1] * sum(sizes), edges))
    cases.append((sizes, [rng.randrange(0, 100) for _ in range(sum(sizes))], edges))
    with tempfile.TemporaryDirectory(prefix='slp-regression-') as directory:
        tmp = Path(directory)
        count = 0
        for index, (sizes, weights, edges) in enumerate(cases):
            graph = tmp / 'graph.txt'
            graph.write_text('\n'.join(['-1', str(len(sizes)), ' '.join(map(str, sizes)), str(len(edges)),
                                       ' '.join(map(str, weights)), *[' '.join(map(str, e)) for e in edges]]) + '\n')
            for k in (1, 5, 10):
                reference = None
                variants = [('SLPNDRS', 1)] + [('SLPNDRSParallel', t) for t in (1, 2, 4, 8)]
                if (ROOT / 'build/bin/SLPNDRSOriginal.exe').exists():
                    variants.insert(0, ('SLPNDRSOriginal', 1))
                for name, threads in variants:
                    output = tmp / 'result.txt'
                    output.unlink(missing_ok=True)
                    subprocess.run([str(ROOT / 'build/bin' / (name + '.exe')), '-i', str(graph), '-o', str(output), '-k', str(k)],
                                   env=dict(os.environ, OMP_NUM_THREADS=str(threads), OMP_DYNAMIC='FALSE'),
                                   check=True, timeout=60, stdout=subprocess.DEVNULL)
                    value, _, signature = read_solution(output)
                    selected = {tuple(map(int, line.split())) for line in output.read_text().splitlines()[4:] if line.strip()}
                    forward, backward = set(), set()
                    neighborhood = set(selected)
                    for layer, u, v in edges:
                        a, b = (layer, u), (layer + 1, v)
                        if a in selected:
                            neighborhood.add(b)
                        if b in selected:
                            neighborhood.add(a)
                        if a in selected and b in selected:
                            forward.add(a)
                            backward.add(b)
                    assert all((layer == 0 or (layer, node) in backward) and
                               (layer == len(sizes) - 1 or (layer, node) in forward)
                               for layer, node in selected)
                    expected = sum(weights[sum(sizes[:layer]) + node] for layer, node in selected) / len(neighborhood)
                    assert math.isclose(value, expected, rel_tol=1e-5, abs_tol=1e-8), (value, expected)
                    if reference is None:
                        reference = (value, signature)
                    assert (value, signature) == reference, (index, k, name, threads)
                    count += 1
        print(f'PASS: {count} runs, 5 graphs, K=1/5/10, identical objective and node set')


if __name__ == '__main__':
    main()
