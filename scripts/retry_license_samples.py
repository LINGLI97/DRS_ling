"""Retry only fixed representative MILP inputs that failed license connectivity."""
import argparse
import json
from pathlib import Path
from check_new_dataset_algorithms import legacy,run_case


def main():
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);a=p.parse_args();a.root=a.root.resolve()
    assert (a.root/'summary.json').exists(),'Wait until main driver has completed; no concurrent solver queue'
    rows=[json.loads(p.read_text()) for p in a.root.glob('*/validation.json')]
    retry=[]
    for row in rows:
        if row['scope']!='sample000' or row['method']!='MILP' or row.get('failure_category')!='license_or_license_service':continue
        graph=Path(row['input']);ds=legacy.load_dataset(str(graph))
        for attempt in (1,2):
            case=run_case(a.root,row['dataset'],f'sample000_retry{attempt}',graph,ds,'MILP',True,45)
            retry.append(case)
            if case['validation_passed'] or case.get('failure_category')!='license_or_license_service':break
    (a.root/'license_retries.json').write_text(json.dumps(retry,indent=2)+'\n')


if __name__=='__main__':main()
