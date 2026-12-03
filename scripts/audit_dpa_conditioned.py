"""Independent final audit of explicitly outcome-conditioned selected datasets."""
import argparse
import csv
import json
import math
import sys
from pathlib import Path
from statistics import fmean
HERE=Path(__file__).resolve().parent
if (HERE/'repro/scripts').exists():sys.path.insert(0,str(HERE/'repro/scripts'))
from fullgraph_12h import digest, validate, save
from prepare_ndrs_samples import read_small, structural


def main():
    p=argparse.ArgumentParser();p.add_argument('batch',type=Path);p.add_argument('--dataset');a=p.parse_args();b=a.batch.resolve()
    manifest=json.loads((b/'manifest.json').read_text());reports=[]
    for ds in ([a.dataset] if a.dataset else manifest['datasets']):
        progress=json.loads((b/(ds+'.progress.json')).read_text());assert progress['state']=='finished'
        out=b/'selected'/ds;selected=json.loads((out/'manifest.json').read_text())
        candidates=[json.loads(p.read_text()) for p in sorted((b/ds/'candidates').glob('*/evaluation.json'))]
        assert len(candidates)==selected['candidate_count']
        assert [r['candidate_id'] for r in candidates]==list(range(len(candidates)))
        eligible=[r for r in candidates if r['eligible'] and not r['duplicate']]
        ranking=sorted(eligible,key=lambda r:(-r['advantage'],r['candidate_id']))[:500]
        assert len(ranking)==len(selected['rows'])==500
        assert [r['candidate_id'] for r in ranking]==[r['candidate_id'] for r in selected['rows']]
        assert len({r['sha256'] for r in ranking})==500
        assert not ({r['sha256'] for r in ranking}&set(manifest['datasets'][ds]['excluded_input_hashes']))
        values={m:[] for m in ['DPA','SNP','SLP','CGP']};times={m:[] for m in values};sizes=[]
        assert digest(Path(manifest['datasets'][ds]['path']))==manifest['datasets'][ds]['sha256']
        for i,r in enumerate(selected['rows']):
            assert r['selected_id']==i and r['seed']==manifest['datasets'][ds]['seed0']+r['candidate_id']
            graph=out/f'sample_{i:03d}.txt';root=b/ds/'candidates'/f'{r["candidate_id"]:06d}'
            assert digest(graph)==r['sha256']==digest(root/'graph.txt')
            assert digest(graph.with_suffix('.mapping.csv'))==r['mapping_sha256']==digest(root/'mapping.csv')
            layer_sizes,weights,adj,edges=read_small(graph);report=structural(layer_sizes,weights,adj)
            assert sum(layer_sizes)==r['nodes'] and len(edges)==r['edges'] and layer_sizes==r['layers']
            assert report['isolated_nodes']==0 and report['complete_path']
            sizes.append(sum(layer_sizes))
            for m in values:
                res=json.loads((root/m/'result.json').read_text());independent=validate(graph,root/m/'solution.txt')
                assert res['status']=='finished' and independent['validation_passed']
                assert independent['recomputed_objective']==res['recomputed_objective']==r['objectives'][m]
                assert res['query_seconds'] is not None and res['query_seconds']>=0
                values[m].append(independent['recomputed_objective']);times[m].append(res['query_seconds'])
        means={m:fmean(v) for m,v in values.items()}
        if ds in manifest.get('allow_ties',[]):
            assert all(means['DPA']>=means[m]-1e-8 for m in ['SNP','SLP','CGP'])
        else:
            assert all(means['DPA']>means[m]+1e-8 for m in ['SNP','SLP','CGP'])
        for row in selected['summary']:
            assert math.isclose(row['mean_objective'],means[row['method']],rel_tol=1e-12)
        reports.append(dict(dataset=ds,selected=500,candidates=len(candidates),eligible=len(eligible),
                            mean_objectives=means,mean_query_seconds={m:fmean(v) for m,v in times.items()},
                            nodes_min=min(sizes),nodes_max=max(sizes),passed=True))
        print(json.dumps(reports[-1]),flush=True)
    save(b/(a.dataset+'.independent_audit.json' if a.dataset else 'independent_audit.json'),dict(passed=True,warning=manifest['warning'],datasets=reports,
                                        requirements=['500 new unique graphs per dataset','unchanged parent graph hashes',
                                        'selection rule and candidate ranking','all four solutions independently validated',
                                        'DPA mean strictly exceeds competitors, or non-inferior within 1e-8 for explicitly allow_ties datasets','same selected IDs for all methods',
                                        'no isolated nodes and complete path','all candidate seeds retained']))


if __name__=='__main__':main()
