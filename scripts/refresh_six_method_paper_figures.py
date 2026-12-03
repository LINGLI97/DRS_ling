"""Refresh six-method paper figures from frozen, validated experiment records.

No experiments are run. Preserve pre-update aggregates in an immutable archive.
"""
import csv
import hashlib
import json
import math
import shutil
import statistics
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

PAPER = Path('/mnt/workspace/ling/DRS_latex/figures/results')
RUN = Path('/mnt/workspace/ling/DRS_ling/build/ranked-prefix-evaluation-20261119')
ARCHIVE = PAPER / 'archive_before_parallel_rrp_20261119'
METHODS = ['SNP', 'SLP', 'MILP', 'DPA', 'RRP', 'CGP']
DATASETS = ['CFD', 'AML', 'Patents', 'Wikipedia_Clickstream', 'XBlock-ETH']
NAMES = ['CFD', 'AML', 'Patents', 'Wikipedia', 'XBlock']
STYLES = {'SNP': ('#e6a77b', '/', '--', '^'),
          'SLP': ('#808080', '', '-', '^'),
          'MILP': ('black', '', '--', 'o'),
          'DPA': ('#798dc2', '-', '-', 'o'),
          'RRP': ('#82b8bd', '+', '-', 'D'),
          'CGP': ('#78a58c', 'xx', '-', 's')}


def read_json(path):
    return json.loads(path.read_text())


