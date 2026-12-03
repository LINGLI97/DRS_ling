"""Differential and independent-feasibility checks for DPA/CGP hot-path changes."""
import argparse
import json
import math
import os
from pathlib import Path
import random
import subprocess
import tempfile
from fullgraph_12h import ROOT,validate

METHODS={'DPA':'greedySinglePathsNDRS','CGP':'CGPNDRS'}


def solve(binary,graph,output,threads):
    p=subprocess.run([str(binary),'-i',str(graph),'-o',str(output)],
        env=dict(os.environ,OMP_NUM_THREADS=str(threads),OMP_DYNAMIC='FALSE'),
        capture_output=True,text=True,timeout=120,check=True)
    checked=validate(graph,output)
    assert checked['validation_passed'],(binary,graph,checked)
    lines=output.read_text().splitlines()
    return sorted(lines[4:]),checked['recomputed_objective']


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--report',type=Path);args=parser.parse_args()
    frozen=ROOT/'build/ndrs-bench/fullgraph12h-20261009-040510/source/build/bin'
    rng=random.Random(20261011);comparisons=0;repeatability_checks=0
    with tempfile.TemporaryDirectory(prefix='dpa-cgp-regression-') as directory:
        tmp=Path(directory);graphs=[]
        for dataset in ['CFD','AML','Patents','Wikipedia_Clickstream','XBlock-ETH']:
            for i in range(5):graphs.append(ROOT/'datasets_preprocessed/samples_20261009'/dataset/f'sample_{i:03d}.txt')
        for i in range(60):
            layers=rng.randrange(2,6);sizes=[rng.randrange(2,10) for _ in range(layers)]
            edges=[(l,u,v) for l in range(layers-1) for u in range(sizes[l]) for v in range(sizes[l+1])
                   if (u==0 and v==0) or rng.random()<.25]
            # Include tied weights, isolated/dead branches, unequal layer widths.
            weights=[1.0+rng.randrange(5)*1e-13 if i%4==0 else 1.0 if i%4==1 else float(rng.randrange(1,8)) if i%4==2 else rng.random()+.01
                     for _ in range(sum(sizes))]
            g=tmp/f'random{i}.txt';g.write_text('\n'.join(map(str,[-1,layers,*sizes,len(edges),*weights]))+'\n'+''.join(f'{l} {u} {v}\n' for l,u,v in edges));graphs.append(g)
        for i,graph in enumerate(graphs):
            for method,stem in METHODS.items():
                old=solve(frozen/(stem+'.exe'),graph,tmp/'old.txt',1)
                for suffix,threads in [('',1),('Parallel',1),('Parallel',16)]:
                    name=stem+suffix+'.exe'
                    new=solve(ROOT/'build/bin'/name,graph,tmp/'new.txt',threads)
                    assert math.isclose(old[1],new[1],rel_tol=1e-7,abs_tol=1e-10),(graph,method,threads,old,new)
                    if old[0]!=new[0]:
                        raise AssertionError((graph,method,threads,'canonical selected nodes changed',old,new))
                    comparisons+=1
            if (i+1)%10==0:print(json.dumps(dict(graphs=i+1,comparisons=comparisons)),flush=True)
        # Previously exhibited schedule-dependent objectives in old parallel DPA.
        for graph in [graphs[21],graphs[25],graphs[26]]:
            for method,stem in METHODS.items():
                expected=solve(frozen/(stem+'.exe'),graph,tmp/'old.txt',1)
                for _ in range(10):
                    actual=solve(ROOT/'build/bin'/(stem+'Parallel.exe'),graph,tmp/'new.txt',16)
                    assert actual==expected,(graph,method,'non-repeatable result')
                    repeatability_checks+=1
    report=dict(graphs=len(graphs),comparisons=comparisons,all_validated=True,
                all_objectives_equal=True,all_selected_nodes_equal=True,oracle='frozen serial',
                repeatability_checks=repeatability_checks)
    if args.report:args.report.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report),flush=True)


if __name__=='__main__':main()
