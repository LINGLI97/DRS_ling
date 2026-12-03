"""Frozen, CPU-only full-graph benchmark. One process per configuration, 12h each."""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import resource
import shlex
import shutil
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
DATASETS = ('CFD', 'AML', 'Patents', 'Wikipedia_Clickstream', 'XBlock-ETH', 'DBLP')
METHODS = {'MILP': 'altGurobiNDRS', 'DPA': 'greedySinglePathsNDRS',
           'SNP': 'greedyPeelingNDRS', 'SLP': 'SLPNDRS', 'CGP': 'CGPNDRS'}


def digest(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(8*1024**2), b''): h.update(b)
    return h.hexdigest()


def save(path, value):
    tmp = path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(value, indent=2)+'\n')
    tmp.replace(path)


def sanitized(text):
    return '\n'.join('[license details redacted]' if re.search(
        r'WLS|LICENSEID|AccessID|Secret|Academic license|registered to', line, re.I)
        else line for line in text.splitlines())+'\n'


def validate(graph, output):
    """Independent streaming check: exact full-neighbor union and all-layer paths.

    Every selected non-endpoint must have selected predecessor AND successor.
    For a graph with only consecutive-layer edges, this implies full paths.
    """
    with open(output) as f:
        header = dict(next(f).strip().split(':', 1) for _ in range(4))
        picked = [tuple(map(int, line.split())) for line in f if line.strip()]
    assert picked and len(picked) == len(set(picked)) == int(header['NrNodes'])
    with open(graph) as f:
        assert int(next(f)) == -1
        k = int(next(f)); sizes = [int(next(f)) for _ in range(k)]; m = int(next(f))
        offsets = [0]
        for n in sizes: offsets.append(offsets[-1]+n)
        n = offsets[-1]
        chosen, neighbor, prev, nxt = (bytearray(n) for _ in range(4))
        for l, v in picked:
            assert 0 <= l < k and 0 <= v < sizes[l]
            chosen[offsets[l]+v] = 1
        selected_weights = []
        for v in range(n):
            w = float(next(f))
            if chosen[v]: selected_weights.append(w)
        for _ in range(m):
            l, a, b = map(int, next(f).split()); u, v = offsets[l]+a, offsets[l+1]+b
            if chosen[u]: neighbor[v] = 1
            if chosen[v]: neighbor[u] = 1
            if chosen[u] and chosen[v]: nxt[u] = prev[v] = 1
        assert not f.read().strip()
    feasible = all((l == 0 or prev[offsets[l]+v]) and
                   (l == k-1 or nxt[offsets[l]+v]) for l, v in picked)
    count = sum(neighbor)
    value = math.fsum(selected_weights)/count if count else float('nan')
    reported = float(header['ObjectiveValue'])
    match = math.isfinite(reported) and math.isclose(value, reported, rel_tol=1e-4, abs_tol=1e-7)
    return dict(validation_passed=bool(feasible and match), feasible=bool(feasible),
                recomputed_objective=value if math.isfinite(value) else None,
                reported_objective=reported if math.isfinite(reported) else None,
                reported_matches=match, selected_nodes=len(picked), neighbor_nodes=count)


