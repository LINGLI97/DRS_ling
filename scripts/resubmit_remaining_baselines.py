"""Recover validated cases to a different result filesystem and submit once."""
import argparse
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from fullgraph_12h import save, digest
from simple_baselines_dlc import request, submit_once


def prepare(source, batch):
    if (batch/'manifest.json').exists():
        return json.loads((batch/'manifest.json').read_text())
    batch.mkdir(parents=True, exist_ok=True)
    shutil.copytree(source/'frozen', batch/'frozen', dirs_exist_ok=True)
    shutil.copy2(__file__, batch/'recovery_runner.py')
    manifest = json.loads((source/'manifest.json').read_text())
    for name, expected in manifest['runner_hashes'].items():
        assert digest(batch/'frozen'/name) == expected
    checked = {}
    for case in manifest['cases']:
        binary = batch/'frozen'/Path(case['binary']).name
        if binary not in checked:
            checked[binary] = digest(binary)
        assert checked[binary] == case['binary_sha256']
        case['binary'] = str(binary)
    carried = []
    for case in manifest['cases']:
        folder = source/'results'/case['key']
        result = folder/'result.json'
        if not result.exists():
            continue
        row = json.loads(result.read_text())
        if row.get('status') == 'finished' and row.get('validation_passed'):
            shutil.copytree(folder, batch/'results'/case['key'], dirs_exist_ok=True)
            carried.append(case['key'])
    manifest['recovery'] = dict(source=str(source), carried_results=carried,
        created_utc=datetime.now(timezone.utc).isoformat(),
        note='Validated results retained with original timing and host provenance; remaining cases run on replacement nodes.')
    save(batch/'manifest.json', manifest)
    print('carried', len(carried), 'remaining', len(manifest['cases'])-len(carried), flush=True)
    return manifest


def run(batch, group):
    manifest = json.loads((batch/'manifest.json').read_text())
    save(batch/(group+'.host.json'), dict(host=os.uname().nodename,
         cpu_affinity=sorted(os.sched_getaffinity(0))))
    for case in manifest['cases']:
        if case['group'] != group:
            continue
        if (batch/'results'/case['key']/'result.json').exists():
            continue
        # A storage or worker error must stop the group instead of cascading.
        subprocess.run([sys.executable, str(batch/'frozen/run_simple_baseline_batch.py'),
            'worker', '--batch', str(batch), '--key', case['key']], check=True)
    save(batch/(group+'.completed.json'), dict(worker_failures=[]))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['submit', 'run'])
    parser.add_argument('--source', type=Path)
    parser.add_argument('--batch', required=True, type=Path)
    parser.add_argument('--group')
    args = parser.parse_args()
    batch = args.batch.resolve()
    if args.action == 'run':
        run(batch, args.group)
    else:
        manifest = prepare(args.source.resolve(), batch)
        for group in manifest['groups']:
            command = 'export PYTHONPATH=' + shlex.quote(str(batch/'frozen')) + '; ' + shlex.join([
                'python3', str(batch/'recovery_runner.py'), 'run', '--batch', str(batch), '--group', group])
            req = request('ndrs-resume-'+group.lower().replace('_','-')+'-20261106', command)
            submit_once(batch, group, req)
