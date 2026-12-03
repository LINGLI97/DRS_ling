"""Repeat DPA on topic plus its actual one-hop context in the cleaned graph."""
import argparse
import io
import json
import math
import os
from pathlib import Path
import subprocess
import time

import numpy as np
import pandas as pd

from fullgraph_12h import validate
from wikipedia_multiroute_case import DATA, ROOT, digest, topology


def main(source, out):
    out.mkdir(parents=True,exist_ok=False)
    parent=DATA/'graph_ndrs_local.txt'
    print('Reading cleaned graph into memory for vectorized extraction',flush=True)
    data=parent.read_bytes(); f=io.BytesIO(data)
    assert int(f.readline())==-1 and int(f.readline())==4
    sizes=[int(f.readline()) for _ in range(4)]; n=sum(sizes); m=int(f.readline())
    offsets=np.r_[0,np.cumsum(sizes)]
    weights=pd.read_csv(io.BytesIO(data),sep=' ',header=None,skiprows=7,nrows=n,dtype=np.float64).iloc[:,0].to_numpy()
    edges=pd.read_csv(io.BytesIO(data),sep=' ',header=None,skiprows=7+n,nrows=m,
                      names=['l','a','b'],dtype=np.int64)
    del data,f
    l=edges.l.to_numpy();a=edges.a.to_numpy();b=edges.b.to_numpy()
    u=offsets[l]+a;v=offsets[l+1]+b
    print(f'Loaded {n:,} nodes, {m:,} edges',flush=True)
    pages=pd.read_csv(DATA/'pages.csv',keep_default_na=False).set_index('page_id')
    page_ids=[]
    for layer in range(4):
        frame=pd.read_csv(DATA/f'nodes_layer_{layer}.csv',usecols=['local_id','page_id'])
        assert np.array_equal(frame.local_id.to_numpy(),np.arange(sizes[layer]))
        page_ids.append(frame.page_id.to_numpy())
    parent_hash=digest(parent)
    assert parent_hash==json.loads((DATA/'manifest.json').read_text())['graph_sha256']
    binary=ROOT/'build/bin/greedySinglePathsNDRSParallel.exe'
    summary=[]
    for name in ['harry_potter','apollo_11','solar_system','european_football']:
        seed_result=json.loads((source/name/'result.json').read_text())
        seed=np.array([offsets[r['layer']]+r['parent_local_id'] for r in seed_result['nodes']],dtype=np.int64)
        mask=np.zeros(n,bool);mask[seed]=True
        touches=mask[u]|mask[v]
        keep=np.unique(np.r_[seed,u[touches],v[touches]])
        mask[:]=False;mask[keep]=True
        keep_edges=mask[u]&mask[v]
        us=u[keep_edges];vs=v[keep_edges]
        keep=np.unique(np.r_[us,vs])
        layer_ids=np.searchsorted(offsets[1:],keep,side='right')
        layer_nodes=[keep[layer_ids==i] for i in range(4)]
        remap=np.full(n,-1,dtype=np.int32)
        for group in layer_nodes:remap[group]=np.arange(len(group))
        ls=l[keep_edges]
        local_edges=np.column_stack([ls,remap[us],remap[vs]])
        case=out/name;case.mkdir()
        graph=case/'graph_ndrs_local.txt'
        with graph.open('x') as f:
            f.write('\n'.join(map(str,[-1,4,*map(len,layer_nodes),len(us)]))+'\n')
            for group in layer_nodes:
                np.savetxt(f,weights[group],fmt='%.17g')
            np.savetxt(f,local_edges,fmt='%d')
        records=[]
        for layer,group in enumerate(layer_nodes):
            for local,gid in enumerate(group):
                parent_local=int(gid-offsets[layer]);pid=int(page_ids[layer][parent_local]);r=pages.loc[pid]
                records.append(dict(layer=layer,local_id=local,parent_local_id=parent_local,
                                    page_id=pid,title=str(r.title),weight=float(weights[gid]),
                                    incoming_clicks=int(r.incoming_clicks),outgoing_clicks=int(r.outgoing_clicks)))
        print(f'Running {name}: {len(keep)} context states, {len(us)} edges',flush=True)
        command=[str(binary),'-i',str(graph),'-o',str(case/'solution.txt')]
        env=dict(os.environ,OMP_NUM_THREADS='16',OMP_DYNAMIC='FALSE',OMP_PROC_BIND='TRUE',
                 OMP_PLACES='cores',NDRS_BENCH_PHASES='1')
        start=time.monotonic()
        try:
            with (case/'run.log').open('x') as log:
                subprocess.run(command,cwd=case,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=300,check=True)
        except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as exc:
            failure=dict(name=name,status=type(exc).__name__,command=command,wall_seconds=time.monotonic()-start)
            (case/'failure.json').write_text(json.dumps(failure,indent=2)+'\n');summary.append(failure);continue
        checked=validate(graph,case/'solution.txt');assert checked['validation_passed'],checked
        lines=(case/'solution.txt').read_text().splitlines()
        selected={tuple(map(int,x.split())) for x in lines[4:] if x.strip()}
        selected_global=np.array([layer_nodes[i][j] for i,j in selected])
        mask[:]=False;mask[selected_global]=True
        full_neighbors=np.unique(np.r_[v[mask[u]],u[mask[v]]])
        neighbors=set()
        for i,x,y in local_edges:
            if (int(i),int(x)) in selected:neighbors.add((int(i+1),int(y)))
            if (int(i+1),int(y)) in selected:neighbors.add((int(i),int(x)))
        total=float(weights[selected_global].sum())
        result=dict(name=name,scope='Induced graph on topic states and their complete one-hop context',
                    seed_case=str(source/name/'result.json'),requested_titles=seed_result['requested_titles'],
                    parent_graph=str(parent),parent_sha256=parent_hash,graph_sha256=digest(graph),
                    binary=str(binary),binary_sha256=digest(binary),command=command,threads=16,
                    wall_seconds=time.monotonic()-start,solve_seconds=float(lines[1].split(':')[1]),
                    input_nodes=len(keep),input_edges=len(us),nodes=records,edges=local_edges.tolist(),
                    selected=sorted(selected),selected_weight=total,local_neighbors=sorted(neighbors),
                    full_neighbor_count=len(full_neighbors),full_graph_objective=total/len(full_neighbors),
                    full_neighborhood_preserved_for_solution=len(full_neighbors)==len(neighbors),
                    validation=checked,topology=topology(selected,local_edges.tolist()),
                    output_source='Unmodified DPA output',same_page_at_multiple_positions_allowed=True,
                    observed_user_sessions=False)
        (case/'result.json').write_text(json.dumps(result,indent=2)+'\n')
        summary.append({key:result[key] for key in ['name','input_nodes','input_edges','selected',
                        'validation','topology','full_neighbor_count','full_graph_objective','full_neighborhood_preserved_for_solution']})
        print(json.dumps(summary[-1]),flush=True)
    (out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    args=p.parse_args();main(args.source.resolve(),args.output.resolve())
