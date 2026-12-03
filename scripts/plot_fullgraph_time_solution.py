"""Latest-attempt full-graph timing/solution snapshot, with explicit failure reasons."""
import csv
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap, LogNorm
import numpy as np

from submit_ndrs_dlc import CLI, REGION

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT/'build/ndrs-bench'
BATCHES = ['fullgraph12h-20261009-040510', 'oom1600-20261009-083832',
           'snpfix-20261009-112221', 'snpfix-20261010-014825',
           'wiki-milp1600-20261010-015003', 'slpcheckpoints-20261010-032703',
           'slpcheckpoints-20261010-034124']
DATASETS = ['CFD', 'AML', 'Patents', 'Wikipedia_Clickstream', 'XBlock-ETH']
COLS = [('MILP', 'parallel')]+[(m,v) for m in ['DPA','SNP','SLP','CGP'] for v in ['serial','parallel']]
LABELS = [m+('-16' if v == 'parallel' else '-1') for m,v in COLS]


def job_status(job_id):
    try:
        proc = subprocess.run([CLI,'pai-dlc','GetJob','--region',REGION,'--JobId',job_id],
                              capture_output=True,text=True,timeout=30)
        return job_id, json.loads(proc.stdout).get('Status','query_error') if proc.returncode == 0 else 'query_error'
    except (subprocess.TimeoutExpired, json.JSONDecodeError):
        return job_id, 'query_error'


def reason(row):
    if row.get('validation_passed'):
        return 'Validated; optimality proved' if row.get('optimality_proved') else 'Validated feasible solution; optimality not proved'
    if row['status'] == 'wall_timeout': return 'Reached 12-hour wall limit; no validated completed timing'
    if row.get('solver_status') == 17: return 'Gurobi memory limit (status 17); no validated nonempty solution'
    if row['status'] == 'invalid_or_no_solution': return 'Output failed independent feasibility/objective/nonempty validation'
    if row['status'] == 'process_error': return 'Process failed, return code '+str(row.get('returncode'))
    if row.get('dependency_pending'): return 'Waiting for XBlock MILP to finish before opening a WLS session'
    if row.get('started'): return 'Algorithm started; final result/validation not yet available'
    if row.get('dlc_status') in ('Failed','Stopped','Cancelled','Succeeded'):
        return 'DLC terminal but no final result file; inspect worker logs'
    return 'DLC '+str(row.get('dlc_status','unknown'))+'; algorithm has not started'


