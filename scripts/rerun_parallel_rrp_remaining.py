"""Rerun only RRP: five full graphs, 20 scaling settings, 2,012 CFD cases.

Use frozen inputs/binary, one solver at a time, and wait4 per-process peak RSS.
Historical results are read-only. Recovery labels never enter the solver.
"""
import argparse
import csv
import json
import os
from pathlib import Path
import shutil
import signal
import statistics
import subprocess
import time

from fullgraph_12h import ROOT, digest, save, validate

PAPER = ROOT.parent / 'DRS_latex/figures/results'
OLD = ROOT / 'build/ranked-prefix-evaluation-20261119'
BASE = ROOT / 'build/ndrs-bench/baselines-three-new-resource-20261105'
SCALE = Path('/mnt/workspace/ling_cpfs/DRS_ling/ndrs-bench/scalability-small-single-20261015')


def recovery(predicted, truth):
    overlap = len(predicted & truth)
    precision = overlap / len(predicted) if predicted else 0.0
    recall = overlap / len(truth) if truth else 0.0
    return dict(precision=precision, recall=recall,
                f1=2*precision*recall/(precision+recall) if precision+recall else 0.0,
                exact_match=predicted == truth, predicted=len(predicted), truth=len(truth))


def prepare(batch):
    batch.mkdir(parents=True, exist_ok=False)
    (batch / 'frozen').mkdir()
    (batch / 'results').mkdir()
    old = json.loads((OLD / 'manifest.json').read_text())
    source = Path(old['binaries']['RRP']['path'])
    assert digest(source) == old['binaries']['RRP']['sha256']
    binary = batch / 'frozen/RRPNDRSParallel.exe'
    shutil.copy2(source, binary)
    for path in [Path(__file__), ROOT/'scripts/fullgraph_12h.py']:
        shutil.copy2(path, batch/'frozen'/path.name)
    cases = []
    for item in old['inputs']:
        if item['family'] == 'full':
            cases.append(dict(item, key='full_'+item['dataset'], threads=16))
    scale = json.loads((SCALE/'manifest.json').read_text())
    with (PAPER/'scalability_merged.csv').open() as stream:
        rows = [row for row in csv.DictReader(stream) if row['method'] == 'RRP']
    assert len(rows) == 20
    for row in rows:
        spec = scale['datasets'][row['graph']]
        path = Path(spec['path'].replace('/mnt/cpfs_A100/ling/', '/mnt/workspace/ling_cpfs/'))
        cases.append(dict(family='scalability', key=row['dimension']+'_'+row['parameter'],
                          dimension=row['dimension'], parameter=int(row['parameter']),
                          dataset=row['graph'], path=str(path), sha256=spec['sha256'],
                          threads=int(row['threads']), historical_objective=float(row['objective'])))
    baseline = json.loads((BASE/'manifest.json').read_text())
    for item in baseline['cases']:
        if item['method'] != 'RRP' or not item.get('labels'):
            continue
        spec = baseline['datasets'][item['dataset']]
        labels = Path(item['labels'])
        case_manifest = json.loads((labels.parent/'manifest.json').read_text())
        cases.append(dict(family='injection', key=item['key'], dataset=item['dataset'],
                          path=spec['path'], sha256=spec['sha256'], threads=16,
                          labels=str(labels), labels_sha256=digest(labels),
                          group=case_manifest['group'], cohort=labels.parents[2].name,
                          historical_result=str(BASE/'results'/item['key']/'result.json')))
    assert len(cases) == 2037 and len({c['key'] for c in cases}) == 2037
    for item in cases:
        assert Path(item['path']).is_file(), item['path']
    affinity = sorted(os.sched_getaffinity(0))[:16]
    assert len(affinity) == 16
    save(batch/'manifest.json', dict(cases=cases, binary=str(binary),
        binary_sha256=digest(binary), cpu_affinity=affinity, repetitions=1,
        timeout_seconds=43200, host=os.uname().nodename, expected=2037,
        execution='Local DSW CPU only; one solver process at a time',
        memory_limit_bytes=322122547200,
        peak_measurement='Linux wait4 ru_maxrss for each solver child, in KiB; excludes validation',
        timing='query_end minus query_start; excludes loading, output, validation',
        sources=[str(OLD/'manifest.json'), str(SCALE/'manifest.json'), str(BASE/'manifest.json')]))


