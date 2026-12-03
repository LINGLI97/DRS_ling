"""Read saved results; emit an apply_patch patch for reproducible paper summaries."""
import collections
import csv
import difflib
import hashlib
import io
import json
from pathlib import Path
import statistics

PAPER = Path('/mnt/workspace/ling/DRS_latex/figures/results')
RESUME = Path('/mnt/spark/ling/DRS_ling/ndrs-bench/cfd-injection-resume-20261113')
BASE = Path('/mnt/workspace/ling/DRS_ling/build/ndrs-bench/baselines-three-new-resource-20261105')
SCALE = Path('/mnt/workspace/ling_cpfs/DRS_ling/ndrs-bench')

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def emit(path, content):
    if path.exists():
        old = path.read_text()
        if old == content:
            return
        print('*** Update File: ' + str(path))
        for line in list(difflib.unified_diff(old.splitlines(), content.splitlines(), lineterm=''))[2:]:
            print('@@' if line.startswith('@@') else line)
    else:
        print('*** Add File: ' + str(path))
        print('\n'.join('+' + line for line in content.splitlines()))

records = []
sources = []
for batch, dataset in [('original', 'CFD_injected_hnsn_20261103'), ('seed20261105', 'CFD_injected_hnsn_seed20261105')]:
    source = RESUME / batch / 'results.jsonl'
    rows = [json.loads(line) for line in source.read_text().splitlines() if line.strip()]
    assert len(rows) == len({(r['method'], r['case_id']) for r in rows}) == 6036
    hashes = {}
    for r in rows:
        assert r['status'] == 'completed'
        hashes.setdefault(r['case_id'], r['graph_sha256'])
        assert hashes[r['case_id']] == r['graph_sha256']
        if r['method'] == 'MILP':
            assert r['optimality_proved'] and r['ndrs']['ndrs_feasible']
        records.append(dict(batch=batch, group=r['group'], method=r['method'],
            precision=r['middle']['precision'], recall=r['middle']['recall'],
            f1=r['middle']['f1'], exact=r['middle']['exact_match'],
            node_f1=r['nodes']['f1'], edge_f1=r['edges']['f1'],
            seconds=r['solve_seconds'], objective=r['ndrs']['ndrs_objective']))
    sources.append(dict(path=str(source), sha256=digest(source)))
    # Verify every additional baseline's saved terminal result and graph hash.
    for f in (BASE/'results').glob(dataset + '_*/result.json'):
        r = json.loads(f.read_text())
        if r['method'] not in ['BSP','WRP','RRP']:
            continue
        assert r['status'] == 'finished' and r['validation_passed']
        case = r['dataset'][len(dataset)+1:]
        graph = Path(r['input'])
        assert digest(graph) == hashes[case]
    # Audited summary includes induced-edge recovery not stored in result.json.
    summary = list(csv.DictReader((BASE/'injection_summary_final.csv').open()))
    for r in summary:
        if not r['cohort'].startswith(dataset+'/'):
            continue
        count = int(r['validated'])
        assert int(r['recovery_evaluated']) == int(r['edges_audited']) == count
        records.append(dict(batch=batch, group=r['cohort'].split('/')[1], method=r['method'], count=count,
            precision=float(r['mean_intermediary_precision']), recall=float(r['mean_intermediary_recall']),
            f1=float(r['mean_intermediary_f1']), exact=float(r['intermediary_exact_rate']),
            node_f1=float(r['mean_all_node_f1']), edge_f1=float(r['mean_edge_f1']),
            seconds=float(r['mean_solve_seconds']), objective=float(r['mean_objective'])))
sources.append(dict(path=str(BASE/'injection_summary_final.csv'),sha256=digest(BASE/'injection_summary_final.csv')))
groups = ['single_target','multi_target_fixed','multi_target_random','all']
methods = ['CGP-','WRP','RRP','FL','MILP','DPA','SLP','CGP','BSP']
summary=[]
for batch in ['original','seed20261105','pooled']:
    for group in groups:
        for method in methods:
            rr=[r for r in records if r['method']==method and (batch=='pooled' or r['batch']==batch) and (group=='all' or r['group']==group)]
            n=sum(r.get('count',1) for r in rr)
            expected={'single_target':110,'multi_target_fixed':396,'multi_target_random':500,'all':1006}[group]*(2 if batch=='pooled' else 1)
            assert n==expected,(batch,group,method,n)
            row=dict(batch=batch,group=group,method=method,count=n)
            for key in ['precision','recall','f1','exact','node_f1','edge_f1','seconds','objective']:
                row[key]=sum(r[key]*r.get('count',1) for r in rr)/n
            summary.append(row)

scale_path=PAPER/'scalability_merged.csv'
scale=list(csv.DictReader(scale_path.open()))
audit=[]
for row in scale:
    if row['method']!='MILP':continue
    dim=row['dimension'];point=['nodes','edges','layers','threads'].index(dim)
    batch='scalability-small-threads-newlicense-20261015' if dim=='threads' else 'scalability-small-single-20261015'
    values={'nodes':['200000','400000','600000','800000','1000000'], 'edges':['1000000','2000000','4000000','6000000','8000000'], 'layers':['2','3','4','6','8'], 'threads':['1','2','4','8','16']}[dim]
    key=f'{dim}_point{values.index(row["parameter"]):02d}_r0_MILP_p{row["threads"]}'
    source=SCALE/batch/'results'/key/'result.json'
    result=json.loads(source.read_text());log=source.with_name('run.log').read_text()
    if result['timed_out']:
        terminal='wall_timeout';assert result['wall_seconds']>=43200
    elif result.get('solver_status')==17:
        terminal='memory_limit';assert 'Memory limit reached' in log
    elif result.get('solver_status')==9:
        terminal='solver_time_limit';assert 'Time limit reached' in log
    else:raise AssertionError(result['status'])
    assert not result['validation_passed'] and not result['optimality_proved']
    row.update(status=terminal,result_key=key,source_batch=str(SCALE/batch),
        time_limit_reached=str(terminal in ['wall_timeout','solver_time_limit']),wall_budget_seconds='43200',
        solve_seconds='',objective='',validated='False')
    audit.append(dict(dimension=dim,parameter=row['parameter'],threads=row['threads'],status=terminal,
        raw_status=result['status'],solver_status=result.get('solver_status'),wall_seconds=result['wall_seconds'],
        measured_query_seconds=result.get('query_seconds'),validated=False,source=str(source),sha256=digest(source),
        log_sha256=digest(source.with_name('run.log'))))

print('*** Begin Patch')
emit(PAPER/'cfd_injection_summary.json',json.dumps(dict(date='2026-11-15',sources=sources,
    total_runs=18108,milp_proven=2012,metrics='Per-case macro means; exact = intermediary-set equality; BSP archived, excluded from main table.',rows=summary),indent=2)+'\n')
out=io.StringIO();w=csv.DictWriter(out,fieldnames=list(summary[0]));w.writeheader();w.writerows(summary)
emit(PAPER/'cfd_injection_summary.csv',out.getvalue())
out=io.StringIO();w=csv.DictWriter(out,fieldnames=list(scale[0]));w.writeheader();w.writerows(scale)
emit(scale_path,out.getvalue())
emit(PAPER/'scalability_milp_terminal_audit.json',json.dumps(dict(date='2026-11-15',
    counts=dict(collections.Counter(r['status'] for r in audit)),missing=0,rows=audit,
    rerun_decision='No missing cases. Retain resource-limit outcomes; do not rerun unchanged configurations. Memory-limit edge points (2M,4M) require a changed solver/resource protocol if revisited.'),indent=2)+'\n')
print('*** End Patch')
