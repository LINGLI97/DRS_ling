"""Summarize all saved FlowScope parameter runs without discarding failures."""
import argparse
import csv
import json
import math
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    records = [json.loads(p.read_text()) for p in args.directory.glob('alpha_*/comparison.json')]
    records.sort(key=lambda r: r['alpha'])
    assert records
    assert len({r['graph_sha256'] for r in records}) == 1
    assert len({tuple(r['weighted_input_sha256']) for r in records}) == 1
    assert len({r['upstream_commit'] for r in records}) == 1
    rows = []
    for record in records:
        optimum = next(r['recomputed_objective'] for r in record['baselines'] if r['method'] == 'MILP')
        e = record['flowscope_ndrs']
        row = {
            'alpha': record['alpha'],
            'valid_ndrs_solution': e['ndrs_feasible'],
            'selected_layer_0': e['selected_by_layer'][0],
            'selected_layer_1': e['selected_by_layer'][1],
            'selected_layer_2': e['selected_by_layer'][2],
            'selected_nodes': e['selected_nodes'],
            'weight_sum': e['weight_sum'],
            'neighborhood_nodes': e['neighborhood_nodes'],
            'raw_output_ratio': e['ndrs_objective'],
            'ndrs_objective_if_feasible': e['ndrs_objective'] if e['ndrs_feasible'] else None,
            'quality_vs_milp': e['ndrs_objective'] / optimum if e['ndrs_feasible'] else None,
            'solve_seconds_local': record['solve_seconds_local'],
            'native_reported': record['flowscope_reported_objective'],
            'native_recomputed': record['flowscope_independently_recomputed_objective'],
            'native_score_matches': math.isclose(record['flowscope_reported_objective'],
                record['flowscope_independently_recomputed_objective'], rel_tol=1e-7, abs_tol=1e-6),
        }
        rows.append(row)
    best = max((row for row in rows if row['valid_ndrs_solution']),
               key=lambda row: row['ndrs_objective_if_feasible'], default=None)
    summary = {
        'graph_sha256': records[0]['graph_sha256'],
        'upstream_commit': records[0]['upstream_commit'],
        'parameter': 'alpha',
        'ndrs_optimum': optimum,
        'best_among_tested_parameters_only': best,
        'rows': rows,
        'note': 'Same CFD and transaction amounts; original peeling rules. No account identity checks. Invalid raw outputs are not reported as feasible NDRS solutions.',
    }
    with (args.directory / 'summary.json').open('x') as stream:
        json.dump(summary, stream, indent=2)
        stream.write('\n')
    with (args.directory / 'summary.csv').open('x', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
