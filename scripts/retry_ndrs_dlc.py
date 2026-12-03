"""Recover failed NDRS slots with larger budgets, preserving the original batch."""
import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import shlex
import shutil
import subprocess

from submit_ndrs_dlc import ROOT, CLI, REGION, IMAGE
from benchmark_ndrs import classify_result


def instrument(source):
    path = source / 'src/algorithmWrappers.cpp'
    text = path.read_text()
    text = text.replace('        MultipartiteSetGraph graph;', '        std::cerr << "BENCH_PHASE read_start" << std::endl;\n        MultipartiteSetGraph graph;')
    text = text.replace('        auto start = std::chrono::high_resolution_clock::now();',
                        '        std::cerr << "BENCH_PHASE algorithm_start" << std::endl;\n        auto start = std::chrono::high_resolution_clock::now();')
    text = text.replace('        auto end = std::chrono::high_resolution_clock::now();',
                        '        auto end = std::chrono::high_resolution_clock::now();\n        std::cerr << "BENCH_PHASE algorithm_finished" << std::endl;')
    path.write_text(text)
    path = source / 'src/mains/SLPNDRS.cpp'
    text = path.read_text().replace('    ifstream infile(filename);', '    cerr << "BENCH_PHASE read_start" << endl;\n    ifstream infile(filename);')
    text = text.replace('    infile.close();', '    infile.close();\n    cerr << "BENCH_PHASE read_finished" << endl;')
    text = text.replace('    auto GAR_start =', '    cerr << "BENCH_PHASE algorithm_start" << endl;\n    auto GAR_start =')
    text = text.replace('    auto GAR_end =', '    cerr << "BENCH_PHASE algorithm_finished" << endl;\n    auto GAR_end =')
    path.write_text(text)
    path = source / 'src/altGurobi.cpp'
    text = path.read_text().replace('        model.optimize();', '        std::cerr << "BENCH_PHASE solver_start" << std::endl;\n        model.optimize();')
    path.write_text(text)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('parent', type=Path)
    parser.add_argument('--smoke', action='store_true')
    parser.add_argument('--submit', action='store_true')
    parser.add_argument('--skip-solver', action='store_true', help='Defer solver tasks while repairing license-service access')
    parser.add_argument('--prepared', type=Path, help='Submit missing jobs from an existing frozen batch')
    args = parser.parse_args()
    if args.prepared:
        batch = args.prepared.resolve()
        submit(batch, json.loads((batch / 'manifest.json').read_text()), args.skip_solver)
        return
    parent = args.parent.resolve()
    original = json.loads((parent / 'manifest.json').read_text())
    stamp = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')
    batch = ROOT / 'build/ndrs-bench' / (('repair-smoke-' if args.smoke else 'repair-') + stamp)
    batch.mkdir(parents=True)
    source = batch / 'source'
    # Keep the exact tested algorithms; update only the measurement harness and budgets.
    shutil.copytree(parent / 'source', source, ignore=shutil.ignore_patterns('__pycache__'))
    for name in ('benchmark_ndrs.py', 'measure_cpu.py'):
        shutil.copy2(ROOT / 'scripts' / name, source / 'scripts' / name)
    native_limit = 5 if args.smoke else 3600
    wrapper = source / 'src/algorithmWrappers.cpp'
    text = wrapper.read_text()
    import re
    text, count = re.subn(r'const double MAX_TIMEOUT = \d+;', f'const double MAX_TIMEOUT = {native_limit};', text)
    assert count == 1
    wrapper.write_text(text)
    instrument(source)
    datasets, corrected = {}, []
    for name, spec in original['datasets'].items():
        with (parent / 'results' / name / 'runs.csv').open() as stream:
            old_rows = list(csv.DictReader(stream))
        groups = {}
        for row in old_rows:
            if row['status'] == 'ok' and not args.smoke:
                continue
            groups.setdefault(row['method'], []).append({k: row[k] for k in ('method', 'variant', 'threads', 'repeat')})
            if row['status'] != 'skipped_after_failure':
                prefix = parent / 'results' / name / f"{row['method']}_{row['variant']}_{row['threads']}_{row['repeat']}"
                classified = classify_result(int(row['returncode']), prefix.with_suffix('.log').read_text(errors='replace'), prefix.with_suffix('.txt'), row['variant'] == 'solver')
                corrected.append(dict(dataset=name, old_status=row['status'], method=row['method'],
                                      variant=row['variant'], threads=row['threads'], repeat=row['repeat'], **classified))
        if args.smoke:
            groups = {'check': [r for g in groups.values() for r in g]}
        for method, requested in groups.items():
            task = name + '-' + method.lower()
            memory = 128 if args.smoke else (768 if name == 'dblp' else 512 if name == 'xblock' else 256)
            datasets[task] = dict(spec, memory_gib=memory, retry_runs=requested, parent_dataset=name)
    manifest = dict(original, datasets=datasets, parent_batch=str(parent),
                    timeout_s=15 if args.smoke else 1800,
                    solver_wall_limit_s=30 if args.smoke else 7200,
                    solver_native_limit_s=native_limit,
                    note='Recovery only: preserve parent successes; do not pool timing across resource changes. Limits may still be reached; failed repeat slots are explicitly skipped.')
    (batch / 'manifest.json').write_text(json.dumps(manifest, indent=2))
    (batch / 'reclassified_parent_failures.json').write_text(json.dumps(corrected, indent=2))
    print('BATCH=' + str(batch), flush=True)
    print(f'Tasks={len(datasets)}, requested_slots={sum(len(s["retry_runs"]) for s in datasets.values())}', flush=True)
    if not args.submit:
        return
    submit(batch, manifest, args.skip_solver)


