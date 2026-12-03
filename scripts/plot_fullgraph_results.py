"""Plot recorded full-graph results without treating failed runs as timings."""
import csv
import json
from collections import Counter
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import ListedColormap, LogNorm
from matplotlib.patches import Patch

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'build/ndrs-bench'
BATCHES = ['fullgraph12h-20261009-040510', 'oom1600-20261009-083832',
           'snpfix-20261009-112221', 'dblp-snpfix1600-20261009-150216']
OUT = BASE / 'visualizations_fullgraph_20261010'
DATASETS = ['CFD', 'AML', 'Patents', 'Wikipedia_Clickstream', 'XBlock-ETH', 'DBLP']
COLS = [('MILP', 'parallel')] + [(m, v) for m in ['DPA', 'SNP', 'SLP', 'CGP'] for v in ['serial', 'parallel']]
LABELS = [m + ('-16' if v == 'parallel' else '-1') for m, v in COLS]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((BASE / BATCHES[0] / 'manifest.json').read_text())
    latest = {c['key']: dict(c, status='no_result', batch=BATCHES[0]) for c in manifest['cases']}
    runs = {}
    for batch in BATCHES:
        runs[batch] = {}
        for f in sorted((BASE / batch / 'results').glob('*/result.json')):
            r = json.loads(f.read_text())
            if r['key'] not in latest or f.parent.name != r['key']:
                continue
            r.update(batch=batch, source=str(f.relative_to(ROOT)))
            latest[r['key']] = r
            runs[batch][r['key']] = r
    rows = [latest[f'{d}_{m}_{v}'] for d in DATASETS for m, v in COLS]
    fields = ['key', 'dataset', 'method', 'variant', 'threads', 'batch', 'source', 'status',
              'validation_passed', 'build_seconds', 'query_seconds', 'wall_seconds',
              'peak_rss_bytes', 'index_size_bytes', 'index_size_status', 'binary_sha256']
    with (OUT / 'results.csv').open('w') as f:
        w = csv.DictWriter(f, fields, extrasaction='ignore'); w.writeheader(); w.writerows(rows)
    def state(r):
        if r.get('validation_passed') is True: return 0
        return {'wall_timeout': 1, 'process_error': 2, 'invalid_or_no_solution': 3}.get(r['status'], 4)
    states = np.array([state(r) for r in rows]).reshape(6, 9)
    names = ['Validated', '12h timeout', 'Process error', 'Invalid / no solution', 'No result record']
    colors = ['#b9dfc7', '#f6d28d', '#efaaa5', '#d6b8de', '#e3e7ec']
    plt.rcParams.update({'font.size': 10, 'savefig.dpi': 170})
    fig, axes = plt.subplots(2, 2, figsize=(18, 10), layout='constrained')
    ax = axes[0, 0]; ax.imshow(states, cmap=ListedColormap(colors), vmin=-.5, vmax=4.5, aspect='auto')
    for i, r in enumerate(rows):
        tag = ['OK', 'TIME', 'ERR', 'INVALID', 'N/R'][state(r)]
        if r['batch'] != BATCHES[0]: tag += '*'
        ax.text(i % 9, i // 9, tag, ha='center', va='center', fontsize=9)
    ax.set_title('Outcome: latest recorded attempt per configuration')
    ax.legend(handles=[Patch(color=c, label=n) for c, n in zip(colors, names)],
              loc='upper center', bbox_to_anchor=(.5, -.17), ncol=3, fontsize=8)
    for ax, field, title in [(axes[0, 1], 'query_seconds', 'Query / solve time (seconds; validated only)'),
                              (axes[1, 0], 'build_seconds', 'Recorded build phase (seconds; validated only)'),
                              (axes[1, 1], 'peak_rss_bytes', 'Peak process RSS (GiB; includes failed / timed-out runs)')]:
        vals = np.full((6, 9), np.nan)
        for i, r in enumerate(rows):
            value = r.get(field)
            if value is not None and (field == 'peak_rss_bytes' or state(r) == 0):
                vals[i // 9, i % 9] = value / 2**30 if field == 'peak_rss_bytes' else value
        cmap = plt.get_cmap('YlGnBu').copy(); cmap.set_bad('#edf0f4')
        im = ax.imshow(vals, cmap=cmap, norm=LogNorm(), aspect='auto')
        for y in range(6):
            for x in range(9):
                v = vals[y, x]
                label = '—' if np.isnan(v) else f'{v:.2g}'
                ax.text(x, y, label, ha='center', va='center', fontsize=8,
                        color='white' if np.isfinite(v) and im.norm(v) > .6 else '#182735')
        ax.set_title(title); fig.colorbar(im, ax=ax, shrink=.75)
    for ax in axes.flat:
        ax.set_xticks(range(9), LABELS, rotation=35, ha='right')
        ax.set_yticks(range(6), ['CFD', 'AML', 'Patents', 'Wikipedia', 'XBlock-ETH', 'DBLP'])
    fig.suptitle('NDRS full-graph experiments | 1 vs 16 CPU threads | 12-hour limit\n'
                 '* = retry / fixed version; historical versions retained where not rerun. Index size: N/A (no index).', fontsize=15)
    fig.savefig(OUT / 'overview.png'); fig.savefig(OUT / 'overview.pdf'); plt.close(fig)
    speed = np.full((6, 4), np.nan); pairs = []
    for y, d in enumerate(DATASETS):
        for x, m in enumerate(['DPA', 'SNP', 'SLP', 'CGP']):
            a, b = latest[f'{d}_{m}_serial'], latest[f'{d}_{m}_parallel']
            if a['batch'] == b['batch'] and all(r.get('validation_passed') is True and r.get('query_seconds', 0) > 0 for r in [a, b]):
                speed[y, x] = a['query_seconds'] / b['query_seconds']
                pairs.append(dict(dataset=d, method=m, speedup=speed[y, x], batch=a['batch']))
    fig, ax = plt.subplots(figsize=(9, 5.5), layout='constrained')
    cmap = plt.get_cmap('RdYlGn').copy(); cmap.set_bad('#edf0f4')
    im = ax.imshow(speed, cmap=cmap, norm=LogNorm(vmin=.5, vmax=16), aspect='auto')
    for y in range(6):
        for x in range(4):
            ax.text(x, y, 'N/A' if np.isnan(speed[y, x]) else f'{speed[y, x]:.2f}x', ha='center', va='center')
    ax.set_xticks(range(4), ['DPA', 'SNP', 'SLP', 'CGP'])
    ax.set_yticks(range(6), ['CFD', 'AML', 'Patents', 'Wikipedia', 'XBlock-ETH', 'DBLP'])
    ax.set_title('Query speedup = serial time / 16-thread time\nValidated pairs from the same batch only; single runs, no error bars')
    fig.colorbar(im, ax=ax, label='Speedup (log scale)')
    fig.savefig(OUT / 'speedup.png'); fig.savefig(OUT / 'speedup.pdf'); plt.close(fig)
    (OUT / 'speedup.json').write_text(json.dumps(pairs, indent=2))
    print(json.dumps({'output': str(OUT), 'outcomes': dict(Counter(names[state(r)] for r in rows)), 'speedups': pairs}, indent=2))


if __name__ == '__main__':
    main()