def save_json(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n')


def read_csv(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def save_csv(path, rows):
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with path.open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def label(method):
    return 'CGP$^{-}$' if method == 'SNP' else method


def legend(ax, handles, size):
    # Matplotlib fills columns first; reorder to read the requested order by row.
    ax.legend(handles=[handles[i] for i in [0, 3, 1, 4, 2, 5]], ncol=3,
              loc='upper left', fontsize=size, frameon=True, fancybox=True,
              framealpha=1, edgecolor='#d0d0d0', columnspacing=.9, handlelength=1.6)


def save_plot(fig, path):
    fig.tight_layout(pad=.6)
    for ext in ['png', 'pdf']:
        fig.savefig(path.with_suffix('.' + ext), bbox_inches='tight', pad_inches=.06)
    plt.close(fig)


def bar_plot(rows, small=False, timing=False, ram=False):
    lookup = {(r.get('dataset', r.get('setting')), r['method']): r for r in rows}
    field = ('mean_peak_rss_mib' if ram else
             'mean_query_seconds' if small and timing else 'mean_objective' if small else
             'query_seconds' if timing else 'recomputed_objective')
    def value(r):
        if ram:
            return float(r[field]) if r['status'] == 'complete' else None
        if small:
            return float(r[field]) if int(r['valid']) == int(r['expected']) else None
        return float(r[field]) if r.get('validation_passed') and not r.get('display_status') and r.get(field) is not None else None
    vals = [value(lookup[d, m]) for d in DATASETS for m in METHODS]
    vals = [v for v in vals if v is not None and v > 0]
    bottom, top = min(vals) / 2, max(vals) * (35 if timing or ram else 8)
    if timing and not small:
        top = max(top, 43200 * 30)
    fig, ax = plt.subplots(figsize=(8.5, 5.7))
    ax.set_yscale('log'); ax.set_ylim(bottom, top)
    for i, dataset in enumerate(DATASETS):
        for j, method in enumerate(METHODS):
            r = lookup[dataset, method]; v = value(r)
            x = i + (j - 2.5) * .14
            color, hatch, _, _ = STYLES[method]
            if v is not None:
                ax.bar(x, v - bottom, bottom=bottom, width=.14, color=color,
                       hatch=hatch, edgecolor='black', linewidth=1.1)
                if ram and r['run_status'] != 'finished':
                    ax.plot(x, v, marker='x', color='#a52222', ms=7, mew=2)
            elif ram:
                ax.text(x, .03, 'N/A', rotation=90, ha='center',
                        transform=ax.get_xaxis_transform(), fontsize=11)
            elif timing:
                ax.plot(x, 43200, marker='x', color='black', ms=7)
                ax.annotate('Time out', (x, 43200), xytext=(0, -9),
                            textcoords='offset points', rotation=90,
                            ha='center', va='top', fontsize=10)
            else:
                ax.text(x, .02, 'Time out', transform=ax.get_xaxis_transform(),
                        rotation=90, ha='center', va='bottom', fontsize=10)
    ax.set_xlim(-.5, 4.5); ax.set_xticks(range(5), NAMES)
    ylabel = ('Peak RAM (MiB)' if ram else 'Mean solve time (s)' if small and timing else
              'Mean objective value' if small else 'Solve time (s)' if timing else 'Objective value')
    ax.set_ylabel(ylabel, fontsize=22)
    ax.tick_params(axis='x', labelsize=17); ax.tick_params(axis='y', labelsize=21)
    handles = [Patch(facecolor=STYLES[m][0], hatch=STYLES[m][1],
                     edgecolor='black', label=label(m)) for m in METHODS]
    legend(ax, handles, 15)
    name = 'fullgraph_ram' if ram else ('subgraphs' if small else 'fullgraph') + ('_time' if timing else '_solution')
    save_plot(fig, PAPER / ('ram' if ram else 'fullgraph_subgraphs') / name)


def scale_plot(rows, dim, ram=False):
    lookup = {(int(r['setting'] if ram else r['parameter']), r['method']): r for r in rows}
    settings = sorted({s for s, m in lookup})
    fig, ax = plt.subplots(figsize=(6.2, 4.6)); handles = []
    for method in METHODS:
        color, _, ls, marker = STYLES[method]
        yy = []
        for s in settings:
            r = lookup[s, method]
            v = r['mean_peak_rss_mib'] if ram else r['solve_seconds']
            yy.append(float(v) if v not in ['', None] else float('nan'))
        h, = ax.plot(range(5), yy, color=color, ls=ls, marker=marker,
                     lw=2.7, ms=8, label=label(method)); handles.append(h)
        if not ram:
            for i, s in enumerate(settings):
                r = lookup[s, method]
                if r['solve_seconds'] is None:
                    status = r['status']
                    if status == 'memory_limit':
                        ax.text(i, .79, 'Memory limit', transform=ax.get_xaxis_transform(),
                                ha='center', va='bottom', fontsize=9)
                    elif status in ['wall_timeout', 'solver_time_limit']:
                        ax.plot(i, 43200, marker='x', color=color, ms=9, mew=2)
                        ax.annotate('Time out', (i, 43200), xytext=(0, 7),
                                    textcoords='offset points', ha='center', fontsize=9)
    ax.set_yscale('log')
    lo, hi = ax.get_ylim(); ax.set_ylim(lo, hi * 50)
    ax.set_xlim(-.2, 4.2)
    ticks = [f'{s/1e6:g}M' if s >= 1e6 else f'{s//1000}K' if s >= 1000 else str(s) for s in settings]
    ax.set_xticks(range(5), ticks); ax.tick_params(labelsize=16)
    ax.set_xlabel({'nodes': 'Number of nodes', 'edges': 'Number of edges',
                   'layers': 'Number of layers', 'threads': 'Number of threads'}[dim], fontsize=20)
    ax.set_ylabel('Peak RAM (MiB)' if ram else 'Solve time (s)', fontsize=19)
    legend(ax, handles, 12)
    save_plot(fig, PAPER / ('ram' if ram else 'scalability') / (dim + '_ram' if ram else 'time_' + dim))


def main():
    inputs = ['fullgraph_merged.csv', 'subgraphs_merged.csv', 'scalability_merged.csv',
              'ram_summary.csv', 'ram_coverage.json', 'fullgraph_subgraphs/fullgraph_snapshot.json',
              'fullgraph_subgraphs/subgraphs_snapshot.json', 'scalability/snapshot.json',
              'fullgraph_subgraphs/figure_notes.json', 'scalability/figure_notes.json']
    for rel in inputs:
        target = ARCHIVE / rel
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(PAPER / rel, target)
    manifest = read_json(RUN / 'manifest.json')
    records = [json.loads(line) for line in (RUN / 'records.jsonl').read_text().splitlines()]
    records = [r for r in records if r['method'] == 'RRP']
    assert len(records) == 2505 and all(r['validation_passed'] and r['status'] == 'finished' for r in records)
    full = read_json(ARCHIVE / 'fullgraph_subgraphs/fullgraph_snapshot.json')
    small = read_json(ARCHIVE / 'fullgraph_subgraphs/subgraphs_snapshot.json')
    scale = read_json(ARCHIVE / 'scalability/snapshot.json')
    full['rows'] = [r for r in full['rows'] if r['method'] in METHODS]
    small['summary'] = [r for r in small['summary'] if r['method'] in METHODS]
    scale['rows'] = [r for r in scale['rows'] if r['method'] in METHODS]
    changes = []
    for ds in DATASETS:
        r = next(r for r in full['rows'] if r['dataset'] == ds and r['method'] == 'RRP')
        new = next(r for r in records if r['dataset'] == ds and r['family'] == 'full')
        changes.append(dict(dataset=ds, scope='fullgraph', previous_seconds=r['query_seconds'],
                            seconds=new['solve_seconds'], objective=new['recomputed_objective']))
        assert math.isclose(r['recomputed_objective'], new['recomputed_objective'], rel_tol=1e-12)
        r.clear()
        r.update(new, variant='parallel', threads=manifest['threads'],
                 query_seconds=new['solve_seconds'], input=new['path'],
                 binary=manifest['binaries']['RRP']['path'], binary_sha256=manifest['binaries']['RRP']['sha256'],
                 peak_rss_bytes=None, ram_status='not_measured', source_batch=str(RUN))
        rr = [r for r in records if r['dataset'] == ds and r['family'] == 'selected500']
        assert len(rr) == 500 and len({r['sample_id'] for r in rr}) == 500
        r = next(r for r in small['summary'] if r['dataset'] == ds and r['method'] == 'RRP')
        objective = statistics.mean(x['recomputed_objective'] for x in rr)
        assert math.isclose(r['mean_objective'], objective, rel_tol=1e-12)
        changes.append(dict(dataset=ds, scope='selected500', previous_seconds=r['mean_query_seconds'],
                            seconds=statistics.mean(x['solve_seconds'] for x in rr), objective=objective))
        r.update(mean_query_seconds=statistics.mean(x['solve_seconds'] for x in rr),
                 mean_objective=objective, source_batch=str(RUN), expected=500, valid=500)
    audit = dict(date='2026-11-19', methods=METHODS, order=[label(m) for m in METHODS],
                 source=str(RUN), records_sha256=hashlib.sha256((RUN/'records.jsonl').read_bytes()).hexdigest(),
                 threads=manifest['threads'], repetitions=manifest['repetitions'], changes=changes,
                 selections=manifest['selections'], archive=str(ARCHIVE),
                 pending=['RRP scalability reruns', 'RRP CFD injection reruns',
                          'RRP fullgraph peak RSS: current run records phase RSS only'],
                 retained='Historical RRP scalability time and RAM are retained; all other methods unchanged.',
                 ablation='BSP results remain in historical archives and existing ablation tables; absent from main figures.')
    full['parallel_rrp_update'] = audit; small['parallel_rrp_update'] = audit
    save_json(PAPER/'fullgraph_subgraphs/fullgraph_snapshot.json', full)
    save_json(PAPER/'fullgraph_subgraphs/subgraphs_snapshot.json', small)
    save_json(PAPER/'scalability/snapshot.json', scale)
    save_csv(PAPER/'fullgraph_merged.csv', full['rows'])
    save_csv(PAPER/'subgraphs_merged.csv', small['summary'])
    save_csv(PAPER/'scalability_merged.csv', scale['rows'])
    ram = [r for r in read_csv(ARCHIVE/'ram_summary.csv') if r['method'] in METHODS]
    for r in ram:
        if r['experiment'] == 'fullgraph' and r['method'] == 'RRP':
            r.update(measured=0, missing=1, mean_peak_rss_mib='', available_mean_peak_rss_mib='',
                     status='missing', run_status='finished', sources=str(RUN/'records.jsonl'))
    save_csv(PAPER/'ram_summary.csv', ram)
    coverage = read_json(ARCHIVE/'ram_coverage.json')
    coverage.update(date='2026-11-19', parallel_rrp_update=audit)
    coverage['coverage'] = {e: {key: sum(int(r[key]) for r in ram if r['experiment'] == e)
                                     for key in ['expected', 'measured', 'missing']}
                            for e in dict.fromkeys(r['experiment'] for r in ram)}
    save_json(PAPER/'ram_coverage.json', coverage)
    save_json(PAPER/'parallel_rrp_update_20261119.json', audit)
    for rel in ['fullgraph_subgraphs/figure_notes.json', 'scalability/figure_notes.json']:
        notes = read_json(ARCHIVE/rel); notes['parallel_rrp_update'] = audit
        notes['legend'] = 'Two rows, three columns; row-major CGP-minus, SLP, MILP, DPA, RRP, CGP.'
        save_json(PAPER/rel, notes)
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'pdf.fonttype': 42, 'savefig.dpi': 220})
    for timing in [False, True]:
        bar_plot(full['rows'], timing=timing)
        bar_plot(small['summary'], small=True, timing=timing)
    bar_plot([r for r in ram if r['experiment'] == 'fullgraph'], ram=True)
    for dim in ['nodes', 'edges', 'layers', 'threads']:
        scale_plot([r for r in scale['rows'] if r['dimension'] == dim], dim)
        scale_plot([r for r in ram if r['experiment'] == 'scale_' + dim], dim, ram=True)
    print(json.dumps(audit, indent=2))


if __name__ == '__main__':
    main()
