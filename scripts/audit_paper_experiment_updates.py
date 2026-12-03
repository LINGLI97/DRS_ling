"""Compare paper baseline tables with completed experiment summaries (read-only inputs)."""
import collections
import csv
import json
import math
from pathlib import Path

ROOT = Path('/mnt/workspace/ling/DRS_ling')
PAPER = Path('/mnt/workspace/ling/DRS_latex/figures/results')
FULL = ROOT / 'build/ndrs-bench/baselines-three-new-resource-20261105'
RECOVERY = Path('/mnt/spark/ling/DRS_ling/ndrs-bench/baselines-recovery-20261106')


def rows(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def same(a, b):
    assert math.isclose(float(a), float(b), rel_tol=1e-10, abs_tol=1e-12), (a, b)


audit = {'date': '2026-11-15', 'fullgraph_baselines_matched': 0,
         'old_smallgraph_baselines_matched': 0, 'scalability_baseline_points_matched': 0}
for r in rows(PAPER / 'fullgraph_merged.csv'):
    if r['method'] in ['WRP', 'RRP', 'BSP']:
        source = json.loads((FULL / 'results' / r['key'] / 'result.json').read_text())
        assert source['validation_passed']
        same(r['query_seconds'], source['query_seconds'])
        same(r['recomputed_objective'], source['recomputed_objective'])
        audit['fullgraph_baselines_matched'] += 1

summaries = {(r['cohort'], r['method']): r for r in rows(RECOVERY / 'summary_partial.csv')}
for r in rows(PAPER / 'subgraphs_merged.csv'):
    if r['method'] in ['WRP', 'RRP', 'BSP'] and r['dataset'] != 'Wikipedia_Clickstream':
        s = summaries['selected/' + r['dataset'], r['method']]
        same(r['mean_objective'], s['mean_objective'])
        same(r['mean_query_seconds'], s['mean_solve_seconds'])
        assert int(s['validated']) == 500
        audit['old_smallgraph_baselines_matched'] += 1

scale = rows(PAPER / 'scalability_merged.csv')
for r in scale:
    if r['method'] in ['WRP', 'RRP', 'BSP']:
        s = summaries[f"scalability/{r['graph']}/p{r['threads']}", r['method']]
        same(r['solve_seconds'], s['mean_solve_seconds'])
        same(r['objective'], s['mean_objective'])
        audit['scalability_baseline_points_matched'] += 1
audit['scalability_milp_snapshot_statuses'] = dict(collections.Counter(r['status'] for r in scale if r['method'] == 'MILP'))
audit['scalability_milp_terminal_audit'] = json.loads((PAPER / 'scalability_milp_terminal_audit.json').read_text())
audit['scalability_milp_limitation'] = 'All 20 terminal records recovered from /mnt/workspace/ling_cpfs; no pending records remain. Resource-limit results are not successful solve times.'
audit['cfd_injections_incorporated'] = {}
for name in ['original', 'seed20261105']:
    path = Path('/mnt/spark/ling/DRS_ling/ndrs-bench/cfd-injection-resume-20261113') / name / 'results.jsonl'
    records = [json.loads(line) for line in path.open() if line.strip()]
    keyed = {(r['case_id'], r['method']): r for r in records}
    assert len(keyed) == len(records)
    audit['cfd_injections_incorporated'][name] = dict(collections.Counter(r['method'] for r in records if r['status'] == 'completed'))
audit['cfd_baseline_completion'] = json.loads((FULL / 'injection_completion_audit.json').read_text())
audit['bsp_ablation'] = 'Patents only: full graph and 500 selected subgraphs. Complete; no Wikipedia BSP rerun required.'
audit['remaining'] = ['Unconditioned small-subgraph evaluation remains a paper TODO.',
                      'Same-machine CGP edge/layer timings remain a paper TODO.',
                      'No unchanged CFD injection or scalability MILP reruns required.']
# Preserve the old completion audit as historical evidence, but disambiguate its
# now-stale broader baseline-plan fields.
audit['cfd_baseline_completion']['historical_plan_note'] = 'remaining/overall_plan_complete refer to the earlier plan snapshot; current main baseline results are incorporated.'
import difflib
path = PAPER / 'experiment_update_audit.json'
content = json.dumps(audit, indent=2) + '\n'
print('*** Begin Patch\n*** Update File: ' + str(path))
for line in list(difflib.unified_diff(path.read_text().splitlines(),content.splitlines(),lineterm=''))[2:]:
    print('@@' if line.startswith('@@') else line)
print('*** End Patch')