def prepare():
    stamp = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')
    batch = ROOT/'build/ndrs-bench'/('fullgraph12h-'+stamp)
    source = batch/'source'; source.mkdir(parents=True)
    for d in ('src', 'include'):
        shutil.copytree(ROOT/d, source/d)
    shutil.copy2(ROOT/'Makefile', source/'Makefile')
    shutil.copy2(Path(__file__), batch/'runner.py')
    sdk = ROOT/'.deps/gurobi1303/linux64'
    binaries = [v+suffix+'.exe' for m,v in METHODS.items()
                for suffix in (('',) if m == 'MILP' else ('', 'Parallel'))]
    with (batch/'build.log').open('w') as log:
        subprocess.run(['make', '-j4', 'GUROBI_DIR='+str(sdk)] +
                       ['build/bin/'+b for b in binaries], cwd=source,
                       stdout=log, stderr=subprocess.STDOUT, check=True)
    datasets = {}
    for name in DATASETS:
        path = ROOT/'datasets_preprocessed'/name/'graph_ndrs_local.txt'
        datasets[name] = dict(path=str(path), sha256=digest(path), bytes=path.stat().st_size,
                             memory_gib=768 if name in ('Wikipedia_Clickstream','DBLP') else
                             512 if name == 'XBlock-ETH' else 256)
    cases = []
    for name in DATASETS:
        for method, binary in METHODS.items():
            for variant in (('parallel',) if method == 'MILP' else ('serial','parallel')):
                exe = binary+('Parallel' if variant == 'parallel' and method != 'MILP' else '')+'.exe'
                cases.append(dict(key=name+'_'+method+'_'+variant, dataset=name, method=method,
                                  variant=variant, threads=16 if variant == 'parallel' else 1,
                                  binary=str(source/'build/bin'/exe),
                                  binary_sha256=digest(source/'build/bin'/exe)))
    manifest = dict(created_utc=stamp, datasets=datasets, cases=cases, wall_seconds=43200,
                    sdk=str(sdk), license=str(ROOT/'gurobi-new.lic'), cpu=16, gpu=0,
                    input_scope='six complete new preprocessed graphs, not samples',
                    index_size_bytes=None, index_size_reason='No reusable/persisted query index exists.',
                    build_seconds_definition='Read input and construct initial in-memory graph, includes I/O.',
                    query_seconds_definition='One NDRS solve including method-specific preparation; not indexed lookup.',
                    wall_definition='Fresh executable launch to exit; build+solve+output share 43200 seconds.',
                    validation_definition='Separate untimed streaming feasibility/objective check after executable exit.',
                    resource_note='Same memory and CPU allocation for serial/parallel within each dataset. MILP jobs serialized.',
                    source_sha256={str(p.relative_to(source)): digest(p) for d in ('src','include')
                                   for p in (source/d).rglob('*') if p.is_file()},
                    runner_sha256=digest(batch/'runner.py'))
    save(batch/'manifest.json', manifest)
    (batch/'README.md').write_text('# 六个完整图：54 个配置，单配置 12 小时\n\n'
        'MILP 16 线程；DPA/SNP/SLP/CGP 各串行 1 线程与并行 16 线程。每配置一次。\n\n'
        'build_seconds 为读图及初始内存图构建（含 I/O）；query_seconds 为一次 NDRS 求解，'
        '包括算法内部准备。MILP 另记模型准备和 optimize 时间。没有持久化查询索引，'
        'index_size_bytes 为 null，不用输入文件大小或 RSS 替代。另记构建结束 RSS 与峰值 RSS。\n\n'
        '每配置的 43200 秒包括读图、求解、输出；排队、编译、输入校验和事后解校验不计入。'
        '超时终止整个进程组。未完成阶段时间为 null，保留阶段起点及墙钟时间。'
        'MILP 在剩余预算前 10 秒返回 incumbent；外部仍严格执行 12 小时上限。\n\n'
        '48 个启发式任务独立提交；六个 MILP 配置在一个任务内依次运行以避免并发许可证消耗。'
        '每个 MILP 配置有独立 12 小时上限，不是六个合计 12 小时。'
        '超时、空解、OOM、许可证错误均保留，不跳过后续配置。\n\n'
        '结果存放 results/<配置>/result.json 和 summary.csv；未经独立验证不称为合法解。'
        '模型 status 2 且解通过校验才称为最优。仅一次运行，不作统计显著性结论。\n')
    print(batch, flush=True)


