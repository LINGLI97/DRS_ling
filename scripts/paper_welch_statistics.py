"""HNSN-style Welch tests on the frozen, currently plotted subgraph scores.

No multiple-comparison adjustment. Cohort selection is unchanged.
The archived paired/Holm analysis is not used by this report.
"""
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.stats import ttest_ind

PAPER = Path('/mnt/workspace/ling/DRS_latex/figures/results')


def main():
    groups = defaultdict(list)
    with (PAPER / 'paired_scores.csv').open() as f:
        for row in csv.DictReader(f):
            groups[row['dataset'], row['comparator']].append(row)
    with (PAPER / 'subgraphs_merged.csv').open() as f:
        plotted = {(r['dataset'], r['method']): float(r['mean_objective'])
                   for r in csv.DictReader(f)}
    tests = []
    for (dataset, comparator), rows in groups.items():
        assert len(rows) == 500
        assert len({r['selected_id'] for r in rows}) == 500
        a = np.array([float(r['dpa']) for r in rows])
        b = np.array([float(r['other']) for r in rows])
        assert np.isfinite(a).all() and np.isfinite(b).all()
        for method, values in [('DPA', a), (comparator, b)]:
            assert math.isclose(values.mean(), plotted[dataset, method],
                                rel_tol=1e-9, abs_tol=1e-12)
        result = ttest_ind(a, b, equal_var=False, alternative='two-sided')
        assert math.isfinite(result.pvalue)
        tests.append(dict(dataset=dataset, comparator=comparator,
                          n_dpa=len(a), n_other=len(b),
                          mean_difference=float((a-b).mean()),
                          statistic=float(result.statistic),
                          df=float(result.df), p_value=float(result.pvalue)))
    assert len(tests) == 25
    report = dict(test='two-sided Welch t-test of raw objectives',
                  multiple_comparison_adjustment=None, threshold=0.005,
                  source='paired_scores.csv; same frozen selected cohorts as the figures',
                  interpretation='Describes selected cohorts, not an unconditioned population; selection and graph overlap remain.',
                  tests=tests)
    (PAPER / 'welch_statistics.json').write_text(json.dumps(report, indent=2)+'\n')
    for r in tests:
        print(r['dataset'], r['comparator'], f"p={r['p_value']:.8g}",
              f"mean_difference={r['mean_difference']:.8g}")
    print('p<0.005:', sum(r['p_value'] < 0.005 for r in tests), '/ 25')


if __name__ == '__main__':
    main()
