"""Fresh induced-input search in real one-hop context; preserve all weights."""
import argparse
import csv
import json
import os
from pathlib import Path
import random
import sys
import solve_paper_cases_milp as solver
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'build/case-studies/milp-paper-cases-20261203'
sys.path.insert(0,str(ROOT/'build/amlsim_gurobi_deps'))
import gurobipy as gp

def main(name,context_only=False):
    dataset='Wikipedia_Clickstream' if name=='Wikipedia' else name
    pool=BASE/'pools'/dataset
    with Path(str(pool)+'_mapping.csv').open() as f: rows=list(csv.DictReader(f))
    mapping={(int(r['layer']),int(r['local_id'])):r for r in rows}
    seeds={v for v,r in mapping.items() if r['seed']=='1'}
    with Path(str(pool)+'_graph.txt').open() as f:
        next(f);k=int(next(f));sizes=[int(next(f)) for _ in range(k)];m=int(next(f))
        nodes=sorted(mapping);weights={v:float(next(f)) for v in nodes}
        edges=[tuple(map(int,next(f).split())) for _ in range(m)]
    # Recover original identities from source mapping tables, never infer names.
    metadata={}
    for l in range(k):
        wanted={int(r['parent_local_id']):v for v,r in mapping.items() if v[0]==l}
        with (ROOT/'datasets_preprocessed'/dataset/f'nodes_layer_{l}.csv').open() as f:
            for row in csv.DictReader(f):
                ident=int(row['local_id'])
                if ident in wanted:metadata[wanted[ident]]=row
    if name=='Wikipedia':
        wanted={int(r['page_id']) for r in metadata.values()};titles={}
        with (ROOT/'datasets_preprocessed'/dataset/'pages.csv').open() as f:
            for r in csv.DictReader(f):
                if int(r['page_id']) in wanted:titles[int(r['page_id'])]=r['title']
        for r in metadata.values():r['title']=titles[int(r['page_id'])]
    assert set(metadata)==set(nodes)
    out=BASE/(name+('_context_search' if context_only else '_search'));out.mkdir(exist_ok=False)
    (out/'protocol.json').write_text(json.dumps(dict(dataset=name,seed=20261203,
        pool_nodes=len(nodes),pool_edges=m,attempts=80,
        rule=('Original illustrative seeds plus adjacent nodes that do not add complete paths; all induced edges and original weights; no size restriction in MILP' if context_only else 'Original paper illustrative seeds plus random adjacent context; induced edges from complete source; unchanged weights; no size restriction in MILP'),
        scope='Exploratory illustration inputs, not representative benchmark; objectives use each local input'),indent=2)+'\n')
    rng=random.Random(20261203);context=sorted(set(nodes)-seeds)
    succ={v:set() for v in nodes};pred={v:set() for v in nodes}
    for l,u,v in edges:succ[l,u].add((l+1,v));pred[l+1,v].add((l,u))
    def core(vertices):
        forward={v for v in vertices if v[0]==0};backward={v for v in vertices if v[0]==3}
        for l in range(1,4):forward.update(v for v in vertices if v[0]==l and pred[v]&forward)
        for l in range(2,-1,-1):backward.update(v for v in vertices if v[0]==l and succ[v]&backward)
        return forward&backward
    old_source=solver.CASES[name]
    os.environ['GRB_LICENSE_FILE']=str(ROOT/'gurobi.lic')
    with gp.Env(empty=True) as env:
        env.setParam('OutputFlag',0);env.start()
        summaries=[]
        for trial in range(80):
            target=[100,110,90,120,80][trial%5]
            if context_only:
                selected=set(seeds);options=list(context);rng.shuffle(options)
                for v in options:
                    if core(selected|{v})==seeds:selected.add(v)
                    if len(selected)>=target:break
            else:selected=seeds|set(rng.sample(context,min(len(context),target-len(seeds))))
            groups=[sorted(v for v in selected if v[0]==l) for l in range(k)]
            remap={v:(l,i) for l,g in enumerate(groups) for i,v in enumerate(g)}
            ee=[(l,remap[l,u][1],remap[l+1,v][1]) for l,u,v in edges if (l,u) in selected and (l+1,v) in selected]
            # Remove only completely isolated context nodes, preserving seed paths.
            incident={(l,u) for l,u,v in ee}|{(l+1,v) for l,u,v in ee}
            selected={v for v in selected if remap[v] in incident}
            groups=[sorted(v for v in selected if v[0]==l) for l in range(k)]
            remap={v:(l,i) for l,g in enumerate(groups) for i,v in enumerate(g)}
            ee=[(l,remap[l,u][1],remap[l+1,v][1]) for l,u,v in edges if (l,u) in selected and (l+1,v) in selected]
            records=[dict(layer=l,local_id=i,parent_local_id=int(mapping[v]['parent_local_id']),
                parent_global_id=int(mapping[v]['parent_global_id']),weight=weights[v],metadata=metadata[v])
                for l,g in enumerate(groups) for i,v in enumerate(g)]
            case=out/f'case_{trial:03d}';source=case/'input';source.mkdir(parents=True)
            with (source/'graph_ndrs_local.txt').open('x') as f:
                f.write('-1\n4\n'+''.join(f'{len(g)}\n' for g in groups)+f'{len(ee)}\n')
                for n in records:f.write(f'{n["weight"]:.17g}\n')
                for l,u,v in ee:f.write(f'{l} {u} {v}\n')
            warm={remap[v] for v in seeds};nb=set()
            for l,u,v in ee:
                if (l,u) in warm:nb.add((l+1,v))
                if (l+1,v) in warm:nb.add((l,u))
            r=dict(nodes=records,edges=[list(e) for e in ee],selected_nodes=[n for n in records if (n['layer'],n['local_id']) in warm],
                validation=dict(recomputed_objective=sum(weights[v] for v in seeds)/len(nb)))
            (source/'result.json').write_text(json.dumps(r)+'\n')
            (source/'independent_audit.json').write_text(json.dumps(dict(source_pool=str(pool),
                construction='Exact induced subgraph of two-pass complete-source extraction',weights_unchanged=True))+'\n')
            if (old_source/'semantic_labels.json').exists():
                (source/'semantic_labels.json').write_bytes((old_source/'semantic_labels.json').read_bytes())
            solver.OUT=case
            solver.solve(env,name,source)
            result=json.loads((case/name/'result.json').read_text())
            repeated=1
            if name=='Wikipedia':
                ids=[n['metadata']['page_id'] for n in result['selected_nodes']];repeated=max(ids.count(a) for a in ids)
            accepted=result['verified_optimal'] and 8<=result['selected_count']<=12 and result['complete_paths']>1 and repeated<=2
            record=dict(trial=trial,nodes=result['input_nodes'],selected=result['selected_count'],paths=result['complete_paths'],
                objective=result['objective'],max_identity_repetition=repeated,accepted=accepted)
            summaries.append(record);(out/'summary.json').write_text(json.dumps(summaries,indent=2)+'\n')
            print(name,record,flush=True)
            if accepted:
                (out/'accepted.json').write_text(json.dumps(dict(folder=str(case/name),**record),indent=2)+'\n');return

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('dataset',choices=['Patents','Wikipedia']);ap.add_argument('--context-only',action='store_true');args=ap.parse_args();main(args.dataset,args.context_only)
