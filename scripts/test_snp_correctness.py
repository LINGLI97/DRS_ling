"""Small, independently validated NDRS regressions for both SNP implementations."""

import os
from pathlib import Path
import subprocess
import tempfile

from fullgraph_12h import ROOT, validate


DATASETS = ('CFD', 'AML', 'Patents', 'Wikipedia_Clickstream', 'XBlock-ETH', 'DBLP')


def write_cancellation_case(path, unreachable=50_000):
    """A three-node path surrounded by many unreachable positive-weight nodes."""
    with path.open('w') as out:
        out.write(f'-1\n3\n1\n{unreachable + 1}\n1\n2\n')
        for _ in range(unreachable + 3):
            out.write('0.1\n')
        out.write('0 0 0\n1 0 0\n')


def write_empty_selection_case(path):
    """Float cancellation leaves 3 instead of 0.3, then favors an empty set."""
    path.write_text('-1\n3\n1\n3\n1\n2\n'
                    '0.1\n0.1\n100000000\n5\n0.1\n0 0 0\n1 0 0\n')


def check(binary, graph, output, variant):
    env = dict(os.environ, OMP_NUM_THREADS='4')
    subprocess.run([str(binary), '--inputFilePath', str(graph),
                    '--outputFilePath', str(output)], check=True, timeout=120, env=env)
    result = validate(graph, output)
    assert result['validation_passed'], (graph, variant, result)
    print(graph.parent.name, graph.name, variant, result['selected_nodes'],
          result['recomputed_objective'], flush=True)


def main():
    with tempfile.TemporaryDirectory(prefix='snp-correctness-') as directory:
        temporary = Path(directory)
        adversarial = temporary/'cancellation.txt'
        write_cancellation_case(adversarial)
        empty_selection = temporary/'empty_selection.txt'
        write_empty_selection_case(empty_selection)
        graphs = [ROOT/'datasets_preprocessed'/'samples_20261009'/dataset/'sample_000.txt'
                  for dataset in DATASETS] + [adversarial, empty_selection]
        for graph in graphs:
            for variant, suffix in [('serial', ''), ('parallel', 'Parallel')]:
                binary = ROOT/'build'/'bin'/f'greedyPeelingNDRS{suffix}.exe'
                check(binary, graph, temporary/f'{graph.parent.name}_{variant}.txt', variant)


if __name__ == '__main__':
    main()