def submit(batch, manifest, skip_solver=False):
    source = batch / 'source'
    stamp = batch.name.removeprefix('repair-').removeprefix('smoke-')
    jobs = json.loads((batch / 'jobs.json').read_text()) if (batch / 'jobs.json').exists() else []
    submitted = {job['dataset'] for job in jobs}
    for index, (task, spec) in enumerate(manifest['datasets'].items()):
        if task in submitted:
            continue
        if skip_solver and all(r['variant'] == 'solver' for r in spec['retry_runs']):
            print('Deferred license-dependent task: ' + task, flush=True)
            continue
        command = shlex.join(['python3', str(source / 'scripts/benchmark_ndrs.py'), '--batch', str(batch), '--dataset', task])
        request = dict(DisplayName=f'ndrs-repair-{index}-{stamp}', WorkspaceId='217493', ResourceId=manifest['resource_id'],
                       JobType='PyTorchJob', JobMaxRunningTimeMinutes=1440,
                       Settings={'Tags': {'meta-model': 'Others', 'meta-train-stage': 'PostTrain-RL',
                                          'meta-teacher-direction': 'General', 'meta-job-type': 'Exp-ValidateInfra'}},
                       DataSources=[{'DataSourceId': 'd-lied4wkdyq29g7sf1h', 'DataSourceVersion': 'v3', 'MountPath': '/mnt/workspace'}],
                       JobSpecs=[{'Type': 'Worker', 'PodCount': 1, 'Image': IMAGE,
                                  'ResourceConfig': {'CPU': '16', 'GPU': '0', 'Memory': str(spec['memory_gib']) + 'Gi'}}],
                       UserCommand=command)
        (batch / (task + '.request.json')).write_text(json.dumps(request, indent=2))
        result = subprocess.run([CLI, 'pai-dlc', 'CreateJob', '--region', REGION, '--body', json.dumps(request)], capture_output=True, text=True)
        (batch / (task + '.submission.log')).write_text(result.stdout + result.stderr)
        if result.returncode:
            print(result.stderr, flush=True)
            raise SystemExit(result.returncode)
        job = dict(dataset=task, job_id=json.loads(result.stdout)['JobId'])
        jobs.append(job)
        (batch / 'jobs.json').write_text(json.dumps(jobs, indent=2))
        print(json.dumps(job), flush=True)


if __name__ == '__main__':
    main()
