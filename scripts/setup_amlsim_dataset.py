"""Freeze the official 10K preset and config without changing upstream files."""
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
vendor = ROOT / 'build/vendor/AMLSim'
out = ROOT / 'datasets_preprocessed/AMLSim_20261202'
out.mkdir(exist_ok=False)
shutil.copytree(vendor / 'paramFiles/10K', out / 'parameters')
conf = json.loads((vendor / 'conf.json').read_text())
conf['general']['simulation_name'] = 'amlsim_10k_seed0'
conf['input']['directory'] = str(out / 'parameters')
conf['temporal']['directory'] = str(out / 'generator')
conf['output']['directory'] = str(out / 'raw')
(out / 'logs').mkdir()
(out / 'config.json').write_text(json.dumps(conf, indent=2) + '\n')
(out / 'source.json').write_text(json.dumps({
    'repository': 'https://github.com/IBM/AMLSim',
    'commit': subprocess.check_output(['git', '-C', str(vendor), 'rev-parse', 'HEAD'], text=True).strip(),
    'preset': 'paramFiles/10K', 'kind': 'synthetic account transactions',
    'seed': 0, 'steps': 720,
    'balance_source': 'AMLSim-generated initial account balances, not inferred from transaction totals',
}, indent=2) + '\n')
print(out)
