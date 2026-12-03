"""Bounded local compatibility checks; not a formal comparative experiment."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
from fullgraph_12h import validate

ROOT = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument('dataset',type=Path)
args = ap.parse_args()
root = args.dataset.resolve()
out = root/'smoke_checks'
out.mkdir(exist_ok=False)
report = {}
for method,binary in [('RRP','RRPNDRSParallel.exe'),('DPA','dynSinglePathNDRSParallel.exe')]:
    binary = ROOT/'build/bin'/binary
    output = out/(method+'.txt')
    command = [str(binary),'-i',str(root/'graph_ndrs_local.txt'),'-o',str(output)]
    start = time.monotonic()
    try:
        with (out/(method+'.log')).open('w') as log:
            completed = subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,timeout=120,
                env=dict(os.environ,OMP_NUM_THREADS='16',OMP_DYNAMIC='FALSE',OMP_WAIT_POLICY='PASSIVE'))
        item = dict(exit_code=completed.returncode,wall_seconds=time.monotonic()-start,
                    binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),threads=16)
        if completed.returncode==0:
            item['validation'] = validate(root/'graph_ndrs_local.txt',output)
        report[method] = item
    except subprocess.TimeoutExpired:
        report[method] = dict(status='smoke_check_timeout',limit_seconds=120)
    print(method,json.dumps(report[method]),flush=True)
(out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
