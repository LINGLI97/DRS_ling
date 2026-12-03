"""Search genuine induced subgraphs for small, positive-weight DPA showcases.

Inputs and original DPA outputs are retained. No edge or weight is invented.
The graph used in the objective is the sampled input, not the full dataset.
"""
import argparse
from collections import defaultdict
import hashlib
from itertools import islice
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import time
import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix
from fullgraph_12h import digest, validate, save

ROOT=Path(__file__).resolve().parents[1]
TOPICS={
 'solar_system':['Solar_System','Sun','Mercury_(planet)','Venus','Earth','Mars','Jupiter','Saturn','Uranus','Neptune','Moon','Europa_(moon)','Ganymede_(moon)','Callisto_(moon)','Io_(moon)','Titan_(moon)','Enceladus','Triton_(moon)','Pluto','Dwarf_planet','Asteroid','Comet','Kuiper_belt','Oort_cloud','Ceres_(dwarf_planet)','Voyager_1','Voyager_2','Galileo_(spacecraft)','Cassini–Huygens','Juno_(spacecraft)','New_Horizons','Planet','Exoplanet','Atmosphere','Magnetic_field'],
 'machine_learning':['Artificial_intelligence','Machine_learning','Deep_learning','Artificial_neural_network','Transformer_(deep_learning_architecture)','Large_language_model','Generative_artificial_intelligence','Natural_language_processing','Computer_vision','Reinforcement_learning','Supervised_learning','Unsupervised_learning','Convolutional_neural_network','Recurrent_neural_network','Attention_(machine_learning)','Backpropagation','Gradient_descent','Generative_adversarial_network','Diffusion_model','ChatGPT','GPT-4','GPT-3','BERT_(language_model)','Random_forest','Decision_tree_learning','Support_vector_machine','Logistic_regression','Linear_regression','Statistical_classification','DeepSeek','Qwen'],
 'spaceflight':['Spaceflight','Spacecraft','Rocket','Space_launch_vehicle','SpaceX','Falcon_9','Falcon_Heavy','SpaceX_Starship','Merlin_(rocket_engine)','Raptor_(rocket_engine_family)','Dragon_2','International_Space_Station','NASA','Space_Shuttle','Space_Shuttle_main_engine','Space_Shuttle_Solid_Rocket_Booster','Saturn_V','Apollo_program','Apollo_11','Apollo_Lunar_Module','Apollo_command_and_service_module','F-1_(rocket_engine)','J-2_(rocket_engine)','Soyuz_(spacecraft)','Soyuz_(rocket_family)','Space_Launch_System','Artemis_program','Artemis_II','Orion_(spacecraft)','Blue_Origin','New_Glenn','BE-4'],
 'semiconductors':['Semiconductor','Transistor','MOSFET','Bipolar_junction_transistor','Integrated_circuit','Microprocessor','Central_processing_unit','Graphics_processing_unit','Silicon','Doping_(semiconductor)','P–n_junction','Diode','CMOS','Photolithography','Semiconductor_device_fabrication','FinFET','Field-effect_transistor','Logic_gate','Digital_electronics','Random-access_memory','Dynamic_random-access_memory','Flash_memory','NAND_gate','Nvidia','TSMC','Intel','ASML_Holding','Extreme_ultraviolet_lithography'],
 'energy':['Renewable_energy','Solar_energy','Wind_power','Hydropower','Solar_power','Photovoltaics','Solar_cell','Solar_panel','Wind_turbine','Hydroelectricity','Energy_storage','Lithium-ion_battery','Battery_(electricity)','Electric_vehicle','Electric_motor','Electric_generator','Electricity_generation','Nuclear_power','Nuclear_reactor','Fossil_fuel','Energy_transition','Greenhouse_gas','Climate_change','Power_grid','Smart_grid','Pumped-storage_hydroelectricity']}

