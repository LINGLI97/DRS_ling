"""Skip unstarted repeats without restarting frozen same-host DLC workers.

Explicit skipped results are scheduling receipts, NEVER measurements. Existing
or active attempts are untouched. Reporting selects repeat=0, not the fastest.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from fullgraph_12h import save


def apply(batch, dimensions):
    m=json.loads((batch/'manifest.json').read_text())
    cases=[c for c in m['cases'] if c['dimension'] in dimensions]
    skipped=[];preserved=[]
    for c in cases:
        if c['repeat']==0:
            continue
        directory=batch/'results'/c['key']
        directory.parent.mkdir(exist_ok=True)
        try:
            directory.mkdir()
        except FileExistsError:
            preserved.append(c['key'])
            continue
        save(directory/'result.json',dict(c,status='skipped_by_user',
             diagnostic='Single-run policy: unstarted repeat cancelled, no solver executed',
             query_seconds=None,build_seconds=None,wall_seconds=None,
             validation_passed=False,optimality_proved=False,
             recomputed_objective=None,excluded_from_reporting=True,
             utc=datetime.now(timezone.utc).isoformat()))
        skipped.append(c['key'])
    policy=dict(updated_utc=datetime.now(timezone.utc).isoformat(),
        dimensions=dimensions,run_repeats=1,report_repeat=0,
        expected_reported_cases=sum(c['repeat']==0 for c in cases),
        per_dimension={d:sum(c['dimension']==d and c['repeat']==0 for c in cases) for d in dimensions},
        skipped_unstarted=skipped,preserved_existing_or_started=preserved,
        note='Original manifest is provenance, not the effective repetition count. '
             'Skipped entries are cancellation receipts, not completed measurements. '
             'Existing repeats remain archived and excluded; active attempts may finish. '
             'Frozen code, host, graph, WLS ordering, and all repeat=0 cases unchanged.')
    save(batch/'single_run_policy.json',policy)
    print(json.dumps(dict(batch=str(batch),skipped=len(skipped),preserved=len(preserved),
                         effective_cases=policy['expected_reported_cases'])))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--batch',type=Path,required=True)
    p.add_argument('--dimensions',nargs='+',required=True,choices=['nodes','edges','layers','threads'])
    a=p.parse_args();apply(a.batch,a.dimensions)
