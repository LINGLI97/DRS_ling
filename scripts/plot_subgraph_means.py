"""Read-only experiment snapshot; write mean plots and auditable CSVs to CPFS."""
import argparse
import csv
import json
import math
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from pathlib import Path
from statistics import fmean

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

DATASETS = ['CFD', 'AML', 'Patents', 'Wikipedia_Clickstream', 'XBlock-ETH']
METHODS = ['MILP', 'DPA', 'SNP', 'SLP', 'CGP']
COLORS = ['#8064a2', '#2878b5', '#e49b24', '#41a57a', '#d65f5f']


def average(values):
    values = [x for x in values if x is not None and math.isfinite(x)]
    return fmean(values) if values else None


def write_csv(path, rows):
    with path.open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('batch', type=Path)
    parser.add_argument('--methods', nargs='+', choices=METHODS, default=METHODS)
    parser.add_argument('--target-nodes', type=int)
    args = parser.parse_args()
    batch = args.batch.resolve()
    methods = list(dict.fromkeys(args.methods))
    colors = [COLORS[METHODS.index(m)] for m in methods]
    manifest = json.loads((batch/'manifest.json').read_text())
    expected = {d:len(manifest['samples'][d]) for d in DATASETS}
    now = datetime.now(timezone.utc)
    out = batch / ('mean_figures_' + now.strftime('%Y%m%d-%H%M%S'))
    out.mkdir()
    paths = list((batch / 'results').glob('*/result.json'))
    with ThreadPoolExecutor(max_workers=16) as pool:
        rows = list(pool.map(lambda p: json.loads(p.read_text()), paths))
    rows = [r for r in rows if r['variant'] == 'parallel']
    lookup = {(r['dataset'], r['sample_id'], r['method']): r for r in rows}
    progress = {d: json.loads((batch / (d + '.progress.json')).read_text()) for d in DATASETS}
    stats, cases = [], []
    for d in DATASETS:
        common = [s['sample_id'] for s in manifest['samples'][d] if all(
            lookup.get((d, s['sample_id'], m), {}).get('validation_passed') for m in methods)]
        for m in methods:
            group = [r for r in rows if r['dataset'] == d and r['method'] == m]
            valid = [r for r in group if r.get('validation_passed')]
            ratios = []
            for r in group:
                ref = lookup.get((d, r['sample_id'], 'MILP'), {})
                optimum = ref.get('recomputed_objective') if ref.get('validation_passed') and ref.get('optimality_proved') else None
                quality = r['recomputed_objective'] / optimum if r.get('validation_passed') and optimum is not None and optimum > 0 else None
                if quality is not None:
                    ratios.append(quality)
                cases.append(dict(dataset=d, method=m, sample_id=r['sample_id'], status=r['status'],
                                  validated=bool(r.get('validation_passed')), objective=r.get('recomputed_objective'),
                                  query_seconds=r.get('query_seconds'), build_seconds=r.get('build_seconds'),
                                  milp_proven_optimum=optimum, solution_quality=quality))
            matched = [lookup[(d, i, m)] for i in common]
            stats.append(dict(dataset=d, method=m, expected=expected[d], ended=len(group), valid=len(valid),
                              failed=len(group)-len(valid), pending=expected[d]-len(group),
                              mean_objective=average([r.get('recomputed_objective') for r in valid]),
                              mean_query_seconds=average([r.get('query_seconds') for r in valid]),
                              mean_build_seconds=average([r.get('build_seconds') for r in valid]),
                              quality_n=len(ratios), mean_quality=average(ratios),
                              common_n=len(common), common_mean_objective=average([r['recomputed_objective'] for r in matched]),
                              common_mean_query_seconds=average([r.get('query_seconds') for r in matched]),
                              statuses=json.dumps(dict(Counter(r['status'] for r in group)))))
    write_csv(out / 'means.csv', stats)
    write_csv(out / 'cases.csv', cases)
    (out / 'snapshot.json').write_text(json.dumps(dict(at_utc=now.isoformat(), progress=progress, results=rows), indent=2))
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 11,
                         'axes.spines.top': False, 'axes.spines.right': False, 'savefig.dpi': 170})
    for field, count_field, name, title, ylabel, log in [
        ('mean_objective', 'valid', 'mean_solution', 'Mean Solution Objective', 'Mean objective (log scale; higher is better)', True),
        ('mean_query_seconds', 'valid', 'mean_time', 'Mean Solve Time', 'Mean solve time (seconds, log scale; lower is better)', True),
        ('mean_quality', 'quality_n', 'mean_quality', 'Mean Solution Quality', 'Mean of objective / MILP-proven optimum', False),
    ]:
        fig, ax = plt.subplots(figsize=(17, 7))
        fig.subplots_adjust(left=.08, right=.99, top=.76, bottom=.23)
        if log:
            ax.set_yscale('log')
        values = [r[field] for r in stats if r[field] is not None and r[field] > 0]
        ax.set_ylim((min(values)*.45, max(values)*8) if log else (0, 1.25))
        ax.grid(axis='y', alpha=.2)
        ax.set_axisbelow(True)
        for di, d in enumerate(DATASETS):
            if di % 2 == 0:
                ax.axvspan(di-.48, di+.48, color='#f3f5f7', zorder=0)
            for mi, m in enumerate(methods):
                r = next(r for r in stats if r['dataset'] == d and r['method'] == m)
                step = .82/len(methods)
                x = di + (mi-(len(methods)-1)/2)*step
                value, n = r[field], r[count_field]
                if value is not None and (value > 0 or not log):
                    ax.bar(x, value, width=step*.85, color=colors[mi], hatch='///' if n < expected[d] else None,
                           edgecolor='#ffffff', linewidth=.5)
                    ax.annotate(f'{value:.3g}\nn={n}', (x, value), xytext=(0, 5), textcoords='offset points',
                                ha='center', va='bottom', fontsize=8)
                else:
                    label = 'Waiting for MILP' if m != 'MILP' else 'Waiting for license'
                    ax.text(x, .03, label, transform=ax.get_xaxis_transform(), rotation=90,
                            ha='center', va='bottom', color=colors[mi], fontsize=9)
        ax.set_xticks(range(5), ['CFD', 'AML', 'Patents', 'Wikipedia', 'XBlock'])
        ax.set_xlim(-.5, 4.5)
        ax.set_ylabel(ylabel)
        if not log:
            ax.axhline(1, color='#777', linestyle='--', linewidth=.8)
        fig.suptitle('Random Subgraphs | ' + title, fontsize=21, y=.98)
        stamp = now.astimezone(timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M')
        count_label = str(next(iter(expected.values()))) if len(set(expected.values()))==1 else 'Variable count of'
        size_label = f' (target ~{args.target_nodes:,} nodes)' if args.target_nodes else ''
        fig.text(.5, .92, count_label+' subgraphs per dataset'+size_label+' | Parallel: 16 configured threads | '+stamp+' UTC+8', ha='center')
        fig.legend(handles=[Patch(facecolor=c, label=m) for c,m in zip(colors,methods)],
                   loc='upper center', bbox_to_anchor=(.5,.89), ncol=len(methods), frameon=False)
        note = 'Arithmetic means over valid results only; missing/invalid results are NOT counted as zero. Labels give sample counts (n).\n'
        note += 'Hatching: incomplete valid coverage. Methods may use different subsets; common-subset means are also provided in means.csv.\n'
        if field == 'mean_quality':
            note += 'Quality is averaged per subgraph, using only a validated MILP-proven optimum; it is not a ratio of overall means.'
        elif field == 'mean_query_seconds':
            note += 'Solve time excludes graph construction and validation. Build-time means are included in means.csv.'
        else:
            note += 'Raw objective magnitudes are dataset-specific. Use the quality chart for comparison against proven optimal solutions.'
        fig.text(.08, .055, note, color='#555', fontsize=10, linespacing=1.6)
        for ext in ['png','pdf']:
            fig.savefig(out / (name+'.'+ext))
        plt.close(fig)
    print(out)
    print(json.dumps(stats, indent=2))


if __name__ == '__main__':
    main()
