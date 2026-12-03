"""Compare optimized SNP and its diagnostic baseline to frozen corrected SNP."""
import json
import math
import os
from pathlib import Path
import random
import subprocess
import tempfile
from fullgraph_12h import ROOT,validate
from test_snp_correctness import write_cancellation_case,write_empty_selection_case


def main():
    rng=random.Random(1010);checked=0
    frozen=ROOT/'build/ndrs-bench/snpfix-20261010-014825/bin'
    with tempfile.TemporaryDirectory(prefix='snp-checkpoints-') as directory:
        tmp=Path(directory);graphs=[]
        for dataset in ['CFD','AML','Patents','Wikipedia_Clickstream','XBlock-ETH']:
            for i in range(2):graphs.append(ROOT/'datasets_preprocessed/samples_20261009'/dataset/f'sample_{i:03d}.txt')
        for i in range(30):
            layers=rng.randrange(2,6);sizes=[rng.randrange(2,9) for _ in range(layers)]
            edges=[(l,u,v) for l in range(layers-1) for u in range(sizes[l]) for v in range(sizes[l+1])
                   if (u==0 and v==0) or rng.random()<.3]
            weights=[1.0 if i%2==0 else rng.random() for _ in range(sum(sizes))]
            graph=tmp/f'random{i}.txt';graph.write_text('\n'.join(map(str,[-1,layers,*sizes,len(edges),*weights]))+'\n'+''.join(f'{l} {u} {v}\n' for l,u,v in edges));graphs.append(graph)
        a=tmp/'cancellation.txt';write_cancellation_case(a,unreachable=500);graphs.append(a)
        a=tmp/'empty.txt';write_empty_selection_case(a);graphs.append(a)
        for i,graph in enumerate(graphs):
            for variant,suffix in [('serial',''),('parallel','Parallel')]:
                expected=None
                for mode in ['frozen','baseline','optimized']:
                    binary=frozen/f'CFD_SNP_{variant}.exe' if mode=='frozen' else ROOT/'build/bin'/f'greedyPeelingNDRS{suffix}.exe'
                    env=dict(os.environ,OMP_NUM_THREADS='16',OMP_DYNAMIC='FALSE')
                    env.pop('SNP_BASELINE_COPY',None)
                    if mode=='baseline':env['SNP_BASELINE_COPY']='1'
                    output=tmp/f'{i}-{variant}-{mode}.txt'
                    subprocess.run([str(binary),'-i',str(graph),'-o',str(output)],env=env,capture_output=True,text=True,check=True,timeout=120)
                    result=validate(graph,output);assert result['validation_passed'],(graph,variant,mode,result)
                    lines=output.read_text().splitlines();actual=(lines[3],sorted(lines[4:]),float(lines[0].split(':')[1]))
                    if expected is None:expected=actual
                    else:
                        assert actual[:2]==expected[:2] and math.isclose(actual[2],expected[2],rel_tol=1e-10,abs_tol=1e-12),(graph,variant,mode,actual,expected)
                        checked+=1
            if (i+1)%10==0:print(json.dumps(dict(graphs=i+1,comparisons=checked)),flush=True)
    print(json.dumps(dict(graphs=len(graphs),comparisons=checked,identical=True,all_validated=True)),flush=True)


if __name__=='__main__':main()
