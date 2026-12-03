"""Freeze and rerun the two invalid full-graph SNP cases with the fixed binaries."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shlex
import shutil
import subprocess

from fullgraph_12h import ROOT, digest, save, sanitized
from submit_ndrs_dlc import CLI, REGION


CASE_KEYS = ('AML_SNP_parallel', 'Patents_SNP_parallel')


def prepare(parent, case_keys=CASE_KEYS):
    parent = parent.resolve()
    previous = json.loads((parent/'manifest.json').read_text())
    by_key = {row['key']: row for row in previous['cases']}
    if not case_keys or len(set(case_keys)) != len(case_keys):
        raise ValueError('Expected unique SNP case keys')
    for key in case_keys:
        row = by_key[key]
        assert row['method'] == 'SNP' and row['dataset'] != 'DBLP'
        assert (parent/'results'/key/'result.json').exists(), 'Original case still pending'
        assert digest(previous['datasets'][row['dataset']]['path']) == previous['datasets'][row['dataset']]['sha256']

    subprocess.run(['make', '-j4', 'build/bin/greedyPeelingNDRS.exe',
                    'build/bin/greedyPeelingNDRSParallel.exe'], cwd=ROOT, check=True)

    stamp = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')
    batch = ROOT/'build/ndrs-bench'/('snpfix-'+stamp)
    batch.mkdir(parents=True, exist_ok=False)
    shutil.copy2(parent/'runner.py', batch/'runner.py')
    (batch/'bin').mkdir()
    source = batch/'source'
    source.mkdir()
    for directory in ('src', 'include'):
        shutil.copytree(ROOT/directory, source/directory)
    shutil.copy2(ROOT/'Makefile', source/'Makefile')

    cases = []
    for key in case_keys:
        row = dict(by_key[key])
        suffix = 'Parallel' if row['variant'] == 'parallel' else ''
        binary = ROOT/'build/bin'/('greedyPeelingNDRS'+suffix+'.exe')
        frozen = batch/'bin'/f'{key}.exe'
        shutil.copy2(binary, frozen)
        row.update(binary=str(frozen), binary_sha256=digest(frozen))
        cases.append(row)
    datasets = {row['dataset']: previous['datasets'][row['dataset']] for row in cases}
    manifest = dict(previous, cases=cases, datasets=datasets, created_utc=stamp,
                    input_scope='Selected complete preprocessed graphs; DBLP excluded',
                    retry_of=str(parent), source_manifest_sha256=digest(parent/'manifest.json'),
                    source_sha256={str(path.relative_to(source)): digest(path)
                                   for directory in ('src', 'include')
                                   for path in (source/directory).rglob('*') if path.is_file()},
                    runner_sha256=digest(batch/'runner.py'),
                    note='Selected SNP cases rerun with corrected numeric accumulation, nonempty selection, and independently recomputed objective; original results preserved.')
    save(batch/'manifest.json', manifest)
    print(batch, flush=True)


def submit(batch):
    batch = batch.resolve()
    manifest = json.loads((batch/'manifest.json').read_text())
    parent = Path(manifest['retry_of'])
    jobs_path = batch/'jobs.json'
    jobs = json.loads(jobs_path.read_text()) if jobs_path.exists() else []
    for row in manifest['cases']:
        key = row['key']
        if any(job['key'] == key for job in jobs):
            continue
        pending = batch/(key+'.submitting.json')
        if pending.exists():
            raise RuntimeError('Submission state is ambiguous for '+key)
        assert digest(row['binary']) == row['binary_sha256']
        request = json.loads((parent/(key+'.request.json')).read_text())
        assert request['JobSpecs'][0]['ResourceConfig']['GPU'] == '0'
        request['DisplayName'] = 'ndrs-snpfix-'+key+'-'+batch.name[-6:]
        request['UserCommand'] = shlex.join([
            'python3', str(batch/'runner.py'), 'worker', '--batch', str(batch), '--keys', key])
        save(pending, request)
        proc = subprocess.run([CLI, 'pai-dlc', 'CreateJob', '--region', REGION,
                               '--body', json.dumps(request)], capture_output=True,
                              text=True, timeout=120)
        (batch/(key+'.submission.log')).write_text(sanitized(proc.stdout+'\n'+proc.stderr))
        if proc.returncode:
            raise RuntimeError('DLC rejected '+key+'; inspect submission log')
        job = dict(key=key, job_id=json.loads(proc.stdout)['JobId'])
        jobs.append(job)
        save(jobs_path, jobs)
        pending.rename(batch/(key+'.request.json'))
        print(json.dumps(job), flush=True)


def status(batch):
    batch = batch.resolve()
    for job in json.loads((batch/'jobs.json').read_text()):
        proc = subprocess.run([CLI, 'pai-dlc', 'GetJob', '--region', REGION,
                               '--JobId', job['job_id']], capture_output=True,
                              text=True, timeout=60)
        state = json.loads(proc.stdout).get('Status') if proc.returncode == 0 else 'query_error'
        result = batch/'results'/job['key']/'result.json'
        row = json.loads(result.read_text()) if result.exists() else {}
        print(json.dumps(dict(key=job['key'], job_id=job['job_id'],
                              dlc_status=state, case_status=row.get('status', 'pending'),
                              validation_passed=row.get('validation_passed'))), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('prepare', 'submit', 'status'))
    parser.add_argument('path', type=Path)
    parser.add_argument('--keys', nargs='+', help='Explicit SNP cases for prepare; DBLP excluded')
    arguments = parser.parse_args()
    if arguments.action == 'prepare':
        prepare(arguments.path, tuple(arguments.keys) if arguments.keys else CASE_KEYS)
    else:
        if arguments.keys:
            parser.error('--keys is only valid for prepare')
        {'submit': submit, 'status': status}[arguments.action](arguments.path)
