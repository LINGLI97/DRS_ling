"""Independently check saved selections, recovery counts, and NDRS scores."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory',type=Path)
    args=p.parse_args()
    root=args.directory.resolve()
    protocol=json.loads((root/'protocol.json').read_text())
    dataset=Path(protocol['dataset'])
    with (dataset/'index.csv').open() as f:
        cases={r['case_id']:r for r in csv.DictReader(f)}
    errors=[]; completed=0; terminal=0; anomalies=[]
    for result in sorted((root/'results').glob('*/*/result.json')):
        r=json.loads(result.read_text());terminal+=1
        if r['status']!='completed':
            continue
        try:
            case=dataset/cases[r['case_id']]['path']
            graph=case/'graph_ndrs_local.txt'
            assert hashlib.sha256(graph.read_bytes()).hexdigest()==r['graph_sha256']
            s=set(map(tuple,r['selected']))
            assert len(s)==len(r['selected'])
            with graph.open() as f:
                assert int(next(f))==-1 and int(next(f))==3
                sizes=[int(next(f)) for _ in range(3)];m=int(next(f))
                weights=[[float(next(f)) for _ in range(n)] for n in sizes]
                edges=[tuple(map(int,line.split())) for line in f if line.strip()]
            assert len(edges)==m
            assert all(0<=l<3 and 0<=v<sizes[l] for l,v in s)
            neighbors=set();chosen_edges=set();has_prev=set();has_next=set()
            for l,u,v in edges:
                a,b=(l,u),(l+1,v)
                if a in s:neighbors.add(b)
                if b in s:neighbors.add(a)
                if a in s and b in s:
                    chosen_edges.add((l,u,v));has_next.add(a);has_prev.add(b)
            feasible=bool(s) and all((l==0 or (l,v) in has_prev) and
                                    (l==2 or (l,v) in has_next) for l,v in s)
            assert feasible==r['ndrs']['ndrs_feasible']
            score=math.fsum(weights[l][v] for l,v in s)/len(neighbors) if neighbors else None
            assert score is None and r['ndrs']['ndrs_objective'] is None or math.isclose(
                score,r['ndrs']['ndrs_objective'],rel_tol=1e-12,abs_tol=1e-12)
            assert len(neighbors)==r['ndrs']['neighborhood_nodes']
            labels=json.loads((case/'labels.json').read_text())
            sets={'middle':({v for l,v in s if l==1},{v for l,v in labels['intermediary_nodes']}),
                  'nodes':(s,set(map(tuple,labels['injected_nodes']))),
                  'edges':(chosen_edges,set(map(tuple,labels['injected_edges'])))}
            for unit,(pred,truth) in sets.items():
                tp=len(pred&truth)
                precision=tp/len(pred) if pred else 0
                recall=tp/len(truth)
                # Direct set-cardinality formula, independent of runner F1 formula.
                f1=2*tp/(len(pred)+len(truth))
                expected=dict(predicted=len(pred),truth=len(truth),tp=tp,precision=precision,
                              recall=recall,f1=f1,exact_match=pred==truth)
                for key,value in expected.items():
                    assert math.isclose(value,r[unit][key],rel_tol=1e-12,abs_tol=1e-12),(unit,key)
            if r['method']=='FL' and not r['native_score_matches']:
                anomalies.append(dict(case_id=r['case_id'],reported=r['native_score'],
                                      recomputed=r['native_recomputed']))
            completed+=1
        except Exception as exc:
            errors.append(dict(path=str(result),error=repr(exc)))
    report=dict(passed=not errors,results_seen=terminal,completed_selections_audited=completed,
                expected_runs=len(cases)*len(protocol['methods']),errors=errors,
                flowscope_native_score_anomalies=anomalies,
                scope='Saved completed results at audit time; does not certify unfinished runs or baseline algorithm correctness.',
                baseline_diagnostic='Upstream greedy.py reuses new_mid_value for both residual flow and penalized priority during endpoint removal; original code retained. Native-score anomalies are not used to compute recovery metrics.',
                audit_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    tmp=root/'result_audit.json.tmp';tmp.write_text(json.dumps(report,indent=2)+'\n')
    tmp.replace(root/'result_audit.json')
    print(json.dumps({k:v for k,v in report.items() if k!='flowscope_native_score_anomalies'},indent=2))
    print('FlowScope native-score anomalies:',len(anomalies))
    if errors:raise SystemExit(1)


if __name__=='__main__':main()
