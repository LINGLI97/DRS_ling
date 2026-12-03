"""Incremental post-solve edge recovery audit, excluded from benchmark timing."""
import argparse
import json
from pathlib import Path
from fullgraph_12h import digest, save

def metrics(predicted,truth):
    tp=len(predicted & truth)
    precision=tp/len(predicted) if predicted else 0
    recall=tp/len(truth) if truth else 0
    return dict(precision=precision,recall=recall,
                f1=2*precision*recall/(precision+recall) if precision+recall else 0,
                exact=predicted==truth,predicted_count=len(predicted),truth_count=len(truth))

def audit(batch):
    manifest=json.loads((batch/'manifest.json').read_text())
    done=0;new=0
    for case in manifest['cases']:
        if not case.get('labels'):continue
        folder=batch/'results'/case['key']; out=folder/'edge_recovery.json'
        if out.exists():done+=1;continue
        result=folder/'result.json'
        if not result.exists():continue
        row=json.loads(result.read_text())
        if not row.get('validation_passed') or not row.get('recovery'):continue
        labels=json.loads(Path(case['labels']).read_text())
        selected={tuple(map(int,line.split())) for line in (folder/'solution.txt').read_text().splitlines()[4:] if line.strip()}
        edges=set(); spec=manifest['datasets'][case['dataset']]
        with Path(spec['path']).open() as f:
            assert int(next(f))==-1
            k=int(next(f));sizes=[int(next(f)) for _ in range(k)];m=int(next(f))
            for _ in range(sum(sizes)):next(f)
            seen=0
            for line in f:
                if not line.strip():continue
                layer,u,v=map(int,line.split());seen+=1
                if (layer,u) in selected and (layer+1,v) in selected:edges.add((layer,u,v))
            assert seen==m
        recovery=metrics(edges,set(map(tuple,labels['injected_edges'])))
        save(out,dict(key=case['key'],input_sha256_verified_by_solver=spec['sha256'],
            labels_sha256=digest(case['labels']),solution_sha256=digest(folder/'solution.txt'),
            edges=recovery,full_pattern_exact=recovery['exact'] and row['recovery']['nodes']['exact']))
        done+=1;new+=1
        if new%100==0: print('edge_audits',done,'new',new,flush=True)
    print('edge_audits',done,'new',new,flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--batch',type=Path,required=True)
    a=p.parse_args();audit(a.batch.resolve())
