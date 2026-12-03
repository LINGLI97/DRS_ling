"""Retry only verified memory-killed fullgraph configurations at 1600 GiB.

The original batch and results remain untouched.  Binaries are copied byte-for-byte.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shlex
import shutil
import subprocess

from fullgraph_12h import ROOT, digest, save, sanitized
from submit_ndrs_dlc import CLI, REGION

MEMORY_GIB = 1600
OLD_MEMORY_GIB = 768
CASE_KEYS = (
    'Wikipedia_Clickstream_DPA_serial',
    'Wikipedia_Clickstream_DPA_parallel',
    'DBLP_SNP_serial',
    'DBLP_SNP_parallel',
)


def prepare(parent):
    parent = parent.resolve()
    old = json.loads((parent/'manifest.json').read_text())
    cases_by_key = {case['key']: case for case in old['cases']}
    assert len(old['cases']) == 54 and old['wall_seconds'] == 43200
    assert set(CASE_KEYS) <= cases_by_key.keys()
    for key in CASE_KEYS:
        row = json.loads((parent/'results'/key/'result.json').read_text())
        spec = old['datasets'][row['dataset']]
        assert row['key'] == key and row['status'] == 'process_error'
        assert row['returncode'] == -9 and not row['timed_out']
        assert row['peak_rss_bytes'] >= (OLD_MEMORY_GIB - 1)*1024**3
        assert spec['memory_gib'] == OLD_MEMORY_GIB
        assert (parent/(key+'.request.json')).exists()
        case = cases_by_key[key]
        assert digest(case['binary']) == case['binary_sha256']
        assert digest(spec['path']) == spec['sha256']

    stamp = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')
    batch = ROOT/'build/ndrs-bench'/('oom1600-'+stamp)
    batch.mkdir(parents=True, exist_ok=False)
    shutil.copy2(parent/'runner.py', batch/'runner.py')
    assert digest(batch/'runner.py') == old['runner_sha256']
    (batch/'bin').mkdir()

    cases = []
    for key in CASE_KEYS:
        case = dict(cases_by_key[key])
        original = Path(case['binary'])
        binary = batch/'bin'/original.name
        if not binary.exists(): shutil.copy2(original, binary)
        assert digest(binary) == case['binary_sha256']
        case['binary'] = str(binary)
        cases.append(case)
    datasets = {name: dict(old['datasets'][name], memory_gib=MEMORY_GIB)
                for name in {case['dataset'] for case in cases}}
    manifest = dict(old, cases=cases, datasets=datasets,
                    retry_of=str(parent), source_manifest_sha256=digest(parent/'manifest.json'),
                    memory_request_gib=MEMORY_GIB,
                    retry_reason='Original cases exited SIGKILL near the 768 GiB RSS limit; OOM inferred, not proven.',
                    resource_note='Four independent 16-CPU, GPU=0 jobs; original threads and 43200-second per-case limit unchanged.')
    save(batch/'manifest.json', manifest)
    (batch/'README.md').write_text(
        '# 1600 GiB memory retry\n\n'
        f'Original batch: `{parent}`. Only four SIGKILL cases close to the previous 768 GiB limit are retried.\n\n'
        'Input files, binaries, CPU count, threads and per-configuration 12-hour wall limit are unchanged. '
        'Each configuration has its own DLC task. Results are not pooled with original timing comparisons '
        'because the memory resource differs. A larger limit does not guarantee completion.\n')
    print(batch, flush=True)


def submit(batch):
    batch = batch.resolve()
    manifest = json.loads((batch/'manifest.json').read_text())
    parent = Path(manifest['retry_of'])
    assert manifest['memory_request_gib'] == MEMORY_GIB
    assert len(manifest['cases']) == len(CASE_KEYS)
    jobs_file = batch/'jobs.json'
    jobs = json.loads(jobs_file.read_text()) if jobs_file.exists() else []
    for case in manifest['cases']:
        key = case['key']
        if any(job['key'] == key for job in jobs): continue
        pending = batch/(key+'.submitting.json')
        if pending.exists(): raise RuntimeError('Ambiguous prior submission; inspect DLC: '+key)
        request = json.loads((parent/(key+'.request.json')).read_text())
        assert request['JobSpecs'][0]['ResourceConfig'] == {'CPU':'16','GPU':'0','Memory':'768Gi'}
        request['DisplayName'] = 'ndrs-oom1600-'+key[:32]+'-'+batch.name[-6:]
        request['JobSpecs'][0]['ResourceConfig']['Memory'] = str(MEMORY_GIB)+'Gi'
        request['UserCommand'] = shlex.join([
            'python3', str(batch/'runner.py'), 'worker', '--batch', str(batch), '--keys', key])
        save(pending, request)
        proc = subprocess.run([CLI,'pai-dlc','CreateJob','--region',REGION,
                               '--body',json.dumps(request)],capture_output=True,text=True,timeout=120)
        (batch/(key+'.submission.log')).write_text(sanitized(proc.stdout+'\n'+proc.stderr))
        if proc.returncode:
            raise RuntimeError('DLC rejected submission for '+key+'; inspect its submission.log')
        job = {'key':key,'keys':[key],'job_id':json.loads(proc.stdout)['JobId']}
        jobs.append(job);save(jobs_file,jobs);pending.rename(batch/(key+'.request.json'))
        print(json.dumps(job),flush=True)


def status(batch):
    batch = batch.resolve()
    manifest = json.loads((batch/'manifest.json').read_text())
    jobs = json.loads((batch/'jobs.json').read_text())
    assert len(manifest['cases']) == len(CASE_KEYS) == len(jobs)
    for job in jobs:
        proc = subprocess.run([CLI,'pai-dlc','GetJob','--region',REGION,
                               '--JobId',job['job_id']],capture_output=True,text=True,timeout=60)
        remote = json.loads(proc.stdout) if proc.returncode == 0 else {}
        result = batch/'results'/job['key']/'result.json'
        row = json.loads(result.read_text()) if result.exists() else None
        print(json.dumps({'key':job['key'],'job_id':job['job_id'],
                          'dlc_status':remote.get('Status','query_error'),
                          'case_status':row['status'] if row else 'pending',
                          'validation_passed':row.get('validation_passed') if row else None,
                          'peak_rss_gib':round(row['peak_rss_bytes']/1024**3,2) if row else None},
                         ensure_ascii=False),flush=True)


def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=('prepare','submit','status'))
    p.add_argument('path',type=Path,help='Original batch for prepare; retry batch for submit')
    a=p.parse_args()
    if a.action == 'prepare': prepare(a.path)
    elif a.action == 'submit': submit(a.path)
    else: status(a.path)


if __name__ == '__main__': main()
