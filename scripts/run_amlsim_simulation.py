"""Run the compiled, pinned AMLSim simulator with a bounded 4 GiB Java heap."""
import argparse
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument('--dataset',type=Path,required=True)
args = ap.parse_args()
out = args.dataset.resolve()
conf = json.loads((out/'config.json').read_text())
target = out/'raw'/conf['general']['simulation_name']
if target.exists():
    raise SystemExit('Refusing to overwrite previous simulation: '+str(target))
(out/'raw').mkdir(exist_ok=True)
vendor = ROOT/'build/vendor/AMLSim'
classpath = str(vendor/'target/classes')+':'+(vendor/'target/classpath.txt').read_text().strip()
command = ['java','-Xms256m','-Xmx4g','-cp',classpath,'amlsim.AMLSim',str(out/'config.json')]
(out/'logs/simulation_command.json').write_text(json.dumps(command,indent=2)+'\n')
with (out/'logs/simulation.log').open('x') as f:
    result = subprocess.run(command,cwd=vendor,stdout=f,stderr=subprocess.STDOUT)
raise SystemExit(result.returncode)
