"""Audit all sample files and mappings against the frozen per-dataset manifests."""
import argparse
import csv
import json
from pathlib import Path
from prepare_ndrs_samples import read_small,structural,DATASETS
from preprocess_aml_usd import digest


def main():
    p=argparse.ArgumentParser();p.add_argument('root',type=Path)
    p.add_argument('--datasets',nargs='+',choices=DATASETS,default=DATASETS)
    p.add_argument('--count',type=int,default=500)
    a=p.parse_args();records=[]
    manifests=sorted(a.root.glob('*/manifest.json'))
    assert len(a.datasets)==len(set(a.datasets))
    assert {m.parent.name for m in manifests}==set(a.datasets),'Unexpected or missing datasets'
    for manifest in manifests:
        data=json.loads(manifest.read_text());assert digest(Path(data['parent']))==data['parent_sha256']
        with Path(data['parent']).open() as f:
            assert int(next(f))==-1
            parent_sizes=[int(next(f)) for _ in range(int(next(f)))]
        hashes=set();assert len(data['rows'])==data['count']==a.count
        assert {r['sample_id'] for r in data['rows']}==set(range(a.count))
        for row in data['rows']:
            path=Path(row['path']);assert digest(path)==row['sha256']
            assert digest(path.with_suffix('.mapping.csv'))==row['mapping_sha256']
            assert row['seed']==data['seed0']+row['sample_id']
            sizes,weights,adj,edges=read_small(path);report=structural(sizes,weights,adj)
            assert sizes==row['layers'] and sum(sizes)==row['nodes'] and len(edges)==row['edges']
            for key,value in report.items():assert row[key]==value
            with path.with_suffix('.mapping.csv').open() as f:maps=list(csv.DictReader(f))
            local=set();parents=set()
            for r in maps:
                l,j,v=int(r['layer']),int(r['sample_local']),int(r['parent_local'])
                assert 0<=l<len(sizes) and 0<=j<sizes[l] and 0<=v<parent_sizes[l]
                assert (l,j) not in local and (l,v) not in parents
                local.add((l,j));parents.add((l,v))
            assert local==set(weights);assert row['sha256'] not in hashes;hashes.add(row['sha256'])
            records.append(dict(dataset=row['dataset'],sample_id=row['sample_id'],nodes=sum(sizes),edges=len(edges),
                                seed=row['seed'],sha256=row['sha256'],passed=True,**report))
        print(manifest.parent.name,len(hashes),'independent collection checks passed',flush=True)
    assert len(records)==len(a.datasets)*a.count
    with (a.root/'sample_validation.csv').open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(records[0]));w.writeheader();w.writerows(records)
    print(f'All {len(records)} samples passed',flush=True)


if __name__=='__main__':main()