def execute(batch, manifest, case, smoke=False):
    key = ('smoke_' if smoke else '')+case['key']
    work = batch/'results'/key
    if (work/'result.json').exists(): return
    work.mkdir(parents=True, exist_ok=False)
    (work/'output/logs').mkdir(parents=True)
    spec = manifest['datasets'][case['dataset']]
    path = Path(spec['path'])
    budget = 60 if smoke else manifest['wall_seconds']
    if smoke:
        path = Path(spec['path']).parents[1]/'samples_20261009'/case['dataset']/'sample_000.txt'
    row = dict(case, input=str(path), wall_budget_seconds=budget, index_size_bytes=None,
               index_size_status='not_applicable_no_index', validation_passed=False)
    save(work/'started.json', row)
    if not smoke and digest(path) != spec['sha256']: raise RuntimeError('Input hash changed')
    if digest(case['binary']) != case['binary_sha256']: raise RuntimeError('Binary hash changed')
    gurobi_config=f'Threads {case["threads"]}\nSoftMemLimit {spec["memory_gib"]*0.8}\n'
    if manifest.get('wls_token_minutes') is not None:
        gurobi_config+=f'WLSTokenDuration {manifest["wls_token_minutes"]}\n'
    (work/'gurobi.env').write_text(gurobi_config)
    env = dict(os.environ, CUDA_VISIBLE_DEVICES='', OMP_NUM_THREADS=str(case['threads']),
               OMP_DYNAMIC='FALSE', OMP_PROC_BIND='TRUE', OMP_PLACES='cores',
               OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1',
               GRB_LICENSE_FILE=manifest['license'], NDRS_SOLVER_TIME_LIMIT=str(budget),
               NDRS_BENCH_PHASES='1', NDRS_BENCH_WALL_SECONDS=str(budget),
               LD_LIBRARY_PATH=manifest['sdk']+'/lib:'+os.environ.get('LD_LIBRARY_PATH',''))
    def limits(): resource.setrlimit(resource.RLIMIT_CORE, (0,0))
    start = time.monotonic()
    peak = 0; timed_out = False
    # Raw solver diagnostics stay owner-only until redaction; never uploaded into source.
    raw = work/'raw.log'
    fd = os.open(raw, os.O_WRONLY|os.O_CREAT|os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as log:
        proc = subprocess.Popen([case['binary'], '-i', str(path), '-o', str(work/'solution.txt')],
                                cwd=work, env=env, stdout=log, stderr=subprocess.STDOUT,
                                start_new_session=True, preexec_fn=limits)
        while proc.poll() is None:
            try:
                status = Path(f'/proc/{proc.pid}/status').read_text()
                m = re.search(r'VmHWM:\s+(\d+)',status)
                if m: peak = max(peak, int(m[1])*1024)
            except (OSError, ProcessLookupError): pass
            if time.monotonic()-start >= budget:
                timed_out = True
                try: os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError: pass
                proc.wait(); break
            time.sleep(min(0.2, max(0.001, budget-(time.monotonic()-start))))
    # wait4/rusage catches the actual peak even for sub-200ms solves. Each case is a fresh worker.
    peak = max(peak, resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss*1024)
    row.update(wall_seconds=time.monotonic()-start, returncode=proc.returncode,
               status='wall_timeout' if timed_out else 'finished' if proc.returncode == 0 else 'process_error',
               peak_rss_bytes=peak)
    log = sanitized(raw.read_text(errors='replace')); raw.write_text(log)
    raw.rename(work/'run.log')
    for native in (work/'output/logs').glob('*'):
        native.write_text(sanitized(native.read_text(errors='replace')))
    phases = {m[1]: (float(m[2]),int(m[3])) for m in re.finditer(r'NDRS_PHASE (\w+) ([\d.e+-]+) (-?\d+)', log)}
    row['phases'] = phases
    for label, begin, end in [('build_seconds','build_start','build_end'),
                              ('query_seconds','query_start','query_end'),
                              ('milp_model_prepare_seconds','query_start','solver_start'),
                              ('milp_optimize_seconds','solver_start','solver_end')]:
        row[label] = phases[end][0]-phases[begin][0] if begin in phases and end in phases else None
    row['graph_ready_rss_bytes'] = phases.get('build_end', (None,None))[1]
    row['timed_out'] = timed_out
    match = re.search(r'NDRS_SOLVER_STATUS=(\d+) SOLUTIONS=(\d+)', log)
    if match: row.update(solver_status=int(match[1]), solver_solutions=int(match[2]))
    if re.search(r'No Gurobi license|Too many sessions|Token expired|token.gurobi.com',log,re.I):
        row['diagnostic'] = 'license_service_check_log'
    save(work/'measurement.json', row)  # persisted before potentially lengthy validation
    start = time.monotonic()
    try: row.update(validate(path, work/'solution.txt'))
    except Exception as e: row['validation_error'] = type(e).__name__+': '+str(e)
    row['validation_seconds'] = time.monotonic()-start
    row['optimality_proved'] = case['method'] == 'MILP' and row.get('solver_status') == 2 and row['validation_passed']
    if row['status'] == 'finished' and not row['validation_passed']: row['status'] = 'invalid_or_no_solution'
    save(work/'result.json', row)
    print(json.dumps({k: row[k] for k in ('key','status','validation_passed','wall_seconds')}), flush=True)


def submit(batch, smoke):
    from submit_ndrs_dlc import CLI, REGION, IMAGE
    manifest = json.loads((batch/'manifest.json').read_text())
    cases = manifest['cases']
    if smoke:
        groups = [('smoke', [c['key'] for c in cases if c['dataset'] == 'CFD'], 256)]
    else:
        smoke_rows = list((batch/'results').glob('smoke_*/result.json'))
        if len(smoke_rows) != 9 or not all(json.loads(p.read_text())['validation_passed'] for p in smoke_rows):
            raise RuntimeError('All 9 DLC smoke configurations must pass first')
        groups = [(c['key'], [c['key']], manifest['datasets'][c['dataset']]['memory_gib'])
                  for c in cases if c['method'] != 'MILP']
        groups += [('MILP_sequential', [c['key'] for c in cases if c['method'] == 'MILP'], 768)]
    jobs_file = batch/('smoke_jobs.json' if smoke else 'jobs.json')
    jobs = json.loads(jobs_file.read_text()) if jobs_file.exists() else []
    for i,(key, keys, memory) in enumerate(groups):
        if any(j['key'] == key for j in jobs): continue
        pending = batch/(key+'.submitting.json')
        if pending.exists(): raise RuntimeError('Ambiguous submission, inspect DLC before retry: '+key)
        command = shlex.join(['python3',str(batch/'runner.py'),'worker','--batch',str(batch),
                             '--keys',*keys]+(['--smoke'] if smoke else []))
        request = dict(DisplayName=f'ndrs12h-{batch.name[-15:]}-{i}-'+('smoke' if smoke else key[:35]),
                       WorkspaceId='217493', ResourceId='quotaqpjg92lxy7y', JobType='PyTorchJob',
                       JobMaxRunningTimeMinutes=30 if smoke else 4380 if len(keys)>1 else 780,
                       Settings={'Tags': {'meta-model':'Others','meta-train-stage':'PostTrain-RL',
                                         'meta-teacher-direction':'General','meta-job-type':'Exp-ValidateInfra'}},
                       DataSources=[{'DataSourceId':'d-lied4wkdyq29g7sf1h','DataSourceVersion':'v3','MountPath':'/mnt/workspace'}],
                       JobSpecs=[{'Type':'Worker','PodCount':1,'Image':IMAGE,
                                  'ResourceConfig':{'CPU':'16','GPU':'0','Memory':str(memory)+'Gi'}}],
                       UserCommand=command)
        save(pending, request)
        proc = subprocess.run([CLI,'pai-dlc','CreateJob','--region',REGION,'--body',json.dumps(request)],
                              capture_output=True,text=True,timeout=120)
        (batch/(key+'.submission.log')).write_text(sanitized(proc.stdout+proc.stderr))
        if proc.returncode: raise RuntimeError('Submission failed; inspect '+key+'.submission.log')
        job = dict(key=key, keys=keys, job_id=json.loads(proc.stdout)['JobId'])
        jobs.append(job); save(jobs_file,jobs); pending.rename(batch/(key+'.request.json'))
        print(json.dumps(job),flush=True)


def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['prepare','submit','worker','one','summary'])
    p.add_argument('--batch',type=Path);p.add_argument('--keys',nargs='+');p.add_argument('--smoke',action='store_true')
    a=p.parse_args()
    if a.action=='prepare': prepare();return
    batch=a.batch.resolve()
    manifest=json.loads((batch/'manifest.json').read_text())
    if a.action=='submit': submit(batch,a.smoke)
    elif a.action=='worker':
        failures=[]
        for key in a.keys:
            command=[sys.executable,str(batch/'runner.py'),'one','--batch',str(batch),'--keys',key]
            if a.smoke: command.append('--smoke')
            rc=subprocess.run(command).returncode
            if rc: failures.append(dict(key=key,returncode=rc))
        if failures:
            print(json.dumps(dict(worker_failures=failures)),flush=True);raise SystemExit(1)
    elif a.action=='one':
        os.umask(0o077)
        execute(batch,manifest,next(c for c in manifest['cases'] if c['key']==a.keys[0]),a.smoke)
    else:
        rows=[json.loads(f.read_text()) for f in sorted((batch/'results').glob('*/result.json'))
              if not f.parent.name.startswith('smoke_')]
        fields=sorted(set().union(*(r.keys() for r in rows))) if rows else ['key','status']
        with (batch/'summary.csv').open('w') as f:
            w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
        print(json.dumps(dict(configurations=54,completed=len(rows),passed=sum(r['validation_passed'] for r in rows))))


if __name__=='__main__': main()
