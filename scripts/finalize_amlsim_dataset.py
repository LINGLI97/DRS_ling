"""Freeze source snapshots and checksums after construction and verification."""
import argparse
import importlib.metadata
import json
from pathlib import Path
import platform
import shutil
import subprocess
from preprocess_amlsim import digest

ROOT = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument('dataset',type=Path)
args = ap.parse_args()
out = args.dataset.resolve()
code = out/'code'
code.mkdir(exist_ok=False)
for name in ['setup_amlsim_dataset.py','run_amlsim_compat.py','run_amlsim_simulation.py',
             'preprocess_amlsim.py','verify_amlsim_dataset.py','test_preprocess_amlsim.py',
             'smoke_amlsim_dataset.py','finalize_amlsim_dataset.py','fullgraph_12h.py']:
    shutil.copy2(ROOT/'scripts'/name,code/name)
vendor = ROOT/'build/vendor/AMLSim'
for filename in ['pom.xml','LICENSE']:
    if (vendor/filename).is_file():
        shutil.copy2(vendor/filename,code/('AMLSim_'+filename))
info = dict(python=platform.python_version(),numpy=importlib.metadata.version('numpy'),
    isolated_python_dependencies={'networkx':'1.11','decorator':'4.4.2'},
    java=subprocess.run(['java','-version'],capture_output=True,text=True,check=True).stderr.strip(),
    mason_url='https://people.cs.gmu.edu/~eclab/projects/mason/mason.20.jar',
    mason_sha256=digest(vendor/'jars/mason.20.jar'),
    source_commit=subprocess.check_output(['git','-C',str(vendor),'rev-parse','HEAD'],text=True).strip(),
    official_source_modified=bool(subprocess.check_output(['git','-C',str(vendor),'diff','--name-only'],text=True).strip()))
(out/'build_provenance.json').write_text(json.dumps(info,indent=2)+'\n')
manifest = {str(p.relative_to(out)):digest(p) for p in sorted(out.rglob('*'))
            if p.is_file() and p.name!='sha256.json'}
(out/'sha256.json').write_text(json.dumps(manifest,indent=2)+'\n')
print('Frozen',len(manifest),'files:',out)
