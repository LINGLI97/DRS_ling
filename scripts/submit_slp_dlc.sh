#!/usr/bin/env bash
set -euo pipefail
export PATH="$PATH:/etc/dsw/runtime/export_bin"
repo=/mnt/workspace/ling/DRS_ling
run_name="slp-cpu-$(date -u +%Y%m%d-%H%M%S)"
mkdir -p "$repo/build/slp-bench"
if [[ ${SLP_USE_LEGACY_DLC_CLI:-0} == 1 ]]; then
dlc submit pytorchjob \
  --region cn-wulanchabu --endpoint pai-dlc.cn-wulanchabu.aliyuncs.com \
  --name "$run_name" --workspace_id 217493 --resource_id quotaqpjg92lxy7y \
  --workers 1 --worker_cpu 16 --worker_memory 64Gi --worker_gpu 0 \
  --worker_image tongyi-acr-registry-vpc.cn-wulanchabu.cr.aliyuncs.com/eflops/e-tanfan-zjh-100004:xingchen-verl-cu128-torch210-vllm019-20260606 \
  --data_sources 'd-lied4wkdyq29g7sf1h:v3:/mnt/workspace:' \
  --command "bash -c 'export CUDA_VISIBLE_DEVICES=; cd $repo; python3 scripts/benchmark_slp.py --out $repo/build/slp-bench/$run_name'" \
  --job_max_running_time_minutes 90 \
  --tags 'meta-model=Others,meta-train-stage=PostTrain-RL,meta-teacher-direction=General,meta-job-type=Exp-ValidateInfra' \
  | tee "$repo/build/slp-bench/$run_name.submit.log"
else
# aliyun supports the DSW CredentialsURI profile; do not export credentials.
python3 - "$repo" "$run_name" <<'PY'
import json
from pathlib import Path
import subprocess
import sys
repo, name = sys.argv[1:]
request = {
    'DisplayName': name, 'WorkspaceId': '217493', 'ResourceId': 'quotaqpjg92lxy7y',
    'JobType': 'PyTorchJob', 'JobMaxRunningTimeMinutes': 90,
    'Settings': {'Tags': {'meta-model': 'Others', 'meta-train-stage': 'PostTrain-RL',
                          'meta-teacher-direction': 'General', 'meta-job-type': 'Exp-ValidateInfra'}},
    'DataSources': [{'DataSourceId': 'd-lied4wkdyq29g7sf1h', 'DataSourceVersion': 'v3', 'MountPath': '/mnt/workspace'}],
    'JobSpecs': [{'Type': 'Worker', 'PodCount': 1,
                 'Image': 'tongyi-acr-registry-vpc.cn-wulanchabu.cr.aliyuncs.com/eflops/e-tanfan-zjh-100004:xingchen-verl-cu128-torch210-vllm019-20260606',
                 'ResourceConfig': {'CPU': '16', 'GPU': '0', 'Memory': '64Gi'}}],
    'UserCommand': f"bash -c 'export CUDA_VISIBLE_DEVICES=; cd {repo}; python3 scripts/benchmark_slp.py --out {repo}/build/slp-bench/{name}'",
}
result = subprocess.run(['aliyun', 'pai-dlc', 'CreateJob', '--region', 'cn-wulanchabu', '--body', json.dumps(request)], capture_output=True, text=True)
print(result.stdout)
print(result.stderr, file=sys.stderr)
(Path(repo) / 'build/slp-bench' / (name + '.submit.log')).write_text(result.stdout + result.stderr)
sys.exit(result.returncode)
PY
fi
