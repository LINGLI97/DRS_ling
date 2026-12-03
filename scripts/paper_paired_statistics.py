"""Paired score summaries on the exact plotted cohorts; exploratory after selection."""
import csv
import json
import math
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from scipy.stats import ttest_rel

PAPER = Path('/mnt/workspace/ling/DRS_latex/figures/results')
OLD = Path('/mnt/workspace/ling_cpfs/DRS_ling/ndrs-bench')
REC = Path('/mnt/spark/ling/DRS_ling/ndrs-bench/baselines-recovery-20261106')
WIKI = Path('/mnt/spark/ling/DRS_ling/ndrs-bench/wiki-conditioned-quality-time-20261108/selected/Wikipedia_Clickstream')
DATASETS = ['CFD', 'AML', 'Patents', 'Wikipedia_Clickstream', 'XBlock-ETH']
METHODS = ['SNP', 'WRP', 'RRP', 'SLP', 'CGP']


def read_csv(p):
    with p.open() as f:
        return list(csv.DictReader(f))


def main():
    tests, pairs = [], []
    frozen = json.loads((REC / 'manifest.json').read_text())
    plotted = {(r['dataset'], r['method']): float(r['mean_objective'])
               for r in read_csv(PAPER / 'subgraphs_merged.csv')}
    for ds in DATASETS:
        cohort = WIKI if ds == 'Wikipedia_Clickstream' else OLD / (
            'dpa-conditioned-new-20261014-004500' if ds == 'Patents'
            else 'conditioned-three-all-20261014-155900') / 'selected' / ds
        data = read_csv(cohort / 'results.csv')
        selected = {r['selected_id']: r for r in json.loads((cohort / 'manifest.json').read_text())['rows']}
        lookup = {(int(r['selected_id']), r['method']): float(r['objective']) for r in data}
        if ds != 'Wikipedia_Clickstream':
            def get(pair):
                i, method = pair
                r = json.loads((REC / 'results' / f'small_{ds}_{i:03d}_p16_{method}' / 'result.json').read_text())
                assert r['validation_passed'] and r['status'] == 'finished'
                assert r['sample_id'] == i and r['source_dataset'] == ds
                assert Path(r['input']) == cohort / f'sample_{i:03d}.txt'
                assert frozen['datasets'][r['dataset']]['sha256'] == selected[i]['sha256']
                return (i, method), r['recomputed_objective']
            with ThreadPoolExecutor(max_workers=24) as pool:
                lookup.update(pool.map(get, [(i, m) for i in range(500) for m in ['WRP', 'RRP']]))
        for method in ['DPA'] + METHODS:
            values = np.array([lookup[i, method] for i in range(500)])
            assert math.isclose(values.mean(), plotted[ds, method], rel_tol=1e-9, abs_tol=1e-12)
        a = np.array([lookup[i, 'DPA'] for i in range(500)])
        for method in METHODS:
            b = np.array([lookup[i, method] for i in range(500)])
            diff = a - b
            p = 1.0 if np.all(diff == 0) else float(ttest_rel(a, b).pvalue)
            tests.append(dict(dataset=ds, comparator=method, pairs=500,
                mean_difference=float(diff.mean()), sd_difference=float(diff.std(ddof=1)),
                nominal_p=p, wins=int(sum(diff > 1e-8)), ties=int(sum(abs(diff) <= 1e-8)),
                losses=int(sum(diff < -1e-8))))
            pairs.extend(dict(dataset=ds, selected_id=i, comparator=method,
                              dpa=float(a[i]), other=float(b[i])) for i in range(500))
    # Holm adjustment across the 25 two-sided score comparisons, not runtime tests.
    running = 0.0
    for rank, t in enumerate(sorted(tests, key=lambda r: r['nominal_p'])):
        running = max(running, min(1.0, (len(tests)-rank)*t['nominal_p']))
        t['holm_p'] = running
    report = dict(test='two-sided paired t-test of raw objectives; Holm adjustment across 25 comparisons',
        interpretation='Exploratory nominal values on outcome-conditioned cohorts. Neither selection nor possible graph overlap is corrected by Holm; not confirmatory population inference.',
        tests=tests)
    (PAPER / 'paired_statistics.json').write_text(json.dumps(report, indent=2) + '\n')
    with (PAPER / 'paired_scores.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(pairs[0]), lineterminator='\n')
        writer.writeheader(); writer.writerows(pairs)
    for ds in DATASETS:
        print(ds, [(r['comparator'], round(r['mean_difference'], 7), r['holm_p']) for r in tests if r['dataset']==ds])


if __name__ == '__main__':
    main()
