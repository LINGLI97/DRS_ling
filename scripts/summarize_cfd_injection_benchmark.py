"""Summarize saved recovery results without counting pending cases as failures."""
import argparse
from collections import Counter
import csv
import json
import math
from pathlib import Path
import statistics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    root = args.directory.resolve()
    protocol = json.loads((root/'protocol.json').read_text())
    with (Path(protocol['dataset'])/'index.csv').open() as f:
        cases = list(csv.DictReader(f))
    # Per-result files are authoritative, including a result written just
    # before the runner could append to its JSONL progress stream.
    results = [json.loads(p.read_text()) for p in (root/'results').glob('*/*/result.json')]
    oracle_path = root/'structural_oracle.json'
    oracle = json.loads(oracle_path.read_text())['oracle'] if oracle_path.exists() else {}
    rows = []
    for group in ['all', 'single_target', 'multi_target_fixed', 'multi_target_random']:
        expected = sum(group == 'all' or c['group'] == group for c in cases)
        for method in protocol['methods']:
            observed = [r for r in results if r['method'] == method and
                        (group == 'all' or r['group'] == group)]
            complete = [r for r in observed if r['status'] == 'completed']
            counts = Counter(r['status'] for r in observed)
            row = dict(group=group, method=method, expected=expected, observed=len(observed),
                       completed=len(complete), failed=counts['failed'], timeouts=counts['timeout'],
                       pending=expected-len(observed), final=len(observed)==expected)
            row['ndrs_infeasible_outputs'] = sum(not r['ndrs']['ndrs_feasible'] for r in complete)
            row['flowscope_native_score_mismatches'] = sum(r.get('native_score_matches') is False for r in complete)
            row['milp_optimality_proved'] = sum(r.get('optimality_proved') is True for r in complete)
            comparable = [r for r in complete if r['ndrs']['ndrs_feasible'] and r['case_id'] in oracle]
            row['structural_oracle_checked'] = len(comparable)
            row['structural_optimum_reached'] = sum(math.isclose(
                r['ndrs']['ndrs_objective'], oracle[r['case_id']]['full_graph_optimum'],
                rel_tol=1e-7, abs_tol=1e-10) for r in comparable)
            row['structural_upper_bound_violations'] = sum(
                r['ndrs']['ndrs_objective'] > oracle[r['case_id']]['full_graph_optimum'] +
                max(1e-10, abs(oracle[r['case_id']]['full_graph_optimum'])*1e-7) for r in comparable)
            for unit in ['middle','nodes','edges']:
                for key in ['precision','recall','f1','exact_match']:
                    total = sum(r[unit][key] for r in complete)
                    row[f'{unit}_{key}_completed_mean'] = total/len(complete) if complete else None
                    row[f'{unit}_{key}_processed_mean_failures_zero'] = total/len(observed) if observed else None
                    row[f'{unit}_{key}_final_mean'] = total/expected if row['final'] else None
            times = [r['solve_seconds'] for r in complete if r['solve_seconds'] is not None]
            row['mean_solve_seconds'] = statistics.mean(times) if times else None
            row['solve_time_available'] = len(times)
            rows.append(row)
    paired = []
    lookup = {(r['case_id'],r['method']):r for r in results}
    for method in protocol['methods']:
        if method == 'FL':
            continue
        pairs = [(lookup.get((c['case_id'],method)), lookup.get((c['case_id'],'FL'))) for c in cases]
        pairs = [(a,b) for a,b in pairs if a and b and a['status']==b['status']=='completed']
        delta = [a['middle']['f1']-b['middle']['f1'] for a,b in pairs]
        paired.append(dict(method=method, paired_completed_cases=len(pairs),
                           middle_f1_mean_difference_vs_FL=statistics.mean(delta) if delta else None,
                           wins=sum(d>1e-12 for d in delta), ties=sum(abs(d)<=1e-12 for d in delta),
                           losses=sum(d < -1e-12 for d in delta)))
    report = dict(results=len(results), expected_runs=len(cases)*len(protocol['methods']),
                  rows=rows, paired=paired,
                  caution='Interim means use only the stated observed cases; no overall superiority claim until all fixed cases and failures are accounted for.')
    tmp = root/'summary.json.tmp'
    tmp.write_text(json.dumps(report,indent=2)+'\n')
    tmp.replace(root/'summary.json')
    with (root/'summary.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps(dict(results=report['results'], expected=report['expected_runs'],paired=paired),indent=2))


if __name__=='__main__':
    main()
