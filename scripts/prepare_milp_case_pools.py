"""Extract original one-hop context around old illustrative seeds for fresh MILP input search."""
import json
from pathlib import Path
import subprocess
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'build/case-studies/milp-paper-cases-20261203/pools'
OUT.mkdir(exist_ok=False)
cases={'Patents':ROOT/'build/case-studies/ratio10-real-20261122/Patents/case_00026',
 'Wikipedia_Clickstream':ROOT/'build/case-studies/ratio10-real-20261122/Wikipedia_computing_context/case_00279'}
for name,case in cases.items():
    r=json.loads((case/'result.json').read_text()); path=OUT/(name+'_seeds.txt')
    path.write_text(''.join(str(n['parent_global_id'])+'\n' for n in r['selected_nodes']))
    with (OUT/(name+'.log')).open('w') as f:
        subprocess.run([str(ROOT/'build/bin/extract_case_neighborhood'),
            str(ROOT/'datasets_preprocessed'/name/'graph_ndrs_local.txt'),str(path),str(OUT/name)],
            stdout=f,stderr=subprocess.STDOUT,check=True)
    print('Extracted',name,flush=True)
