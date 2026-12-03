"""Exact subset analysis inside single-target HNSN patterns, not full CFD.

With shared source/target and equal inflow I per intermediary, a selected
intermediary contributes I*((1+alpha)*w-alpha) to the FlowScope numerator.
For a fixed selected count q, the q largest contributions maximize it. Check
every q=1..k. NDRS instead pays a fixed full neighborhood k+2 once the two
endpoints are selected, so every positive-weight intermediary improves it.
This diagnosis does not claim full-background FlowScope optimality.
"""
import argparse
import csv
import json
import math
from pathlib import Path


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run',type=Path)
    args=parser.parse_args();root=args.run.resolve()
    protocol=json.loads((root/'protocol.json').read_text())
    data=Path(protocol['dataset']);alpha=protocol['alpha'];rows=[]
    with (data/'index.csv').open() as f:cases=list(csv.DictReader(f))
    for case in cases:
        if case['group']!='single_target':continue
        folder=data/case['path'];m=json.loads((folder/'manifest.json').read_text())
        labels=json.loads((folder/'labels.json').read_text())
        assert m['pattern_sizes'][0]==m['pattern_sizes'][2]==1
        weights=m['middle_weights'];k=len(weights);amount=m['total_inflow_per_intermediary']
        contributions=sorted([amount*((1+alpha)*w-alpha) for w in weights],reverse=True)
        candidates=[(math.fsum(contributions[:q])/(q+2),q) for q in range(1,k+1)]
        best=max(score for score,_ in candidates)
        best_counts=[q for score,q in candidates if math.isclose(score,best,rel_tol=1e-12,abs_tol=1e-9)]
        row=dict(case_id=case['case_id'],injected_intermediaries=k,
                 full_pattern_flowscope_score=candidates[-1][0],
                 within_pattern_optimal_flowscope_score=best,
                 within_pattern_optimal_intermediary_counts=best_counts,
                 all_flowscope_optima_omit_some_intermediaries=max(best_counts)<k,
                 ndrs_optimal_intermediary_count=k,
                 ndrs_pattern_optimum=math.fsum(weights)/(k+2))
        file=root/'results'/case['case_id']/'FL/result.json'
        if file.exists():
            result=json.loads(file.read_text())
            if result['status']=='completed':
                selection=set(map(tuple,result['selected']))
                pattern=set(map(tuple,labels['injected_nodes']))
                endpoints={n for n in pattern if n[0]!=1}
                inside=selection<=pattern and endpoints<=selection
                row['observed_FL_selection_inside_pattern_with_both_endpoints']=inside
                row['observed_FL_middle_recall']=result['middle']['recall']
                row['observed_FL_is_within_pattern_objective_optimum']=inside and math.isclose(
                    result['native_recomputed'],best,rel_tol=1e-9,abs_tol=1e-6)
        rows.append(row)
    report=dict(alpha=alpha,scope='Exact comparison of feasible subsets within each injected single-target component; not a full-CFD FlowScope optimum.',
                derivation=__doc__,single_target_patterns=len(rows),
                patterns_whose_every_FL_objective_optimum_omits_nodes=sum(r['all_flowscope_optima_omit_some_intermediaries'] for r in rows),
                observed_partial_FL_solutions_already_optimal_within_pattern=sum(
                    r.get('observed_FL_middle_recall',1)<1 and r.get('observed_FL_is_within_pattern_objective_optimum',False) for r in rows),rows=rows)
    temp=root/'objective_tradeoff.json.tmp';temp.write_text(json.dumps(report,indent=2)+'\n')
    temp.replace(root/'objective_tradeoff.json')
    print(json.dumps({k:v for k,v in report.items() if k not in ['rows','derivation']},indent=2))


if __name__=='__main__':main()