def load(dataset, out):
    source=ROOT/'datasets_preprocessed'/dataset
    path=source/'graph_ndrs_local.txt'
    meta=[]; topic_nodes={}; page=None
    with path.open() as f:
        assert int(next(f))==-1
        k=int(next(f));sizes=[int(next(f)) for _ in range(k)];m=int(next(f));off=np.r_[0,np.cumsum(sizes)]
        w=np.fromiter(islice(f,int(off[-1])),dtype=float,count=int(off[-1]))
        print('weights loaded',dataset,len(w),flush=True)
        if dataset=='Patents':
            e=np.loadtxt(f,dtype=np.int32)
            u=off[e[:,0]]+e[:,1];v=off[e[:,0]+1]+e[:,2]
            original=np.arange(len(w));layers=np.searchsorted(off[1:],original,side='right')
            for l in range(k):
                df=pd.read_csv(source/f'nodes_layer_{l}.csv')
                meta.extend(df.to_dict('records'))
            floor=math.log(6)
            topics={'citation_paths':np.flatnonzero(w>=floor)}
        else:
            wanted=set(sum(TOPICS.values(),[])); pages={}
            for df in pd.read_csv(source/'pages.csv',chunksize=500000,keep_default_na=False):
                for r in df[df.title.isin(wanted)].to_dict('records'):pages[int(r['page_id'])]=r
            rows=[]
            for l in range(k):
                for df in pd.read_csv(source/f'nodes_layer_{l}.csv',chunksize=500000):
                    for r in df[df.page_id.isin(pages)].to_dict('records'):
                        rows.append(dict(**pages[int(r['page_id'])],layer=l,parent_local_id=int(r['local_id']),gid=int(off[l]+r['local_id'])))
            rows.sort(key=lambda r:r['gid']);original=np.array([r['gid'] for r in rows],dtype=np.int64)
            keep=np.zeros(len(w),bool);keep[original]=True
            us=[];vs=[]
            for start in range(0,m,1000000):
                e=np.loadtxt(f,dtype=np.int32,max_rows=min(1000000,m-start),ndmin=2)
                a=off[e[:,0]]+e[:,1];b=off[e[:,0]+1]+e[:,2];sel=keep[a]&keep[b]
                us.extend(a[sel].tolist());vs.extend(b[sel].tolist())
                if start%10000000==0:print('scanned edges',start,'/',m,flush=True)
            u=np.searchsorted(original,us);v=np.searchsorted(original,vs)
            meta=rows;layers=np.array([r['layer'] for r in rows]);w=w[original]
            topics={name:np.array([i for i,r in enumerate(rows) if r['title'] in titles],dtype=int) for name,titles in TOPICS.items()}
            floor=2.0
    # Keep exact input adjacency. Eligibility only affects the sample selection.
    succ=csr_matrix((np.ones(len(u),np.int8),(u,v)),shape=(len(w),len(w)))
    pred=succ.transpose().tocsr()
    save(out/'source.json',dict(dataset=dataset,input=str(path),sha256=digest(path),
       nodes=int(off[-1]),edges=m,layers=k,positive_weight_floor=floor,
       input_selection='Induced union of sampled complete paths; all original edges between sampled nodes retained',
       neighborhoods='Evaluated in each sampled input, not the complete dataset',
       high_weight_rule='Patents: citation count >=5; Wikipedia: state weight >=2 (total link clicks >=2980)',
       supersedes='All three earlier accepted case studies; historical files retained'))
    return w,layers,meta,original,off,succ,pred,topics,floor

def neigh(mat,x):return mat.indices[mat.indptr[x]:mat.indptr[x+1]]

