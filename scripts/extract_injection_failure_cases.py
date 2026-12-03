"""List exploratory FL incomplete-recovery cases; never alter the benchmark."""
import argparse
import csv
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    root = args.directory.resolve()
    protocol = json.loads((root / 'protocol.json').read_text())
    dataset = Path(protocol['dataset'])
    with (dataset / 'index.csv').open() as f:
        cases = list(csv.DictReader(f))
    pairs, hits = [], []
    for case in cases:
        base = root / 'results' / case['case_id']
        fp = base / 'FL/result.json'
        if not fp.exists():
            continue
        fl = json.loads(fp.read_text())
        if fl['status'] != 'completed':
            continue
        for method in ['DPA', 'SLP', 'CGP', 'CGP-', 'MILP']:
            path = base / method / 'result.json'
            if not path.exists():
                continue
            ours = json.loads(path.read_text())
            if ours['status'] != 'completed':
                continue
            pairs.append((method, case['case_id']))
            if not (ours['middle']['exact_match'] and not fl['middle']['exact_match']):
                continue
            hits.append(dict(
                case_id=case['case_id'], method=method, group=case['group'],
                dataset_path=str(dataset / case['path']),
                ours={u: ours[u] for u in ['middle', 'nodes', 'edges']},
                fl={u: fl[u] for u in ['middle', 'nodes', 'edges']},
                middle_f1_gain=ours['middle']['f1'] - fl['middle']['f1'],
                full_pattern_success=ours['nodes']['exact_match'] and ours['edges']['exact_match'],
                fl_native_score_matches=fl.get('native_score_matches'),
                result_paths=[str(path), str(fp)]))
    hits.sort(key=lambda x: (-x['middle_f1_gain'], x['case_id'], x['method']))
    report = dict(
        purpose='Exploratory failure-case analysis, not an unbiased overall comparison',
        criterion='Our selected intermediary set equals injected truth; FL set does not',
        warning='Incomplete recovery is not failure to detect any injected account. Full-pattern recovery is reported separately.',
        total_cases=len(cases),
        completed_pairs={m: sum(a == m for a, _ in pairs) for m in protocol['methods'] if m != 'FL'},
        matching_case_count=len({r['case_id'] for r in hits}), matches=hits)
    output = root / 'fl_incomplete_ours_exact_cases.json'
    temporary = output.with_suffix('.tmp')
    temporary.write_text(json.dumps(report, indent=2) + '\n')
    temporary.replace(output)
    print(json.dumps({k: v for k, v in report.items() if k != 'matches'}, indent=2))
    for row in hits[:6]:
        print(row['case_id'], row['method'], row['middle_f1_gain'], row['full_pattern_success'])


if __name__ == '__main__':
    main()