def run_one(case, manifest, folder):
    folder.mkdir()
    record = dict(case, method='RRP', status='failed')
    try:
        assert digest(case['path']) == case['sha256'], 'Input hash mismatch'
        env = dict(os.environ, OMP_NUM_THREADS=str(case['threads']), OMP_DYNAMIC='FALSE',
                   OMP_PROC_BIND='close', OMP_PLACES='cores', OMP_WAIT_POLICY='PASSIVE',
                   NDRS_BENCH_PHASES='1')
        start = time.monotonic()
        with (folder/'process.log').open('wb') as log:
            process = subprocess.Popen([manifest['binary'], '-i', case['path'], '-o',
                str(folder/'solution.txt')], env=env, stdout=log, stderr=log,
                stdin=subprocess.DEVNULL, start_new_session=True)
            timed_out = False
            while True:
                pid, status, usage = os.wait4(process.pid, os.WNOHANG)
                if pid:
                    break
                if time.monotonic()-start >= manifest['timeout_seconds']:
                    os.killpg(process.pid, signal.SIGKILL)
                    pid, status, usage = os.wait4(process.pid, 0)
                    timed_out = True
                    break
                time.sleep(0.02)
            process.returncode = os.waitstatus_to_exitcode(status)
        record.update(returncode=process.returncode, wall_seconds=time.monotonic()-start,
                      peak_rss_bytes=int(usage.ru_maxrss)*1024, timed_out=timed_out)
        if timed_out:
            record['status'] = 'timeout'
            return record
        assert process.returncode == 0, f'Solver exit {process.returncode}'
        phases = {}
        for line in (folder/'process.log').read_text().splitlines():
            if line.startswith('NDRS_PHASE '):
                _, name, seconds, rss = line.split()
                phases[name] = dict(seconds=float(seconds), rss_bytes=int(rss))
        record['solve_seconds'] = phases['query_end']['seconds']-phases['query_start']['seconds']
        record['phases'] = phases
        record.update(validate(case['path'], folder/'solution.txt'))
        assert record['validation_passed'], 'Independent validation failed'
        if case['family'] == 'injection':
            assert digest(case['labels']) == case['labels_sha256']
            truth = json.loads(Path(case['labels']).read_text())
            with (folder/'solution.txt').open() as stream:
                for _ in range(4): next(stream)
                picked = {tuple(map(int, line.split())) for line in stream if line.strip()}
            record['middle'] = recovery({v for l, v in picked if l == 1},
                                       {v for l, v in truth['intermediary_nodes']})
            record['nodes'] = recovery(picked, set(map(tuple, truth['injected_nodes'])))
            chosen_edges = set()
            with open(case['path']) as stream:
                assert int(next(stream)) == -1
                k = int(next(stream)); sizes = [int(next(stream)) for _ in range(k)]
                count = int(next(stream))
                for _ in range(sum(sizes)): next(stream)
                for _ in range(count):
                    l, u, v = map(int, next(stream).split())
                    if (l, u) in picked and (l+1, v) in picked:
                        chosen_edges.add((l, u, v))
            record['edges'] = recovery(chosen_edges, set(map(tuple, truth['injected_edges'])))
        record['status'] = 'finished'
    except Exception as exc:
        record['error'] = str(exc)
    return record


def summarize(batch, records):
    result = dict(completed=len(records), expected=2037,
                  failed=sum(r['status'] != 'finished' for r in records))
    result['families'] = {family: dict(completed=sum(r['family']==family for r in records),
        valid=sum(r['family']==family and r['status']=='finished' for r in records), expected=expected)
        for family, expected in [('full', 5), ('scalability', 20), ('injection', 2012)]}
    injection = [r for r in records if r['family']=='injection' and r['status']=='finished']
    result['injection_groups'] = {}
    for group in sorted({r['group'] for r in injection}):
        rows = [r for r in injection if r['group']==group]
        result['injection_groups'][group] = dict(count=len(rows),
            exact_recovery_percent=100*statistics.fmean(r['middle']['exact_match'] for r in rows),
            mean_f1=statistics.fmean(r['middle']['f1'] for r in rows),
            mean_solve_seconds=statistics.fmean(r['solve_seconds'] for r in rows))
    save(batch/'summary.json', result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['prepare', 'run'])
    parser.add_argument('--batch', type=Path, required=True)
    args = parser.parse_args(); batch = args.batch.resolve()
    if args.action == 'prepare':
        prepare(batch); return
    import fcntl
    with (batch/'runner.lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        manifest = json.loads((batch/'manifest.json').read_text())
        assert digest(manifest['binary']) == manifest['binary_sha256']
        os.sched_setaffinity(0, manifest['cpu_affinity'])
        records = []
        for case in manifest['cases']:
            folder = batch/'results'/case['key']
            if (folder/'result.json').exists():
                records.append(json.loads((folder/'result.json').read_text())); continue
            save(batch/'progress.json', dict(state='running', completed=len(records), total=2037,
                current=case['key'], started_epoch=time.time(), pid=os.getpid()))
            row = run_one(case, manifest, folder)
            save(folder/'result.json', row)
            with (batch/'records.jsonl').open('a') as stream:
                stream.write(json.dumps(row)+'\n')
            records.append(row)
            summarize(batch, records)
            print(len(records), case['key'], row['status'], row.get('solve_seconds'), flush=True)
            if row['status'] != 'finished':
                save(batch/'progress.json', dict(state='stopped_on_error', completed=len(records),
                    total=2037, current=case['key'], error=row.get('error', row['status'])))
                raise SystemExit(1)
        summarize(batch, records)
        save(batch/'progress.json', dict(state='finished', completed=len(records), total=2037,
             failed=sum(r['status']!='finished' for r in records), ended_epoch=time.time()))


if __name__ == '__main__':
    main()
