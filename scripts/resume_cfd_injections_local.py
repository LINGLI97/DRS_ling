"""Start local continuations only after both DLC jobs are confirmed terminal."""
import json
import os
from pathlib import Path
import socket
import subprocess
from datetime import datetime, timezone

from resume_cfd_injections_dlc import BATCH, RUNNER, digest
from simple_baselines_dlc import CLI, REGION, ENDPOINT
from fullgraph_12h import save


def main():
    keys = ['original', 'seed20261105']
    for key in keys:
        job = json.loads((BATCH / (key + '.job.json')).read_text())['JobId']
        p = subprocess.run([CLI, 'pai-dlc', 'GetJob', '--region', REGION,
                            '--endpoint', ENDPOINT, '--JobId', job],
                           capture_output=True, text=True, check=True, timeout=30)
        status = json.loads(p.stdout)['Status']
        print(job, status, flush=True)
        assert status in ['Stopped', 'Succeeded', 'Failed'], 'Wait until DLC is terminal'
    cpus = sorted(os.sched_getaffinity(0))
    assert len(cpus) >= 32
    for index, key in enumerate(keys):
        out = BATCH / key
        assert not (out / 'local_launch.json').exists(), 'Inspect previous local launch first'
        manifest = json.loads((out / 'resume_manifest.json').read_text())
        assert digest(RUNNER) == manifest['runner_sha256']
        protocol = json.loads((out / 'protocol.json').read_text())
        assigned = cpus[index * 16:(index + 1) * 16]
        command = ['taskset', '-c', ','.join(map(str, assigned)), 'python3', '-u',
                   str(RUNNER), '--dataset', protocol['dataset'], '--output', str(out)]
        with (out / 'local_runner.log').open('ab', buffering=0) as log:
            process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=log,
                                       stderr=subprocess.STDOUT, start_new_session=True)
        save(out / 'local_launch.json', dict(pid=process.pid, host=socket.gethostname(),
            cpu_affinity=assigned, threads=16, per_case_timeout_seconds=43200,
            utc=datetime.now(timezone.utc).isoformat(), execution='local DSW, not DLC',
            memory='Shared host memory; no 32 GiB DLC container cap', command=command))
        print(key, 'local PID', process.pid, 'CPUs', assigned, flush=True)


if __name__ == '__main__':
    main()
