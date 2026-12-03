"""Differential regression: deletion checkpoints versus original set snapshots."""
import json
import math
import os
from pathlib import Path
import random
import subprocess
import tempfile
from fullgraph_12h import ROOT, validate


def run(binary,graph,output,k):
    proc=subprocess.run([str(binary),'-i',str(graph),'-o',str(output),'-k',str(k)],
        env=dict(os.environ,OMP_NUM_THREADS='16',OMP_DYNAMIC='FALSE'),
        capture_output=True,text=True,timeout=90,check=True)
    if not output.exists():
        assert 'No solution found' in proc.stdout,proc.stdout
        return None
    lines=output.read_text().splitlines()
    return float(lines[0].split(':',1)[1]),lines[3],sorted(lines[4:])


def main():
    baseline=ROOT/'build/ndrs-bench/fullgraph12h-20261009-040510/source/build/bin'
    rng=random.Random(20261010);count=0;valid=0;no_solution=0;invalid=0
    with tempfile.TemporaryDirectory(prefix='slp-checkpoints-') as directory:
        tmp=Path(directory);graphs=[]
        for dataset in ['CFD','AML','Patents','Wikipedia_Clickstream','XBlock-ETH']:
            for i in range(5):
                graphs.append(ROOT/'datasets_preprocessed/samples_20261009'/dataset/f'sample_{i:03d}.txt')
        for i in range(120):
            layers=rng.randrange(2,6);sizes=[rng.randrange(1,16) for _ in range(layers)]
            edges=[(l,u,v) for l in range(layers-1) for u in range(sizes[l]) for v in range(sizes[l+1])
                   if (u==0 and v==0) or rng.random()<.25]
            weights=[1.0 if i%3==0 else float(rng.randrange(0,8)) if i%3==1 else rng.random()
                     for _ in range(sum(sizes))]
            graph=tmp/f'graph{i}.txt'
            graph.write_text('\n'.join(map(str,[-1,layers,*sizes,len(edges),*weights]))+'\n'+
                             ''.join(f'{l} {u} {v}\n' for l,u,v in edges))
            graphs.append(graph)
        for i,graph in enumerate(graphs):
            k=[1,5,10][i%3]
            for suffix in ['', 'Parallel']:
                name='SLPNDRS'+suffix+'.exe';a=tmp/'old.txt';b=tmp/'new.txt'
                # Separate output names prevent stale outputs after a no-solution return.
                a=tmp/f'old-{i}-{suffix}.txt';b=tmp/f'new-{i}-{suffix}.txt'
                old=run(baseline/name,graph,a,k);new=run(ROOT/'build/bin'/name,graph,b,k)
                assert (old is None)==(new is None),(graph,suffix,k,old,new)
                if old is not None:
                    assert old[1:]==new[1:] and math.isclose(old[0],new[0],rel_tol=1e-10,abs_tol=1e-12),(graph,suffix,k,old,new)
                    try: checked=validate(graph,b)['validation_passed']
                    except (AssertionError,ValueError):checked=False
                    if checked:valid+=1
                    else:invalid+=1
                else:no_solution+=1
                count+=1
            if (i+1)%25==0:print(json.dumps(dict(graphs=i+1,comparisons=count)),flush=True)
    print(json.dumps(dict(comparisons=count,identical=True,validated=valid,
                          baseline_and_new_no_solution=no_solution,
                          baseline_and_new_invalid=invalid)),flush=True)


if __name__=='__main__':main()
