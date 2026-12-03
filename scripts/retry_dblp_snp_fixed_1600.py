"""Freeze the corrected parallel SNP for a DBLP 1600 GiB DLC retry."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil

from fullgraph_12h import ROOT, digest, save
from retry_snp_correctness import submit, status


def prepare(parent):
    parent = parent.resolve()
    old = json.loads((parent / 'manifest.json').read_text())
    key = 'DBLP_SNP_parallel'
    case = dict(next(c for c in old['cases'] if c['key'] == key))
    dataset = dict(old['datasets']['DBLP'])
    assert dataset['memory_gib'] == 1600
    assert digest(dataset['path']) == dataset['sha256']
    request = json.loads((parent / (key + '.request.json')).read_text())
    assert request['JobSpecs'][0]['ResourceConfig'] == {
        'CPU': '16', 'GPU': '0', 'Memory': '1600Gi'}
    stamp = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')
    batch = ROOT / 'build/ndrs-bench' / ('dblp-snpfix1600-' + stamp)
    batch.mkdir(parents=True, exist_ok=False)
    (batch / 'bin').mkdir()
    source = batch / 'source'
    source.mkdir()
    for directory in ('src', 'include'):
        shutil.copytree(ROOT / directory, source / directory)
    shutil.copy2(ROOT / 'Makefile', source / 'Makefile')
    shutil.copy2(parent / 'runner.py', batch / 'runner.py')
    binary = batch / 'bin' / (key + '.exe')
    shutil.copy2(ROOT / 'build/bin/greedyPeelingNDRSParallel.exe', binary)
    case.update(binary=str(binary), binary_sha256=digest(binary))
    manifest = dict(old, created_utc=stamp, cases=[case],
                    datasets={'DBLP': dataset}, retry_of=str(parent),
                    source_manifest_sha256=digest(parent / 'manifest.json'),
                    runner_sha256=digest(batch / 'runner.py'),
                    source_sha256={str(p.relative_to(source)): digest(p)
                                   for p in source.rglob('*') if p.is_file()},
                    input_scope='Complete preprocessed DBLP graph',
                    resource_note='One corrected SNP parallel job: CPU=16, GPU=0, memory=1600Gi; 12-hour case limit.',
                    retry_reason='User-requested corrected-binary retry. Previous parallel binary was killed near 1600 GiB; numeric fix does not resolve shadow materialization memory growth.')
    assert manifest['wall_seconds'] == 43200
    save(batch / 'manifest.json', manifest)
    print(batch, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('prepare', 'submit', 'status'))
    parser.add_argument('path', type=Path)
    args = parser.parse_args()
    {'prepare': prepare, 'submit': submit, 'status': status}[args.action](args.path)
