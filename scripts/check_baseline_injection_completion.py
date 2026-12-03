"""Audit the entire injection scope, not the remaining unavailable benchmarks."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
from fullgraph_12h import digest, save
from monitor_simple_baselines import read_json

def audit(batch,verify_inputs=False):
    manifest=read_json(batch/'manifest.json')
    cases=[c for c in manifest['cases'] if c.get('labels')]
    assert len(cases)==6036 and len({c['key'] for c in cases})==6036
    errors=[];missing=[];counts=Counter();hash_cache={}
    def sha(path):
        path=str(path)
        if path not in hash_cache:hash_cache[path]=digest(path)
        return hash_cache[path]
    for name,expected in manifest['runner_hashes'].items():
        if sha(batch/'frozen'/name)!=expected:errors.append('runner_hash:'+name)
    for case in cases:
        key=case['key'];folder=batch/'results'/key
        if not (folder/'result.json').is_file() or not (folder/'edge_recovery.json').is_file():
            missing.append(key);continue
        row=read_json(folder/'result.json');edge=read_json(folder/'edge_recovery.json')
        spec=manifest['datasets'][case['dataset']]
        try:
            assert row['key']==key and row['method']==case['method'] and row['threads']==16
            assert row['status']=='finished' and row['returncode']==0 and row['validation_passed']
            assert not row['timed_out']
            assert math.isfinite(row['query_seconds']) and row['query_seconds']>=0
            assert math.isfinite(row['recomputed_objective']) and row['recomputed_objective']>=0
            assert sha(case['binary'])==case['binary_sha256']
            assert edge['key']==key and sha(case['labels'])==edge['labels_sha256']
            assert sha(folder/'solution.txt')==edge['solution_sha256']
            assert edge['input_sha256_verified_by_solver']==spec['sha256']
            if verify_inputs:assert sha(spec['path'])==spec['sha256']
            for metrics in [row['recovery']['nodes'],row['recovery']['intermediaries'],edge['edges']]:
                assert all(math.isfinite(metrics[k]) and 0<=metrics[k]<=1 for k in ['precision','recall','f1'])
            assert edge['full_pattern_exact']==(edge['edges']['exact'] and row['recovery']['nodes']['exact'])
            counts[Path(case['labels']).parents[2].name+'/'+case['method']]+=1
        except (AssertionError,KeyError,TypeError,ValueError) as error:
            errors.append(dict(key=key,error=type(error).__name__))
    complete=not errors and not missing and all(n==1006 for n in counts.values()) and len(counts)==6
    report=dict(expected=6036,checked=sum(counts.values()),counts=dict(counts),missing=missing,errors=errors,
                input_hashes_rechecked=verify_inputs,injection_complete=complete,
                overall_plan_complete=False,remaining=['Selected subgraphs','Four scalability series'])
    save(batch/'injection_completion_audit.json',report)
    print(json.dumps({k:v for k,v in report.items() if k not in ['missing','errors']}),flush=True)
    print('missing',len(missing),'errors',len(errors),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--batch',type=Path,required=True)
    p.add_argument('--verify-inputs',action='store_true');a=p.parse_args()
    audit(a.batch.resolve(),a.verify_inputs)
