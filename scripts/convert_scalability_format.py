"""Convert frozen packed synthetic inputs to the unchanged legacy validator format.

Never overwrite source inputs or mutate an active experiment manifest.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(8*1024*1024),b''):h.update(block)
    return h.hexdigest()


def convert(source,destination,cfg):
    with source.open('rb') as src,destination.open('xb') as dst:
        seed=int(src.readline());layers=int(src.readline())
        sizes=list(map(int,src.readline().split()));edges=int(src.readline())
        assert seed==cfg['seed'] and len(sizes)==layers==cfg['layers']
        assert sum(sizes)==cfg['nodes'] and edges==cfg['edges']
        assert not src.readline().strip()
        dst.write(('-1\n'+str(layers)+'\n'+''.join(str(s)+'\n' for s in sizes)+str(edges)+'\n').encode())
        for size in sizes:
            weights=src.readline().split()
            assert len(weights)==size
            # Preserve numeric tokens exactly; only whitespace changes.
            dst.write(b'\n'.join(weights)+b'\n')
        # Edges are already one triple per line: copy verbatim.
        shutil.copyfileobj(src,dst,8*1024*1024)


def main():
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('destination',type=Path)
    p.add_argument('--validator',type=Path,default=Path('build/bin/validate_streamed_graph'))
    a=p.parse_args();a.destination.mkdir(parents=True,exist_ok=False)
    plan=json.loads((a.source/'plan.json').read_text())
    plan['format']='legacy: -1 sentinel; one layer size and one weight per line; seed retained in graph metadata'
    plan['converted_from']=str(a.source.resolve())
    (a.destination/'plan.json').write_text(json.dumps(plan,indent=2)+'\n')
    shutil.copy2(Path(__file__),a.destination/'conversion_source.py')
    reports=[]
    for key,cfg in plan['graphs'].items():
        start=time.monotonic();source=a.source/(key+'.txt');dest=a.destination/(key+'.txt')
        old=json.loads((a.source/(key+'.json')).read_text());assert sha(source)==old['sha256']
        partial=dest.with_suffix('.partial');convert(source,partial,cfg)
        check=json.loads(subprocess.check_output([str(a.validator.resolve()),str(partial)],text=True))
        assert check['passed'] and check['nodes']==cfg['nodes'] and check['edges']==cfg['edges']
        partial.rename(dest)
        metadata=dict(nodes=cfg['nodes'],edges=cfg['edges'],layers=cfg['layers'],seed=cfg['seed'],
                      validation=check,sha256=sha(dest),source_sha256=old['sha256'],source_path=str(source),
                      bytes=dest.stat().st_size,conversion_seconds=time.monotonic()-start,
                      transformation='Only header sentinel and whitespace; topology, weights, labels and edge order unchanged')
        (a.destination/(key+'.json')).write_text(json.dumps(metadata,indent=2)+'\n')
        reports.append(dict(graph=key,**metadata));print(key,'validated',flush=True)
    (a.destination/'conversion_summary.json').write_text(json.dumps(dict(passed=True,count=len(reports),graphs=reports),indent=2)+'\n')


if __name__=='__main__':main()
