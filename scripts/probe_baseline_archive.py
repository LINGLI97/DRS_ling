"""Read-only, targeted search for the missing original benchmark inputs."""
import json
from pathlib import Path
import sys

root=Path('/mnt/legacy_nas')
rows=[]
for rel in ['ling/DRS_ling','cpfs_A100/ling/DRS_ling','workspace/ling/DRS_ling',
            'ling/archives','ling/DRS_ling/ndrs-bench','ling/DRS_ling/datasets_preprocessed']:
    p=root/rel
    rows.append(dict(path=str(p),exists=p.exists(),
                     entries=sorted(x.name for x in p.iterdir()) if p.is_dir() else []))
out=Path(sys.argv[1])
out.write_text(json.dumps(rows,indent=2)+'\n')
print(json.dumps(rows),flush=True)
