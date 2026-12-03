"""Fresh DPA search on closed components; preserve every original neighbor."""
import argparse
from collections import defaultdict
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components
from fullgraph_12h import ROOT, digest, save, validate


def run(dataset, out):
    folder=out/dataset; folder.mkdir()
    source=ROOT/'datasets_preprocessed'/dataset
    graph=source/'graph_ndrs_local.txt'
    print(dataset, 'reading graph', flush=True)
    with graph.open() as stream:
        assert int(next(stream)) == -1
        k=int(next(stream)); sizes=[int(next(stream)) for _ in range(k)]
        m=int(next(stream)); offsets=np.r_[0,np.cumsum(sizes)]; n=int(offsets[-1])
        weights=np.loadtxt(stream,max_rows=n)
        edges=pd.read_csv(stream,sep=' ',header=None,dtype=np.int32).to_numpy()
    assert len(edges)==m
    u=offsets[edges[:,0]]+edges[:,1]; v=offsets[edges[:,0]+1]+edges[:,2]
    matrix=csr_matrix((np.ones(m,dtype=np.int8),(u,v)),shape=(n,n))
    count,labels=connected_components(matrix,directed=False)
    del matrix
    counts=np.bincount(labels); totals=np.bincount(labels,weights=weights)
    maximum=np.zeros(count);np.maximum.at(maximum,labels,weights)
    eligible=np.flatnonzero((counts>=5)&(counts<=5000))
    # Predeclared three rankings; no changes to weights or edges.
    choices=[]
    for score in [totals,maximum,totals/np.maximum(counts,1)]:
        for c in eligible[np.argsort(-score[eligible],kind='stable')[:20]]:
            if int(c) not in choices:choices.append(int(c))
    save(folder/'protocol.json',dict(dataset=dataset,input=str(graph),sha256=digest(graph),
        components=int(count),eligible_components=len(eligible),candidate_components=choices,
        selection='Union of top 20 closed components by total, maximum, and mean node weight; size 5..5000',
        scope='Complete weak components of unchanged cleaned input; full neighborhoods preserved',
        original_weight_quantiles=np.quantile(weights[weights>0],[0,.5,.9,.99,1]).tolist(),
        repetitions=1,threads=16,timeout_seconds=60))
    print(dataset,'components',count,'candidates',len(choices),flush=True)
    results=[]; env=dict(os.environ,OMP_NUM_THREADS='16',OMP_DYNAMIC='FALSE',
        OMP_PROC_BIND='close',OMP_PLACES='cores',OMP_WAIT_POLICY='PASSIVE',NDRS_BENCH_PHASES='1')
    # Sorting once permits extracting each component without scanning the graph repeatedly.
    node_order=np.argsort(labels,kind='stable');starts=np.r_[0,np.cumsum(counts)]
    edge_labels=labels[u];edge_order=np.argsort(edge_labels,kind='stable')
    edge_counts=np.bincount(edge_labels,minlength=count);edge_starts=np.r_[0,np.cumsum(edge_counts)]
    for index,c in enumerate(choices):
        case=folder/f'component_{c:06d}';case.mkdir()
        gids=node_order[starts[c]:starts[c+1]]
        groups=[gids[(gids>=offsets[l])&(gids<offsets[l+1])] for l in range(k)]
        if any(not len(g) for g in groups):continue
        mapping={int(g):(l,i) for l,group in enumerate(groups) for i,g in enumerate(group)}
        ix=edge_order[edge_starts[c]:edge_starts[c+1]]
        local_edges=[(mapping[int(u[e])][0],mapping[int(u[e])][1],mapping[int(v[e])][1]) for e in ix]
        local=case/'graph_ndrs_local.txt'
        with local.open('x') as stream:
            stream.write('\n'.join(map(str,[-1,k,*map(len,groups),len(ix)]))+'\n')
            for group in groups:np.savetxt(stream,weights[group],fmt='%.17g')
            np.savetxt(stream,np.array(local_edges),fmt='%d')
        record=dict(component=c,input_nodes=len(gids),input_edges=len(ix),input_total_weight=float(totals[c]),
            graph_sha256=digest(local),full_neighborhood_preserved=True)
        start=time.monotonic()
        try:
            with (case/'run.log').open('w') as log:
                subprocess.run([str(out/'DPA.exe'),'-i',str(local),'-o',str(case/'solution.txt')],
                    env=env,stdout=log,stderr=subprocess.STDOUT,timeout=60,check=True)
            check=validate(local,case/'solution.txt');assert check['validation_passed']
            lines=(case/'solution.txt').read_text().splitlines()
            selected={tuple(map(int,line.split())) for line in lines[4:] if line.strip()}
            succ=defaultdict(list);pred=defaultdict(list);adj=defaultdict(set)
            for l,a,b in local_edges:
                x,y=(l,a),(l+1,b)
                if x in selected and y in selected:
                    succ[x].append(y);pred[y].append(x);adj[x].add(y);adj[y].add(x)
            paths={x:1 for x in selected if x[0]==0}
            for l in range(1,k):
                for x in selected:
                    if x[0]==l:paths[x]=sum(paths.get(y,0) for y in pred[x])
            unseen=set(selected);components=0
            while unseen:
                components+=1;todo=[unseen.pop()]
                while todo:
                    for x in adj[todo.pop()]&unseen:unseen.remove(x);todo.append(x)
            nodes=[dict(layer=l,local_id=a,parent_local_id=int(groups[l][a]-offsets[l]),
                        weight=float(weights[groups[l][a]])) for l,a in sorted(selected)]
            record.update(status='finished',validation=check,selected_nodes=nodes,
                selected_weight=sum(x['weight'] for x in nodes),selected_edges=[e for e in local_edges
                    if (e[0],e[1]) in selected and (e[0]+1,e[2]) in selected],
                complete_paths=sum(paths[x] for x in selected if x[0]==k-1),
                selected_components=components,solve_seconds=float(lines[1].split(':')[1]))
        except Exception as error:record.update(status='failed',error=str(error))
        record['wall_seconds']=time.monotonic()-start
        save(case/'result.json',record);results.append(record);save(folder/'summary.json',results)
        print(dataset,index+1,len(choices),record['status'],record.get('selected_weight'),record.get('complete_paths'),flush=True)
    # Attach source identities after solving; labels do not enter optimization.
    if dataset!='CFD':
        for l in range(k):
            wanted={x['parent_local_id'] for r in results for x in r.get('selected_nodes',[]) if x['layer']==l}
            found={}
            for chunk in pd.read_csv(source/f'nodes_layer_{l}.csv',chunksize=500000):
                for row in chunk[chunk.local_id.isin(wanted)].to_dict('records'):found[int(row['local_id'])]=row
            for r in results:
                for x in r.get('selected_nodes',[]):
                    if x['layer']==l:x['metadata']=found[x['parent_local_id']]
        for r in results:save(folder/f"component_{r['component']:06d}"/'result.json',r)
        save(folder/'summary.json',results)
    return results


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output.resolve();out.mkdir(exist_ok=False,parents=True)
    binary=ROOT/'build/bin/greedySinglePathsNDRSParallel.exe';shutil.copy2(binary,out/'DPA.exe')
    shutil.copy2(__file__,out/'search_source.py')
    save(out/'protocol.json',dict(binary_sha256=digest(binary),created_epoch=time.time(),
         datasets=['CFD','Patents','Wikipedia_Clickstream'],weights_unchanged=True,edges_unchanged=True))
    os.sched_setaffinity(0,sorted(os.sched_getaffinity(0))[:16])
    for dataset in ['CFD','Patents','Wikipedia_Clickstream']:run(dataset,out)
    save(out/'completed.json',dict(finished_epoch=time.time()))
