"""Evaluate frozen WRP/RRP on five full graphs and the paper's selected cohorts."""
import argparse
import csv
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import time
from datetime import datetime, timezone
from fullgraph_12h import ROOT, digest, validate

DATASETS = ['CFD', 'AML', 'Patents', 'Wikipedia_Clickstream', 'XBlock-ETH']
METHODS = ['WRP', 'RRP']


def save(path, value):
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, indent=2) + '\n')
    temporary.replace(path)


def report(batch, records):
    rows = []
    for family, expected in [('full', 1), ('selected500', 500)]:
        for dataset in DATASETS:
            for method in METHODS:
                group = [r for r in records if (r['family'], r['dataset'], r['method']) ==
                         (family, dataset, method)]
                valid = [r for r in group if r['status'] == 'finished']
                rows.append(dict(family=family, dataset=dataset, method=method,
                    completed=len(group), valid=len(valid), expected=expected,
                    mean_solve_seconds=statistics.fmean(r['solve_seconds'] for r in valid) if valid else None,
                    mean_objective=statistics.fmean(r['recomputed_objective'] for r in valid) if valid else None,
                    status='finished' if len(valid) == expected else 'incomplete'))
    save(batch/'summary.json', rows)
    with (batch/'summary.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
    lines = ['# WRP / RRP: 16-thread evaluation', '',
             'One run per configuration; solve time excludes input loading and validation.',
             'Small graphs are the previously selected cohorts; means are arithmetic means.', '']
    for family, heading in [('full', 'Full graphs'), ('selected500', 'Selected 500 subgraphs')]:
        lines += ['## '+heading, '', '| Dataset | Method | Valid/expected | Solve time (s) | Objective value | Status |',
                  '|---|---|---:|---:|---:|---|']
        for r in rows:
            if r['family'] != family: continue
            duration = f"{r['mean_solve_seconds']:.9f}" if r['mean_solve_seconds'] is not None else '—'
            objective = f"{r['mean_objective']:.9f}" if r['mean_objective'] is not None else '—'
            lines.append(f"| {r['dataset']} | {r['method']} | {r['valid']}/{r['expected']} | {duration} | {objective} | {r['status']} |")
        lines.append('')
    (batch/'tables.md').write_text('\n'.join(lines)+'\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch', type=Path, required=True)
    parser.add_argument('--binary-dir', type=Path, required=True)
    args = parser.parse_args()
    batch = args.batch.resolve(); batch.mkdir(parents=True, exist_ok=False)
    frozen = batch/'frozen'; frozen.mkdir(); (batch/'solutions').mkdir()
    affinity = sorted(os.sched_getaffinity(0))[:16]
    if len(affinity) != 16: raise RuntimeError('Need 16 available CPUs')
    os.sched_setaffinity(0, affinity)
    env = dict(os.environ, OMP_NUM_THREADS='16', OMP_DYNAMIC='FALSE',
               OMP_PROC_BIND='close', OMP_PLACES='cores', OMP_WAIT_POLICY='PASSIVE', NDRS_BENCH_PHASES='1')
    binaries = {}
    for method in METHODS:
        target = frozen/f'{method}NDRSParallel.exe'
        shutil.copy2(args.binary_dir/target.name, target)
        binaries[method] = dict(path=str(target), sha256=digest(target))
    for source in [ROOT/'src/simpleBaselines.cpp', ROOT/'include/simpleBaselines.h', Path(__file__), ROOT/'scripts/fullgraph_12h.py']:
        shutil.copy2(source, frozen/source.name)
    inputs = []; selections = {}
    for dataset in DATASETS:
        path = ROOT/'datasets_preprocessed'/dataset/'graph_ndrs_local.txt'
        inputs.append(dict(family='full', dataset=dataset, sample_id=None, path=str(path), sha256=digest(path)))
    for dataset in DATASETS:
        base = Path('/mnt/workspace/ling_cpfs/DRS_ling/ndrs-bench')
        cohort = 'dpa-conditioned-new-20261014-004500' if dataset == 'Patents' else 'conditioned-three-all-20261014-155900'
        if dataset == 'Wikipedia_Clickstream':
            base = Path('/mnt/spark/ling/DRS_ling/ndrs-bench'); cohort = 'wiki-conditioned-quality-time-20261108'
        selected = base/cohort/'selected'/dataset
        manifest = json.loads((selected/'manifest.json').read_text())
        assert len(manifest['rows']) == 500
        assert {r['selected_id'] for r in manifest['rows']} == set(range(500))
        selections[dataset] = dict(path=str(selected/'manifest.json'), sha256=digest(selected/'manifest.json'),
                                   rule=manifest.get('selection_rule'), warning=manifest.get('warning'))
        for row in sorted(manifest['rows'], key=lambda r:r['selected_id']):
            path = selected/f"sample_{row['selected_id']:03d}.txt"
            assert digest(path) == row['sha256'], path
            inputs.append(dict(family='selected500', dataset=dataset, sample_id=row['selected_id'],
                               candidate_id=row['candidate_id'], path=str(path), sha256=row['sha256']))
        print('Verified 500 selected inputs:', dataset, flush=True)
    save(batch/'manifest.json', dict(created_utc=datetime.now(timezone.utc).isoformat(),
        host=os.uname().nodename, cpu_affinity=affinity, threads=16, repetitions=1,
        timeout_seconds=43200, binaries=binaries, selections=selections, inputs=inputs,
        expected_runs=5010, timing='Mean solve time including algorithm preparation; excludes input loading/output/validation.'))
    records = []; report(batch, records)
    for item in inputs:
        for method in METHODS:
            key = f"{item['family']}_{item['dataset']}_{item['sample_id']}_{method}"
            output = batch/'solutions'/(key+'.txt')
            save(batch/'progress.json', dict(state='running', completed=len(records), total=5010,
                                           current=key, started_epoch=time.time(), pid=os.getpid()))
            record = dict(item, method=method, key=key)
            start = time.monotonic()
            try:
                process = subprocess.run([binaries[method]['path'], '-i', item['path'], '-o', str(output)],
                                         env=env, capture_output=True, timeout=43200)
                record['wall_seconds'] = time.monotonic()-start
                if process.returncode: raise RuntimeError(f'exit {process.returncode}: '+process.stderr.decode(errors='replace')[-2000:])
                with output.open() as f:
                    header = dict(next(f).strip().split(':', 1) for _ in range(4))
                phases = {}
                for line in process.stderr.decode().splitlines():
                    if line.startswith('NDRS_PHASE '):
                        _, phase, seconds, rss = line.split(); phases[phase] = dict(seconds=float(seconds), rss_bytes=int(rss))
                record['solve_seconds'] = (phases['query_end']['seconds']-phases['query_start']['seconds']
                    if 'query_end' in phases and 'query_start' in phases else float(header['TimeElapsed']))
                record['phases'] = phases
                record.update(validate(item['path'], output))
                if not record['validation_passed']: raise RuntimeError('Independent validation failed')
                record['status'] = 'finished'
            except subprocess.TimeoutExpired:
                record.update(status='timeout', wall_seconds=time.monotonic()-start)
            except Exception as error:
                record.update(status='failed', error=str(error))
            records.append(record)
            with (batch/'records.jsonl').open('a') as f: f.write(json.dumps(record)+'\n')
            if item['family'] == 'full' or len(records)%100 == 0:
                report(batch, records)
                print(f"{len(records)}/5010 {key}: {record['status']}; solve={record.get('solve_seconds')}; objective={record.get('recomputed_objective')}", flush=True)
    report(batch, records)
    save(batch/'progress.json', dict(state='finished', completed=len(records), total=5010,
        failed=sum(r['status'] != 'finished' for r in records), ended_epoch=time.time()))


if __name__ == '__main__': main()
