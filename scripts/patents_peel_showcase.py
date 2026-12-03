"""DPA showcase search on the complete cleaned Patents graph and its residuals.

Preserve frozen weights and every edge not incident to a deleted state. Remove
only isolated states in addition to the rejected solution. Full inputs, solver
outputs, original node IDs, and independent validation are retained per round.
"""
import argparse
import io
import json
import os
from pathlib import Path
import subprocess
import time

import numpy as np
import pandas as pd

from fullgraph_12h import validate
from wikipedia_multiroute_case import ROOT, digest, topology


def save(p, x):
    p.write_text(json.dumps(x, indent=2)+'\n')


def main(args):
    directory = ROOT/'datasets_preprocessed/Patents'
    graph = directory/'graph_ndrs_local.txt'
    out = args.output.resolve(); out.mkdir(parents=True,exist_ok=True)
    binary = ROOT/'build/bin/greedySinglePathsNDRSParallel.exe'
    config = dict(dataset='Patents', input=str(graph), input_sha256=digest(graph),
                  binary=str(binary), binary_sha256=digest(binary), threads=16,
                  min_nodes=6,max_nodes=20,max_display_nodes=30,
                  scope='Full cleaned graph, then selected-node-deletion residuals; no topic sampling',
                  weights='Original frozen ln(1+CRECEIVE), unchanged',
                  prune_rule='Only completely isolated states removed in addition to selected nodes')
    assert config['input_sha256'] == json.loads((directory/'manifest.json').read_text())['graph_sha256']
    if (out/'config.json').exists(): assert json.loads((out/'config.json').read_text()) == config
    else: save(out/'config.json',config)
    screening=dict(min_nodes=args.min_nodes,max_nodes=args.max_nodes,
                   max_display_nodes=args.max_display_nodes,
                   min_complete_paths=2,required_components=1)
    save(out/'active_screening.json',screening)
    raw=graph.read_bytes(); f=io.BytesIO(raw)
    assert int(f.readline())==-1 and int(f.readline())==4
    sizes=np.array([int(f.readline()) for _ in range(4)],dtype=np.int64)
    offsets=np.r_[0,np.cumsum(sizes)]; n=int(offsets[-1]); m=int(f.readline())
    weights=pd.read_csv(io.BytesIO(raw),header=None,skiprows=7,nrows=n,dtype=np.float64).iloc[:,0].to_numpy()
    edge=pd.read_csv(io.BytesIO(raw),sep=' ',header=None,skiprows=7+n,nrows=m,dtype=np.int64).to_numpy()
    del raw,f
    layer=edge[:,0]; u=offsets[layer]+edge[:,1]; v=offsets[layer+1]+edge[:,2]
    metadata=[]
    for l in range(4):
        frame=pd.read_csv(directory/f'nodes_layer_{l}.csv')
        assert np.array_equal(frame.local_id.to_numpy(),np.arange(sizes[l]))
        metadata.append(frame)
    active=np.ones(n,dtype=bool)
    summary=[]
    for iteration in range(1,args.max_rounds+1):
        case=out/f'round_{iteration:03d}'; result_file=case/'result.json'
        if result_file.exists():
            r=json.loads(result_file.read_text())
            if r['decision'] in ('accepted','needs_semantic_review') and args.keep_and_continue:
                r.setdefault('decision_history',[]).append(dict(decision=r['decision'],reason=r['reason']))
                r.update(decision='backup',reason=args.keep_and_continue)
                save(result_file,r);args.keep_and_continue=None
            if r['decision']=='needs_semantic_review' and args.reject_candidate:
                r.update(decision='rejected',reason=args.reject_candidate);save(result_file,r);args.reject_candidate=None
            if r['decision']=='needs_semantic_review' and args.accept_candidate:
                r.update(decision='accepted',reason=args.accept_candidate);save(result_file,r);args.accept_candidate=None
            summary.append(r)
            if r['decision'] not in ('rejected','backup'):
                print(json.dumps(r),flush=True);break
            active[np.array(r['selected_parent_global_ids'],dtype=np.int64)]=False
            continue
        keep_edges=active[u]&active[v]
        us=u[keep_edges];vs=v[keep_edges];ls=layer[keep_edges]
        if not len(us):
            save(out/'stop.json',dict(reason='No edges remain',round=iteration));break
        incident=np.zeros(n,dtype=bool);incident[us]=True;incident[vs]=True
        active &= incident
        groups=[np.flatnonzero(active[offsets[l]:offsets[l+1]])+offsets[l] for l in range(4)]
        if any(not len(g) for g in groups):
            save(out/'stop.json',dict(reason='Empty layer',round=iteration));break
        # Linear DAG reachability check; do not delete unselectable neighbors.
        forward=np.zeros(n,dtype=bool);forward[groups[0]]=True
        for l in range(3):
            ix=ls==l;forward[vs[ix][forward[us[ix]]]]=True
        if not forward[groups[-1]].any():
            save(out/'stop.json',dict(reason='No complete path remains',round=iteration));break
        remap=np.full(n,-1,dtype=np.int64)
        for g in groups:remap[g]=np.arange(len(g))
        case.mkdir(exist_ok=False)
        if iteration==1:
            residual=graph
            assert all(len(g)==sizes[l] for l,g in enumerate(groups))
        else:
            residual=case/'graph_ndrs_local.txt'
            with residual.open('x') as f:
                f.write('\n'.join(map(str,[-1,4,*map(len,groups),len(us)]))+'\n')
                for g in groups:np.savetxt(f,weights[g],fmt='%.17g')
                np.savetxt(f,np.column_stack((ls,remap[us],remap[vs])),fmt='%d')
        save(case/'input_manifest.json',dict(path=str(residual),sha256=digest(residual),
             layer_sizes=list(map(len,groups)),edges=len(us),parent_input=str(graph)))
        command=[str(binary),'-i',str(residual),'-o',str(case/'solution.txt')]
        env=dict(os.environ,OMP_NUM_THREADS='16',OMP_DYNAMIC='FALSE',OMP_PROC_BIND='TRUE',OMP_PLACES='cores',NDRS_BENCH_PHASES='1')
        print(f'Round {iteration}: {sum(map(len,groups)):,} nodes, {len(us):,} edges',flush=True)
        start=time.monotonic()
        try:
            with (case/'run.log').open('x') as log:
                subprocess.run(command,cwd=case,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=args.timeout,check=True)
        except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as exc:
            save(case/'failure.json',dict(error=str(exc),command=command));raise
        checked=validate(residual,case/'solution.txt');assert checked['validation_passed'],checked
        lines=(case/'solution.txt').read_text().splitlines()
        selected={tuple(map(int,line.split())) for line in lines[4:] if line.strip()}
        gids=np.array([groups[l][a] for l,a in selected],dtype=np.int64)
        picked=np.zeros(n,dtype=bool);picked[gids]=True
        ng=np.unique(np.r_[vs[picked[us]],us[picked[vs]]])
        selected_edges=np.column_stack((ls[picked[us]&picked[vs]],remap[us[picked[us]&picked[vs]]],remap[vs[picked[us]&picked[vs]]])).tolist()
        topo=topology(selected,selected_edges)
        display=np.unique(np.r_[gids,ng]); shown=np.zeros(n,dtype=bool);shown[display]=True
        records=[]
        for gid in display:
            l=int(np.searchsorted(offsets[1:],gid,side='right'));a=int(gid-offsets[l]);row=metadata[l].iloc[a]
            records.append(dict(layer=l,local_id=int(remap[gid]),parent_local_id=a,parent_global_id=int(gid),
                 patent=int(row.patent),grant_year=int(row.grant_year),creceive=int(row.creceive),category=int(row.category),
                 weight=float(weights[gid]),title=f'US{int(row.patent)}',selected=bool(picked[gid])))
        show_edges=shown[us]&shown[vs]
        save(case/'display_graph.json',dict(nodes=records,edges=np.column_stack((ls[show_edges],remap[us[show_edges]],remap[vs[show_edges]])).tolist(),
             scope='All selected nodes and their full residual-input neighborhood; edges to other input nodes omitted'))
        reasons=[]
        if len(selected)<args.min_nodes:reasons.append(f'selected size below {args.min_nodes}')
        if args.max_nodes and len(selected)>args.max_nodes:reasons.append(f'selected size above {args.max_nodes}')
        if topo['weak_components']!=1:reasons.append('multiple components')
        if topo['complete_paths']<2:reasons.append('single complete path')
        if len(display)>args.max_display_nodes:reasons.append(f'selected set plus neighborhood exceeds {args.max_display_nodes} nodes')
        r=dict(round=iteration,input=str(residual),input_nodes=int(active.sum()),input_edges=len(us),
               selected=sorted(selected),selected_parent_global_ids=sorted(map(int,gids)),
               selected_nodes=[v for v in records if v['selected']],
               display_nodes=len(display),topology=topo,validation=checked,
               screening_rules=screening,
               wall_seconds=time.monotonic()-start,solve_seconds=float(lines[1].split(':')[1]),
               decision='rejected' if reasons else 'needs_semantic_review',
               reason='; '.join(reasons) if reasons else 'Verify patent titles and technical coherence')
        save(result_file,r);summary.append(r);save(out/'summary.json',summary)
        print(json.dumps(r),flush=True)
        if not reasons:break
        active[gids]=False
    save(out/'summary.json',summary)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True)
    p.add_argument('--max-rounds',type=int,default=15);p.add_argument('--timeout',type=int,default=300)
    p.add_argument('--reject-candidate');p.add_argument('--accept-candidate')
    p.add_argument('--keep-and-continue',help='Preserve the pending/accepted solution as a backup and peel it for the continued search')
    p.add_argument('--min-nodes',type=int,default=6)
    p.add_argument('--max-nodes',type=int,default=20,help='Maximum selected size; 0 disables this bound')
    p.add_argument('--max-display-nodes',type=int,default=30)
    main(p.parse_args())