def evaluate(graph,sol,case,groups,selected_edges,records,ratio_min=0,ratio_max=float('inf'),weight_floor=0,max_page_repetitions=2):
    check=validate(graph,sol);assert check['validation_passed']
    lines=sol.read_text().splitlines();S={tuple(map(int,l.split())) for l in lines[4:] if l.strip()}
    W={(r['layer'],r['local_id']):r['weight'] for r in records}
    adj=defaultdict(set);succ=defaultdict(list)
    for l,a,b in selected_edges:
        x,y=(l,a),(l+1,b);adj[x].add(y);adj[y].add(x);succ[x].append(y)
    paths=[]
    def walk(p):
        if p[-1][0]==3:
            N=set().union(*(adj[x] for x in p));value=math.fsum(W[x] for x in p)/len(N)
            paths.append((value,p));return
        for y in succ[p[-1]]:walk(p+[y])
    for x in sorted(W):
        if x[0]==0:walk([x])
    selected_paths=[p for value,p in paths if set(p)<=S]
    best=max(v for v,p in paths)
    output=[r for r in records if (r['layer'],r['local_id']) in S]
    visited={next(iter(S))};stack=list(visited)
    while stack:
        for v in adj[stack.pop()]&S-visited:visited.add(v);stack.append(v)
    result=dict(validation=check,input_nodes=len(records),input_edges=len(selected_edges),k=4,
       input_layer_sizes=list(map(len,groups)),input_weight_ranges=[[min(W[l,j] for j in range(len(g))),max(W[l,j] for j in range(len(g)))] for l,g in enumerate(groups)],
       nodes=records,edges=selected_edges,selected_nodes=output,selected_edges=[e for e in selected_edges if (e[0],e[1]) in S and (e[0]+1,e[2]) in S],
       selected_layer_sizes=[sum(x[0]==l for x in S) for l in range(4)],complete_paths=len(selected_paths),
       best_input_path_objective=best,objective_gain_over_best_path=check['recomputed_objective']/best-1,
       minimum_selected_weight=min(W[x] for x in S),connected=len(visited)==len(S),
       solve_seconds=float(lines[1].split(':')[1]),output_source='Unmodified DPA output')
    if output and 'title' in output[0]['metadata']:
        ids=[n['metadata']['page_id'] for n in output]
        result['distinct_pages']=len(set(ids));result['max_page_repetitions']=max(ids.count(p) for p in ids)
    result['input_output_node_ratio']=len(records)/len(S)
    result['structural_pass']=bool(8<=len(S)<=12 and len(selected_paths)>1 and len(visited)==len(S) and all(W[x]>0 and W[x]>=weight_floor for x in S)
       and ratio_min<=result['input_output_node_ratio']<=ratio_max
       and result['objective_gain_over_best_path']>.03 and result.get('max_page_repetitions',1)<=max_page_repetitions)
    save(case/'result.json',result)
    return result

