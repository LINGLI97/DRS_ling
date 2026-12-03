"""Read-only DLC poll plus locally persisted progress; never restart jobs."""
import argparse
import csv
import errno
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import statistics
import subprocess
import time
from fullgraph_12h import save
from simple_baselines_dlc import CLI, REGION, ENDPOINT

def read_json(path):
    # NAS readers can retain a stale handle across the worker's atomic rename.
    for attempt in range(4):
        try:
            return json.loads(path.read_text())
        except OSError as error:
            if error.errno not in (errno.ESTALE,errno.ENOENT) or attempt==3:
                raise
            time.sleep(0.1*(attempt+1))

def poll(batch):
    jobs=[]
    for path in sorted(batch.glob('*.job.json')):
        jid=json.loads(path.read_text())['JobId']
        p=subprocess.run([CLI,'pai-dlc','GetJob','--region',REGION,'--endpoint',ENDPOINT,
                          '--JobId',jid],capture_output=True,text=True,timeout=60)
        if p.returncode:
            jobs.append(dict(dataset=path.name.removesuffix('.job.json'),job_id=jid,
                             status='observation_failed',returncode=p.returncode))
            continue
        d=json.loads(p.stdout)
        jobs.append(dict(dataset=path.name.removesuffix('.job.json'),job_id=jid,
            status=d['Status'],reason=d.get('ReasonMessage'),
            pods=[dict(status=x.get('Status'),substatus=x.get('SubStatus'),
                       detail=x.get('StatusDetail')) for x in d.get('Pods') or []]))
    manifest=json.loads((batch/'manifest.json').read_text())
    counts=Counter(); groups=defaultdict(list); inflight=[]; injection_counts=Counter()
    for case in manifest['cases']:
        folder=batch/'results'/case['key']; result=folder/'result.json'
        if not result.exists():
            counts['started_no_result' if (folder/'started.json').exists() else 'not_started']+=1
            if case.get('labels'): injection_counts['pending']+=1
            if (folder/'started.json').exists(): inflight.append(case['key'])
            continue
        try:
            d=read_json(result)
        except OSError:
            counts['result_read_error']+=1
            inflight.append(case['key']+': observation_read_error')
            continue
        counts[d['status']]+=1
        if (folder/'edge_recovery.json').exists():
            try:
                d['edge_audit']=read_json(folder/'edge_recovery.json')
            except OSError:
                counts['edge_audit_read_error']+=1
        if case.get('labels'): injection_counts[d['status']]+=1
        if d.get('validation_passed'):
            cohort=str(Path(case['labels']).parents[2].name)+'/'+Path(case['labels']).parents[1].name if case.get('labels') else 'full_'+case['group']
            if case.get('family')=='selected_subgraphs':
                cohort='selected/'+case['source_dataset']
            elif case.get('family')=='scalability':
                cohort='scalability/'+case['dataset']+'/p'+str(case['threads'])
            groups[cohort,case['method']].append(d)
    summary=[]
    for (cohort,method),rows in sorted(groups.items()):
        times=[r['query_seconds'] for r in rows if r.get('query_seconds') is not None]
        objectives=[r['recomputed_objective'] for r in rows if r.get('recomputed_objective') is not None]
        f1=[r['recovery']['intermediaries']['f1'] for r in rows if r.get('recovery')]
        precision=[r['recovery']['intermediaries']['precision'] for r in rows if r.get('recovery')]
        recall=[r['recovery']['intermediaries']['recall'] for r in rows if r.get('recovery')]
        exact=sum(r.get('recovery',{}).get('intermediaries',{}).get('exact',False) for r in rows)
        node_f1=[r['recovery']['nodes']['f1'] for r in rows if r.get('recovery')]
        edge_f1=[r['edge_audit']['edges']['f1'] for r in rows if r.get('edge_audit')]
        full_exact=sum(r['edge_audit']['full_pattern_exact'] for r in rows if r.get('edge_audit'))
        summary.append(dict(cohort=cohort,method=method,validated=len(rows),
            mean_solve_seconds=statistics.mean(times) if times else None,
            mean_objective=statistics.mean(objectives) if objectives else None,
            recovery_evaluated=len(f1),mean_intermediary_f1=statistics.mean(f1) if f1 else None,
            mean_intermediary_precision=statistics.mean(precision) if precision else None,
            mean_intermediary_recall=statistics.mean(recall) if recall else None,
            intermediary_exact_count=exact,intermediary_exact_rate=exact/len(f1) if f1 else None,
            mean_all_node_f1=statistics.mean(node_f1) if node_f1 else None,
            edges_audited=len(edge_f1),mean_edge_f1=statistics.mean(edge_f1) if edge_f1 else None,
            full_pattern_exact_count=full_exact,full_pattern_exact_rate=full_exact/len(edge_f1) if edge_f1 else None))
    report=dict(utc=datetime.now(timezone.utc).isoformat(),jobs=jobs,counts=dict(counts),
                injection_counts=dict(injection_counts),started_without_result=inflight,summary=summary,deferred=manifest.get('deferred',[]))
    save(batch/'monitor_latest.json',report)
    if summary:
        path=batch/'summary_partial.csv'
        temporary=path.with_suffix('.csv.tmp')
        with temporary.open('w',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(summary[0]))
            writer.writeheader();writer.writerows(summary)
        temporary.replace(path)
    print(json.dumps(dict(utc=report['utc'],jobs=jobs,counts=dict(counts),injection_counts=dict(injection_counts),inflight=inflight),ensure_ascii=False),flush=True)
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--batch',type=Path,required=True)
    a=p.parse_args();poll(a.batch.resolve())
