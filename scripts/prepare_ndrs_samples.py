"""Reproducible path-seeded induced samples from frozen new preprocessed graphs."""
import argparse
from collections import deque
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
import random
import sys
import numpy as np
from preprocess_aml_usd import digest

ROOT=Path(__file__).resolve().parents[1]
DATASETS=('CFD','AML','Patents','Wikipedia_Clickstream','XBlock-ETH','DBLP')
spec=importlib.util.spec_from_file_location('legacy_sampler',ROOT/'datasets/datasets/sample_subgraph.py')
legacy=importlib.util.module_from_spec(spec);spec.loader.exec_module(legacy)


def read_small(path):
    with Path(path).open() as f:
        assert int(next(f))==-1
        k=int(next(f));sizes=[int(next(f)) for _ in range(k)];m=int(next(f))
        weights={(l,i):float(next(f)) for l in range(k) for i in range(sizes[l])}
        adj={v:set() for v in weights};edges=set()
        for _ in range(m):
            l,a,b=map(int,next(f).split());u,v=(l,a),(l+1,b)
            assert u in adj and v in adj and (u,v) not in edges
            edges.add((u,v));adj[u].add(v);adj[v].add(u)
        assert not f.read().strip()
    assert all(np.isfinite(w) and w>=0 for w in weights.values())
    assert all(adj.values())
    return sizes,weights,adj,edges


def feasibility(selected,adj,k):
    if not selected:return False
    forward={v for v in selected if v[0]==0};backward={v for v in selected if v[0]==k-1}
    for l in range(1,k):
        forward.update(v for v in selected if v[0]==l and any(u in forward for u in adj[v] if u[0]==l-1))
    for l in range(k-2,-1,-1):
        backward.update(v for v in selected if v[0]==l and any(u in backward for u in adj[v] if u[0]==l+1))
    return selected <= forward & backward


def structural(sizes,weights,adj):
    k=len(sizes);f={v for v in adj if v[0]==0};b={v for v in adj if v[0]==k-1}
    for l in range(1,k):f.update(v for v in adj if v[0]==l and any(u in f for u in adj[v] if u[0]==l-1))
    for l in range(k-2,-1,-1):b.update(v for v in adj if v[0]==l and any(u in b for u in adj[v] if u[0]==l+1))
    core=f&b;assert core and any(weights[v]>0 for v in core)
    remaining=set(adj);components=[]
    while remaining:
        todo=[remaining.pop()];size=0
        while todo:
            u=todo.pop();size+=1
            for v in adj[u]:
                if v in remaining:remaining.remove(v);todo.append(v)
        components.append(size)
    return dict(core_nodes=len(core),components=len(components),largest_component=max(components),isolated_nodes=0,complete_path=True)


def neighbors(ds,l,v):
    if l:
        ptr,arr=ds['bwd'][l-1]
        yield l-1,arr[ptr[v]:ptr[v+1]]
    if l+1<ds['nlayers']:
        ptr,arr=ds['fwd'][l]
        yield l+1,arr[ptr[v]:ptr[v+1]]


def viable(ds):
    masks=[np.zeros(n,bool) for n in ds['sizes']];masks[-1][:]=True
    for l in range(ds['nlayers']-2,-1,-1):
        ptr,arr=ds['fwd'][l]
        cumulative=np.r_[0,np.cumsum(masks[l+1][arr],dtype=np.int64)]
        masks[l]=cumulative[ptr[1:]]>cumulative[ptr[:-1]]
    return masks


def draw(ds,rng,masks,roots,target,cfd):
    k=ds['nlayers'];chosen=[set() for _ in range(k)];queue=deque()
    def add(l,v):
        v=int(v)
        if v not in chosen[l]:chosen[l].add(v);queue.append((l,v))
    def path():
        v=int(roots[rng.randrange(len(roots))]);add(0,v)
        for l in range(k-1):
            ptr,arr=ds['fwd'][l];valid=arr[ptr[v]:ptr[v+1]];valid=valid[masks[l+1][valid]]
            v=int(valid[rng.randrange(len(valid))]);add(l+1,v)
    if cfd:
        centers=list(range(ds['sizes'][1]));rng.shuffle(centers)
        for center in centers:
            add(1,center)
            for l,values in neighbors(ds,1,center):
                for v in values:add(l,v)
            if sum(map(len,chosen))>=target:break
        return chosen
    path();restarts=0
    while sum(map(len,chosen))<target:
        if not queue:
            restarts+=1
            if restarts>100:break
            path()
        if not queue:continue
        l,v=queue.popleft()
        for other,values in neighbors(ds,l,v):
            if len(values)>16: values=[values[j] for j in rng.sample(range(len(values)),16)]
            else:values=list(values);rng.shuffle(values)
            for w in values:add(other,w)
        # Whole expansion steps are kept: target is approximate, not a hard quota.
    return chosen