def main():
    stamp = datetime.now(timezone.utc)
    out = BASE/('visualizations_time_solution_'+stamp.strftime('%Y%m%d-%H%M%S'))
    out.mkdir(parents=True)
    latest, history, jobs = {}, {}, {}
    for batch in BATCHES:
        path = BASE/batch
        manifest = json.loads((path/'manifest.json').read_text())
        for job in json.loads((path/'jobs.json').read_text()):
            for key in job.get('keys',[job['key']]): jobs[(batch,key)] = job['job_id']
        for case in manifest['cases']:
            if case['dataset'] not in DATASETS: continue
            key = case['key']; result_path = path/'results'/key/'result.json'
            row = dict(case, batch=batch, status='pending', validation_passed=False,
                       memory_gib=manifest['datasets'][case['dataset']]['memory_gib'])
            if result_path.exists():
                row.update(json.loads(result_path.read_text()))
                row['source'] = str(result_path)
            row['started'] = (path/'results'/key/'started.json').exists()
            row['job_id'] = jobs.get((batch,key))
            row['dependency_pending'] = bool(manifest.get('wait_for_result') and not Path(manifest['wait_for_result']).exists())
            history.setdefault(key,[]).append(row.copy())
            latest[key] = row
    ids = sorted({r['job_id'] for r in latest.values() if r['job_id']})
    with ThreadPoolExecutor(max_workers=4) as pool: states = dict(pool.map(job_status, ids))
    rows = [latest[f'{d}_{m}_{v}'] for d in DATASETS for m,v in COLS]
    for row in rows:
        row['dlc_status'] = states.get(row['job_id'],'unknown')
        row['reason'] = reason(row)
        old = history[row['key']][:-1]
        row['previous_status'] = old[-1]['status'] if old else None
        row['previous_reason'] = reason(old[-1]) if old else None
    fields = ['key','dataset','method','variant','threads','batch','job_id','dlc_status',
              'status','reason','previous_status','previous_reason','validation_passed',
              'build_seconds','query_seconds','wall_seconds','recomputed_objective',
              'reported_objective','selected_nodes','neighbor_nodes','optimality_proved',
              'solver_status','peak_rss_bytes','memory_gib','binary_sha256','source']
    with (out/'results.csv').open('w') as f:
        writer=csv.DictWriter(f,fields,extrasaction='ignore');writer.writeheader();writer.writerows(rows)
    (out/'snapshot.json').write_text(json.dumps(dict(at_utc=stamp.isoformat(),latest=rows,history=history),indent=2))
    plt.rcParams.update({'font.size':10,'savefig.dpi':180})
    fig, axes = plt.subplots(3,1,figsize=(17,13),layout='constrained')
    for ax,field,title in [(axes[0],'query_seconds','Query / solve time (seconds, logarithmic color scale)'),
                           (axes[1],'recomputed_objective','Solution objective (independently recomputed; higher is better within each dataset)')]:
        vals=np.full((5,9),np.nan)
        for i,row in enumerate(rows):
            if row.get('validation_passed') and row.get(field) is not None: vals[i//9,i%9]=row[field]
        cmap=plt.get_cmap('YlGnBu').copy();cmap.set_bad('#eceff3')
        im=ax.imshow(vals,cmap=cmap,norm=LogNorm(),aspect='auto')
        for i,row in enumerate(rows):
            v=vals[i//9,i%9]
            text='—' if not np.isfinite(v) else (f'{v:,.2f}' if field=='query_seconds' else f'{v:.6g}')
            ax.text(i%9,i//9,text,ha='center',va='center',fontsize=10,
                    color='white' if np.isfinite(v) and im.norm(v)>.65 else '#172735')
        ax.set_title(title+' | latest attempt, validated results only')
        fig.colorbar(im,ax=ax,pad=.01,shrink=.85)
    colors=['#b9dfc7','#f6d28d','#b9d8ee','#d8c5ea','#efa9a5']
    tags=[]; codes=[]
    for row in rows:
        if row.get('validation_passed'): tag,code='OK',0
        elif row['status']=='wall_timeout': tag,code='12h TIMEOUT',1
        elif row['status']!='pending': tag,code='INVALID / ERROR',4
        elif row.get('dependency_pending'): tag,code='WAIT XBlock',3
        elif row['dlc_status'] in ('Failed','Stopped','Cancelled','Succeeded'): tag,code='NO RESULT',4
        elif row['started']: tag,code='RUNNING',2
        else: tag,code=row['dlc_status'].upper(),3
        tags.append(tag);codes.append(code)
    axes[2].imshow(np.array(codes).reshape(5,9),cmap=ListedColormap(colors),vmin=-.5,vmax=4.5,aspect='auto')
    for i,tag in enumerate(tags): axes[2].text(i%9,i//9,tag,ha='center',va='center',fontsize=9)
    axes[2].set_title('Latest-attempt status / reason | pending retries replace old-version results, never shown as zero')
    for ax in axes:
        ax.set_xticks(range(9),LABELS)
        ax.set_yticks(range(5),['CFD','AML','Patents','Wikipedia','XBlock-ETH'])
    fig.suptitle('NDRS full graphs: time, solution and completion status\n'
                 +stamp.strftime('%Y-%m-%d %H:%M UTC')+' | DBLP excluded | -1: serial, -16: parallel | single run per configuration',fontsize=15)
    fig.savefig(out/'time_solution_status.png');fig.savefig(out/'time_solution_status.pdf');plt.close(fig)
    # Keep build times separately: do not conflate graph loading with solve time.
    fig,ax=plt.subplots(figsize=(17,4.7),layout='constrained')
    vals=np.array([r.get('build_seconds',np.nan) if r.get('validation_passed') else np.nan for r in rows],dtype=float).reshape(5,9)
    cmap=plt.get_cmap('YlGnBu').copy();cmap.set_bad('#eceff3')
    im=ax.imshow(vals,cmap=cmap,norm=LogNorm(),aspect='auto')
    for y in range(5):
        for x in range(9):
            v=vals[y,x];ax.text(x,y,'—' if not np.isfinite(v) else f'{v:.4f}',ha='center',va='center',
               color='white' if np.isfinite(v) and im.norm(v)>.65 else '#172735')
    ax.set_xticks(range(9),LABELS);ax.set_yticks(range(5),['CFD','AML','Patents','Wikipedia','XBlock-ETH'])
    ax.set_title('Input loading and initial graph construction (seconds) | latest validated attempts only')
    fig.colorbar(im,ax=ax,shrink=.85);fig.savefig(out/'build_time.png');fig.savefig(out/'build_time.pdf');plt.close(fig)
    print(json.dumps(dict(output=str(out),statuses=dict(Counter(tags)),
        completed=[dict(key=r['key'],seconds=r.get('query_seconds'),objective=r.get('recomputed_objective')) for r in rows if r.get('validation_passed')]),indent=2))


if __name__=='__main__': main()
