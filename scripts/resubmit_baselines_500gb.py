"""Archive stopped submissions and replace them with 500 GiB jobs."""
import json
from pathlib import Path
import subprocess
from fullgraph_12h import save
from simple_baselines_dlc import CLI, REGION, ENDPOINT, submit_once

batch = Path('/mnt/spark/ling/DRS_ling/ndrs-bench/baselines-recovery-20261106')
archive = batch/'submissions_1600Gi_20261107'
manifest = json.loads((batch/'manifest.json').read_text())
if not archive.exists():
    for group in manifest['groups']:
        receipt = json.loads((batch/(group+'.job.json')).read_text())
        response = subprocess.run([CLI, 'pai-dlc', 'GetJob', '--region', REGION,
            '--endpoint', ENDPOINT, '--JobId', receipt['JobId']],
            capture_output=True, text=True, check=True)
        state = json.loads(response.stdout)['Status']
        assert state == 'Stopped', (group, state)
    archive.mkdir()
    for group in manifest['groups']:
        for suffix in ['.job.json', '.request.json', '.submission.log']:
            (batch/(group+suffix)).rename(archive/(group+suffix))
    for spec in manifest['datasets'].values():
        spec['memory_gib'] = 500
    manifest['resource_change'] = dict(memory_gib=500, previous_submissions=str(archive))
    save(batch/'manifest.json', manifest)
for group in manifest['groups']:
    req = json.loads((archive/(group+'.request.json')).read_text())
    req['DisplayName'] = 'ndrs-500g-'+group.lower().replace('_', '-')+'-20261107'
    for spec in req['JobSpecs']:
        spec['ResourceConfig']['Memory'] = '500Gi'
    submit_once(batch, group, req)