def main(args):
    out=args.output;out.mkdir(parents=True,exist_ok=False)
    binary=ROOT/'build/bin/greedySinglePathsNDRSParallel.exe';shutil.copy2(binary,out/'DPA.exe')
    shutil.copy2(Path(__file__),out/'search_source.py')
    save(out/'protocol.json',dict(seed=args.seed,attempts=args.attempts,max_runs=args.max_runs,
      input_nodes=[args.input_min,args.input_max],output_nodes=[8,12],minimum_paths=2,nonzero_weights=True,
      input_output_ratio=[args.ratio_min,args.ratio_max],
      max_output_page_repetitions=args.max_page_repetitions,
      output_min_weight_override=args.output_min_weight,
      seed_case=str(args.seed_case) if args.seed_case else None,
      mix_wikipedia_topics=args.mix_wikipedia_topics,
      minimum_gain_over_best_input_path=.03,threads=16,binary_sha256=digest(binary),
      selection_use='Illustrative case study, not a random-sample benchmark'))
    w,layers,meta,original,off,succ,pred,topics,floor=load(args.dataset,out)
    if args.output_min_weight is not None:floor=args.output_min_weight
    if args.mix_wikipedia_topics and args.dataset=='Wikipedia_Clickstream':
        topics={'connected_topics':np.arange(len(w))}
    seed_nodes=set()
    if args.seed_case:
        seed_result=json.loads((args.seed_case/'result.json').read_text())
        inverse={int(g):i for i,g in enumerate(original)}
        seed_nodes={inverse[n['parent_global_id']] for n in seed_result['nodes']}
    rng=np.random.default_rng(args.seed);summary=[];seen=set();runs=0;start=time.time()
    for topic,pool in topics.items():
        topic_start=runs
        eligible=np.zeros(len(w),bool)
        # Large inputs may contain lower-weight context; accepted outputs must
        # still meet the original high-weight floor. Never change node weights.
        if args.input_min>12 and args.dataset=='Patents':
            pool=np.arange(len(w))
        eligible[pool]=(w[pool]>0) if args.input_min>12 else (w[pool]>=floor)
        # A node must have eligible predecessors and successors along complete paths.
        F=eligible&(layers==0);B=eligible&(layers==3)
        for l in [1,2,3]:
            for x in pool[layers[pool]==l]:F[x]=eligible[x] and any(F[y] for y in neigh(pred,x))
        for l in [2,1,0]:
            for x in pool[layers[pool]==l]:B[x]=eligible[x] and any(B[y] for y in neigh(succ,x))
        eligible &=F&B;anchors=pool[eligible[pool]&np.isin(layers[pool],[1,2])]
        if seed_nodes and not all(eligible[x] for x in seed_nodes):continue
        print(topic,'eligible anchors',len(anchors),flush=True)
        if not len(anchors):continue
        for iteration in range(args.attempts):
            if runs>=args.max_runs:break
            if runs-topic_start>=max(1,args.max_runs//len(topics)):break
            anchor=int(rng.choice(anchors));chosen=set(seed_nodes)
            target=int(rng.integers(args.input_min,args.input_max+1))
            for _ in range(500 if args.input_min>12 else int(rng.integers(3,8))):
                if chosen and args.input_min>12:
                    middle=sorted(x for x in chosen if layers[x] in (1,2))
                    anchor=int(rng.choice(middle))
                p=[anchor];x=anchor
                while layers[x]>0:
                    ns=neigh(pred,x);ns=ns[eligible[ns]]
                    x=int(rng.choice(ns));p.insert(0,x)
                x=anchor
                while layers[x]<3:
                    ns=neigh(succ,x);ns=ns[eligible[ns]]
                    x=int(rng.choice(ns));p.append(x)
                if len(chosen|set(p))<=target:chosen.update(p)
                if len(chosen)>=target:break
            if not args.input_min<=len(chosen)<=args.input_max:continue
            key=tuple(sorted(chosen))
            if key in seen:continue
            seen.add(key)
            if args.dataset!='Patents' and args.input_min<=12:
                ids=[meta[x]['page_id'] for x in chosen]
                if max(ids.count(p) for p in ids)>2:continue
            groups=[sorted(x for x in chosen if layers[x]==l) for l in range(4)]
            remap={x:(l,j) for l,g in enumerate(groups) for j,x in enumerate(g)}
            edges=[(int(layers[x]),remap[x][1],remap[int(y)][1]) for x in sorted(chosen) for y in neigh(succ,x) if int(y) in chosen]
            case=out/f'case_{runs:05d}';case.mkdir();graph=case/'graph_ndrs_local.txt'
            with graph.open('x') as f:
                f.write('\n'.join(map(str,[-1,4,*map(len,groups),len(edges)]))+'\n')
                for g in groups:np.savetxt(f,w[g],fmt='%.17g')
                np.savetxt(f,edges,fmt='%d')
            records=[]
            for l,g in enumerate(groups):
                for j,x in enumerate(g):records.append(dict(layer=l,local_id=j,parent_local_id=int(original[x]-off[l]),
                    parent_global_id=int(original[x]),weight=float(w[x]),metadata=meta[x]))
            with (case/'run.log').open('x') as f:
                subprocess.run([str(out/'DPA.exe'),'-i',str(graph),'-o',str(case/'solution.txt')],
                    env=dict(os.environ,OMP_NUM_THREADS='16',OMP_DYNAMIC='FALSE',OMP_WAIT_POLICY='PASSIVE'),
                    stdout=f,stderr=subprocess.STDOUT,timeout=30,check=True)
            r=evaluate(graph,case/'solution.txt',case,groups,edges,records,
                args.ratio_min,args.ratio_max,floor,args.max_page_repetitions)
            summary.append(dict(case=case.name,topic=topic,input_nodes=r['input_nodes'],output_nodes=len(r['selected_nodes']),
                paths=r['complete_paths'],minimum_weight=r['minimum_selected_weight'],gain=r['objective_gain_over_best_path'],
                objective=r['validation']['recomputed_objective'],passed=r['structural_pass']))
            runs+=1
            if runs%25==0:
                save(out/'summary.json',summary);print('runs',runs,'passed',sum(s['passed'] for s in summary),flush=True)
    save(out/'summary.json',summary)
    save(out/'completed.json',dict(runs=runs,passed=sum(s['passed'] for s in summary),seconds=time.time()-start))
    print('FINISHED',out,'runs',runs,'passed',sum(s['passed'] for s in summary),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--dataset',choices=['Patents','Wikipedia_Clickstream'],required=True)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--seed',type=int,default=20261121)
    p.add_argument('--attempts',type=int,default=1000);p.add_argument('--max-runs',type=int,default=300)
    p.add_argument('--input-min',type=int,default=8);p.add_argument('--input-max',type=int,default=12)
    p.add_argument('--ratio-min',type=float,default=0);p.add_argument('--ratio-max',type=float,default=100)
    p.add_argument('--max-page-repetitions',type=int,default=2)
    p.add_argument('--output-min-weight',type=float)
    p.add_argument('--seed-case',type=Path)
    p.add_argument('--mix-wikipedia-topics',action='store_true')
    main(p.parse_args())
