"""Same-machine, pinned 16-CPU full-graph old/new comparison; independent validation."""
import hashlib
import json
import os
from pathlib import Path
import random
import re
import statistics
import subprocess
import tempfile
import time
from fullgraph_12h import ROOT, validate
from test_dpa_cgp_optimizations import METHODS, solve


def main():
    frozen=ROOT/'build/ndrs-bench/fullgraph12h-20261009-040510/source/build/bin'
    cpus=sorted(os.sched_getaffinity(0))[:16]
    os.sched_setaffinity(0,cpus)
    env=dict(os.environ,OMP_NUM_THREADS='16',OMP_DYNAMIC='FALSE',
             OMP_PROC_BIND='TRUE',OMP_PLACES='cores',NDRS_BENCH_PHASES='1')
    rows=[]; hashes={}
    cases=[(d,m,v,r) for d in ['CFD','AML'] for m in METHODS for v in ['old','new'] for r in range(3)]
    random.Random(20261010).shuffle(cases)
    with tempfile.TemporaryDirectory(prefix='dpa-cgp-bench-') as directory:
        tmp=Path(directory);canonical={}
        for dataset,method,version,repeat in cases:
            graph=ROOT/'datasets_preprocessed'/dataset/'graph_ndrs_local.txt'
            key=(dataset,method)
            if key not in canonical:
                canonical[key]=solve(frozen/(METHODS[method]+'.exe'),graph,tmp/'oracle.txt',1)
            binary=(frozen if version=='old' else ROOT/'build/bin')/(METHODS[method]+'Parallel.exe')
            hashes[str(binary)]=hashlib.sha256(binary.read_bytes()).hexdigest()
            start=time.monotonic()
            p=subprocess.run([str(binary),'-i',str(graph),'-o',str(tmp/'solution.txt')],
                             env=env,capture_output=True,text=True,timeout=300,check=True)
            wall=time.monotonic()-start
            checked=validate(graph,tmp/'solution.txt')
            assert checked['validation_passed'],checked
            same=sorted((tmp/'solution.txt').read_text().splitlines()[4:])==canonical[key][0]
            if version=='new':assert same,(dataset,method,'not canonical')
            phases={m[1]:float(m[2]) for m in re.finditer(r'NDRS_PHASE (\w+) ([\d.e+-]+)',p.stderr+p.stdout)}
            row=dict(dataset=dataset,method=method,version=version,repeat=repeat,wall_seconds=wall,
                     canonical_nodes=same,**checked)
            for label in ['build','query']:
                row[label+'_seconds']=phases[label+'_end']-phases[label+'_start']
            rows.append(row)
            print(json.dumps(row),flush=True)
    summary=[]
    for dataset in ['CFD','AML']:
        for method in METHODS:
            med={v:statistics.median(r['query_seconds'] for r in rows if
                 r['dataset']==dataset and r['method']==method and r['version']==v) for v in ['old','new']}
            summary.append(dict(dataset=dataset,method=method,old_seconds=med['old'],
                                new_seconds=med['new'],speedup=med['old']/med['new']))
    report=dict(cpus=cpus,threads=16,repeats=3,binary_sha256=hashes,rows=rows,summary=summary)
    (ROOT/'build/dpa_cgp_benchmark.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(summary,indent=2),flush=True)


if __name__=='__main__':main()