def generate(name,root,count,target,seed0):
    parent=ROOT/'datasets_preprocessed'/name/'graph_ndrs_local.txt'
    destination=root/name;destination.mkdir(parents=True,exist_ok=False)
    ds=legacy.load_dataset(str(parent));masks=viable(ds);roots=np.flatnonzero(masks[0]);assert len(roots)
    rows=[];hashes=set();parent_hash=digest(parent)
    for i in range(count):
        seed=seed0+i;chosen=draw(ds,random.Random(seed),masks,roots,target,name=='CFD')
        layers=[sorted(x) for x in chosen];indices=[{v:j for j,v in enumerate(layer)} for layer in layers]
        edges=[]
        for l in range(ds['nlayers']-1):
            ptr,arr=ds['fwd'][l]
            for v in layers[l]:
                edges.extend((l,indices[l][v],indices[l+1][int(w)]) for w in arr[ptr[v]:ptr[v+1]] if int(w) in chosen[l+1])
        path=destination/f'sample_{i:03d}.txt'
        with path.open('x') as f:
            f.write('-1\n'+str(len(layers))+'\n'+''.join(f'{len(x)}\n' for x in layers)+f'{len(edges)}\n')
            for l,layer in enumerate(layers):
                for v in layer:f.write(f'{ds["weights_per_layer"][l][v]:.17g}\n')
            for l,a,b in sorted(edges):f.write(f'{l} {a} {b}\n')
        with path.with_suffix('.mapping.csv').open('x',newline='') as f:
            w=csv.writer(f);w.writerow(['layer','sample_local','parent_local'])
            w.writerows((l,j,v) for l,layer in enumerate(layers) for j,v in enumerate(layer))
        sizes,weights,adj,read_edges=read_small(path)
        assert len(read_edges)==len(edges)
        for (l,j),w in weights.items():assert w==ds['weights_per_layer'][l][layers[l][j]]
        report=structural(sizes,weights,adj);sha=digest(path)
        # Never silently replace a duplicate or a difficult sample.
        assert sha not in hashes,'Duplicate sampled input: explicitly revise seed policy'
        hashes.add(sha)
        rows.append(dict(dataset=name,sample_id=i,seed=seed,path=str(path.resolve()),sha256=sha,
                         mapping_sha256=digest(path.with_suffix('.mapping.csv')),parent_sha256=parent_hash,
                         nodes=sum(sizes),edges=len(edges),layers=sizes,**report,validated=True))
        if (i+1)%100==0:print(name,i+1,'samples verified',flush=True)
    # State-expanded datasets: recover distinct real identities per sample.
    if name in ('Wikipedia_Clickstream','XBlock-ETH'):
        lookups=[]
        for l in range(ds['nlayers']):
            wanted=set()
            for i in range(count):
                with (destination/f'sample_{i:03d}.mapping.csv').open() as f:
                    wanted.update(int(r['parent_local']) for r in csv.DictReader(f) if int(r['layer'])==l)
            identity={}
            with (parent.parent/f'nodes_layer_{l}.csv').open() as f:
                for r in csv.DictReader(f):
                    j=int(r['local_id'])
                    if j in wanted:identity[j]=r.get('page_id',r.get('address'))
            assert len(identity)==len(wanted);lookups.append(identity)
        for i,row in enumerate(rows):
            with (destination/f'sample_{i:03d}.mapping.csv').open() as f:
                row['distinct_entities']=len({lookups[int(r['layer'])][int(r['parent_local'])] for r in csv.DictReader(f)})
    (destination/'manifest.json').write_text(json.dumps(dict(parent=str(parent),parent_sha256=parent_hash,
          generator_sha256=digest(Path(__file__)),loader_sha256=digest(ROOT/'datasets/datasets/sample_subgraph.py'),
          count=count,target=target,seed0=seed0,rows=rows,policy='CFD: random full-star components; others: complete-path seeded randomized snowball, fanout 16, restart on exhaustion',
          objective_scope='standalone induced sample graph; outside-parent neighbors are NOT preserved; inherited weights frozen'),indent=2)+'\n')
    return rows


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True)
    p.add_argument('--datasets',nargs='+',default=DATASETS,choices=DATASETS)
    p.add_argument('--count',type=int,default=500);p.add_argument('--target',type=int,default=1000)
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False);rows=[]
    for name in a.datasets:rows.extend(generate(name,a.output,a.count,a.target,2026100900+DATASETS.index(name)*10000))
    with (a.output/'samples_manifest.csv').open('x',newline='') as f:
        fields=sorted(set().union(*(r.keys() for r in rows)));w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    summary={name:dict(count=len(rs),nodes_min=min(r['nodes'] for r in rs),nodes_max=max(r['nodes'] for r in rs),
                     edges_min=min(r['edges'] for r in rs),edges_max=max(r['edges'] for r in rs),
                     unique_hashes=len({r['sha256'] for r in rs}),all_valid=all(r['validated'] for r in rs))
             for name in a.datasets if (rs:=[r for r in rows if r['dataset']==name])}
    (a.output/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary,indent=2),flush=True)


if __name__=='__main__':main()
