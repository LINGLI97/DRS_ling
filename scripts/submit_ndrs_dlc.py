"""Freeze a benchmark batch and submit one CPU-only A100-pool job per dataset."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shlex
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
CLI = '/etc/dsw/runtime/export_bin/aliyun'
REGION = 'cn-wulanchabu'
IMAGE = 'tongyi-acr-registry-vpc.cn-wulanchabu.cr.aliyuncs.com/eflops/e-tanfan-zjh-100004:xingchen-verl-cu128-torch210-vllm019-20260606'
INPUTS = {
    'cfd': 'CFD/cfd_tripartite_pertx_ndrs_local.txt',
    'aml': 'AML/processed/aml_HI-Small_bfs_k4_knb_ndrs_local.txt',
    'patents': 'Patents/processed/patents_k4_knb_log-citations_ndrs_local.txt',
    'wikipedia': 'Wikipedia_Clickstream/processed/clickstream_k5_knb_clicks_ndrs_local.txt',
    'xblock': 'XBlock-ETH/processed/xblock_eth_k4_knb_amount_ndrs_local.txt',
    'dblp': 'dblp/processed/dblp_4layer_topic_knb_drs_local.txt',
    'syn-v50k': 'syn/varyV/graph_V0050000.txt',
    'syn-v200k': 'syn/varyV/graph_V0200000.txt',
    'syn-v1m': 'syn/varyV/graph_V1000000.txt',
    'syn-e12m': 'syn/varyE/graph_E12000000.txt',
    'syn-k11': 'syn/varyK/graph_k11.txt',
}


def header(path):
    with path.open() as f:
        words = (word for line in f for word in line.split())
        seed, layers = int(next(words)), int(next(words))
        sizes = [int(next(words)) for _ in range(layers)]
        edges = int(next(words))
    return dict(seed=seed, layers=layers, layer_sizes=sizes, nodes=sum(sizes), edges=edges)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--smoke', action='store_true')
    parser.add_argument('--submit', action='store_true')
    args = parser.parse_args()
    stamp = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')
    batch = ROOT / 'build/ndrs-bench' / (('smoke-' if args.smoke else 'large-') + stamp)
    source = batch / 'source'
    source.mkdir(parents=True)
    for directory in ('src', 'include', 'scripts'):
        shutil.copytree(ROOT / directory, source / directory, ignore=shutil.ignore_patterns('__pycache__'))
    # Resource limits only in this frozen benchmark build, not the repository algorithms.
    solver_seconds = 5 if args.smoke else 300
    wrapper = source / 'src/algorithmWrappers.cpp'
    text = wrapper.read_text()
    assert 'const double MAX_TIMEOUT = 86400;' in text
    wrapper.write_text(text.replace('const double MAX_TIMEOUT = 86400;', f'const double MAX_TIMEOUT = {solver_seconds};'))
    solver = source / 'src/altGurobi.cpp'
    solver.write_text(solver.read_text().replace('model.set(GRB_IntParam_OutputFlag, 0);', 'model.set(GRB_IntParam_OutputFlag, 1);'))
    datasets = {}
    for name, relative in ({'example': 'example/graph0000.txt'} if args.smoke else INPUTS).items():
        path = ROOT / 'datasets' / relative
        datasets[name] = dict(path=str(path), memory_gib=256 if name == 'dblp' else 128,
                              file_bytes=path.stat().st_size, **header(path))
    manifest = dict(datasets=datasets, repeats=1 if args.smoke else 3,
                    timeout_s=15 if args.smoke else 300,
                    solver_wall_limit_s=30 if args.smoke else 900,
                    solver_native_limit_s=solver_seconds,
                    sdk=str(ROOT / '.deps/gurobi1303/linux64'),
                    license=str(ROOT / 'gurobi.lic'),
                    resource_id='quotaqpjg92lxy7y', cpu=16, gpu=0,
                    top_k=5, threads=[1, 2, 4, 8, 16],
                    note='Failed configurations are recorded once and later repeats marked skipped. Output agreement is not a feasibility or optimality proof.')
    (batch / 'manifest.json').write_text(json.dumps(manifest, indent=2))
    print(f'BATCH={batch}', flush=True)
    if not args.submit:
        return
    jobs = []
    for name, spec in datasets.items():
        command = shlex.join(['python3', str(source / 'scripts/benchmark_ndrs.py'), '--batch', str(batch), '--dataset', name])
        request = dict(DisplayName=f'ndrs-cpu-{name}-{stamp}', WorkspaceId='217493', ResourceId=manifest['resource_id'],
                       JobType='PyTorchJob', JobMaxRunningTimeMinutes=720,
                       Settings={'Tags': {'meta-model': 'Others', 'meta-train-stage': 'PostTrain-RL',
                                          'meta-teacher-direction': 'General', 'meta-job-type': 'Exp-ValidateInfra'}},
                       DataSources=[{'DataSourceId': 'd-lied4wkdyq29g7sf1h', 'DataSourceVersion': 'v3', 'MountPath': '/mnt/workspace'}],
                       JobSpecs=[{'Type': 'Worker', 'PodCount': 1, 'Image': IMAGE,
                                  'ResourceConfig': {'CPU': '16', 'GPU': '0', 'Memory': str(spec['memory_gib']) + 'Gi'}}],
                       UserCommand=command)
        (batch / (name + '.request.json')).write_text(json.dumps(request, indent=2))
        result = subprocess.run([CLI, 'pai-dlc', 'CreateJob', '--region', REGION, '--body', json.dumps(request)], capture_output=True, text=True)
        (batch / (name + '.submission.log')).write_text(result.stdout + result.stderr)
        if result.returncode:
            print(result.stderr, flush=True)
            raise SystemExit(result.returncode)
        response = json.loads(result.stdout)
        jobs.append(dict(dataset=name, job_id=response['JobId']))
        (batch / 'jobs.json').write_text(json.dumps(jobs, indent=2))
        print(json.dumps(jobs[-1]), flush=True)


if __name__ == '__main__':
    main()
