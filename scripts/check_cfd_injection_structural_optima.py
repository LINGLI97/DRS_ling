"""Analytic NDRS oracle for the verified disjoint HNSN injection patterns.

This is an extra correctness check, not a replacement for the queued MILP runs.
In a background star, any feasible selection containing the center pays for
all leaves and the center in its neighborhood. In a single-target injection,
the selected shared source/target expose every intermediary, so selecting all
positive intermediaries is optimal. A multi-target injection is itself a star.
Neighborhoods of disconnected components are disjoint; unions have density
equal to a denominator-weighted average of component densities.
"""
import argparse
from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run',type=Path)
    args=parser.parse_args()
    root=args.run.resolve()
    run_protocol=json.loads((root/'protocol.json').read_text())
    dataset=Path(run_protocol['dataset'])
    protocol=json.loads((dataset/'protocol.json').read_text())
    background=Path(protocol['background'])/'graph_ndrs_local.txt'
    assert sha(background)==protocol['background_graph_sha256']
    with background.open() as f:
        assert int(next(f))==-1 and int(next(f))==3
        sizes=[int(next(f)) for _ in range(3)];m=int(next(f))
        weights=[[float(next(f)) for _ in range(n)] for n in sizes]
        edges=[tuple(map(int,line.split())) for line in f if line.strip()]
    assert len(edges)==m==len(set(edges))
    assert all(w==0 for l in [0,2] for w in weights[l])
    assert all(math.isfinite(w) and w>=0 for w in weights[1])
    din=Counter();dout=Counter();source_degree=Counter();target_degree=Counter()
    for l,u,v in edges:
        if l==0:din[v]+=1;source_degree[u]+=1
        else:
            assert l==1
            dout[u]+=1;target_degree[v]+=1
    assert len(source_degree)==sizes[0] and len(target_degree)==sizes[2]
    assert all(n==1 for n in source_degree.values()) and all(n==1 for n in target_degree.values())
    assert len(din)==len(dout)==sizes[1]
    background_optimum=max(w/(din[v]+dout[v]+1) for v,w in enumerate(weights[1]))
    with (dataset/'index.csv').open() as f:cases=list(csv.DictReader(f))
    oracle={}
    for case in cases:
        folder=dataset/case['path'];meta=json.loads((folder/'manifest.json').read_text())
        assert sha(folder/'graph_ndrs_local.txt')==meta['graph_sha256']==case['graph_sha256']
        u,k,w=meta['pattern_sizes']
        assert (u==w==1) or k==1
        assert all(x>0 for x in meta['middle_weights'])
        pattern_optimum=math.fsum(meta['middle_weights'])/(u+k+w)
        oracle[case['case_id']]=dict(pattern_optimum=pattern_optimum,
            full_graph_optimum=max(pattern_optimum,background_optimum),
            pattern_strictly_better_than_background=pattern_optimum>background_optimum,
            graph_sha256=meta['graph_sha256'])
    checked=[];violations=[]
    for file in (root/'results').glob('*/*/result.json'):
        result=json.loads(file.read_text())
        if result['status']!='completed' or not result['ndrs']['ndrs_feasible']:continue
        value=result['ndrs']['ndrs_objective'];opt=oracle[result['case_id']]['full_graph_optimum']
        row=dict(case_id=result['case_id'],method=result['method'],objective=value,
                 optimum=opt,relative_objective=value/opt,
                 reaches_optimum=math.isclose(value,opt,rel_tol=1e-7,abs_tol=1e-10))
        checked.append(row)
        if value>opt+max(1e-10,abs(opt)*1e-7):violations.append(row)
    report=dict(background_optimum=background_optimum,cases=len(oracle),
        pattern_strictly_better_cases=sum(r['pattern_strictly_better_than_background'] for r in oracle.values()),
        oracle=oracle,checked_results=checked,upper_bound_violations=violations,
        scope='Specific verified disconnected stars/shared-endpoint patterns only; not a general NDRS solver. MILP still queued.',
        proof=__doc__,source_sha256=sha(Path(__file__)))
    tmp=root/'structural_oracle.json.tmp';tmp.write_text(json.dumps(report,indent=2)+'\n')
    tmp.replace(root/'structural_oracle.json')
    print(json.dumps({k:report[k] for k in ['background_optimum','cases','pattern_strictly_better_cases','upper_bound_violations']},indent=2))
    for method in run_protocol['methods']:
        rows=[r for r in checked if r['method']==method]
        print(method,'checked',len(rows),'optimal',sum(r['reaches_optimum'] for r in rows))
    assert not violations


if __name__=='__main__':main()
