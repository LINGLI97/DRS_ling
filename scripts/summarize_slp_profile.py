"""Export heartbeat measurements; inclusive nested timers are not additive."""
import argparse
import csv
import json
from pathlib import Path


def main():
    parser=argparse.ArgumentParser();parser.add_argument('batch',type=Path);args=parser.parse_args()
    rows=[];summary=[]
    for directory in sorted((args.batch/'results').glob('*')):
        log=directory/'run.log'
        if not log.exists():log=directory/'raw.log'
        if not log.exists():continue
        records=[]
        for line in log.read_text().splitlines():
            if not line.startswith('SLP_PROFILE '):continue
            record=dict(key=directory.name)
            for token in line.split()[1:]:
                if '=' not in token:continue
                key,value=token.split('=',1)
                try:value=float(value)
                except ValueError:pass
                record[key]=value
            records.append(record)
        rows.extend(records)
        if records:
            last=dict(records[-1])
            result=directory/'result.json'
            last['diagnostic_status']=json.loads(result.read_text())['status'] if result.exists() else 'running'
            last['note']='300-second diagnostic cap, not a formal 12h rerun; inclusive timers overlap; active unfinished call excluded from cumulative time'
            summary.append(last)
    if rows:
        fields=sorted(set().union(*(r.keys() for r in rows)))
        with (args.batch/'profile_progress.csv').open('w') as f:
            writer=csv.DictWriter(f,fields);writer.writeheader();writer.writerows(rows)
    (args.batch/'profile_summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary,indent=2))


if __name__=='__main__':main()
