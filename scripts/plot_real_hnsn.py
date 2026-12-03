"""Restyle frozen full-graph and selected-subgraph results as HNSN runtime_real."""
import argparse
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

DATASETS = ['CFD', 'AML', 'Patents', 'Wikipedia_Clickstream', 'XBlock-ETH']
METHODS = ['MILP', 'DPA', 'SLP', 'SNP', 'CGP']
STYLES = [('black', ''), ('#798dc2', '-'), ('#808080', ''),
          ('white', '/'), ('#b5c9bb', 'xx')]


def draw(rows, small, timing, out):
    field = ('mean_query_seconds' if timing else 'mean_objective') if small else (
        'query_seconds' if timing else 'recomputed_objective')
    def valid(r):
        return (r['valid'] == r['expected'] if small else
                r.get('validation_passed') and not r.get('display_status'))
    values = [r[field] for r in rows if valid(r) and r.get(field) and r[field] > 0]
    assert values
    bottom = min(values) / 2
    top = max(values) * (35 if timing else 8)
    if timing and not small:
        top = max(top, 43200 * 30)
    fig, ax = plt.subplots(figsize=(8.5, 5.7))
    ax.set_yscale('log')
    ax.set_ylim(bottom, top)
    for i, ds in enumerate(DATASETS):
        for j, (method, (color, hatch)) in enumerate(zip(METHODS, STYLES)):
            r = next(r for r in rows if r['dataset'] == ds and r['method'] == method)
            x = i + (j - 2) * .165
            if valid(r) and r.get(field) is not None:
                assert r[field] > 0, 'Log axis cannot show nonpositive values'
                ax.bar(x, r[field] - bottom, bottom=bottom, width=.165,
                       color=color, hatch=hatch, edgecolor='black', linewidth=1.1)
            else:
                status = r.get('display_status', r.get('status', 'running'))
                label = 'Time out' if status == 'wall_timeout' else 'Running'
                if timing and label == 'Time out':
                    ax.plot(x, 43200, marker='x', color='black', ms=7)
                    ax.annotate(label, (x, 43200), xytext=(0, -9),
                                textcoords='offset points', rotation=90,
                                ha='center', va='top', fontsize=10)
                else:
                    ax.text(x, .02, label, transform=ax.get_xaxis_transform(),
                            rotation=90, ha='center', va='bottom', fontsize=10)
    ax.set_xlim(-.5, 4.5)
    ax.set_xticks(range(5), ['CFD', 'AML', 'Patents', 'Wikipedia', 'XBlock'])
    ylabel = ('Mean solve time (s)' if small else 'Solve time (s)') if timing else (
        'Mean objective' if small else 'Objective value')
    ax.set_ylabel(ylabel + ' (logscale)', fontsize=22)
    ax.tick_params(axis='x', labelsize=17)
    ax.tick_params(axis='y', labelsize=21)
    ax.grid(False)
    for spine in ax.spines.values():
        spine.set_visible(True)
        spine.set_linewidth(1)
    handles = [Patch(facecolor=c, hatch=h, edgecolor='black', label=m)
               for m, (c, h) in zip(METHODS, STYLES)]
    ax.legend(handles=handles, ncol=3, loc='upper left', fontsize=15,
              frameon=True, fancybox=True, framealpha=1, edgecolor='#d0d0d0',
              columnspacing=1.1, handlelength=2)
    fig.tight_layout(pad=.6)
    name = ('subgraphs' if small else 'fullgraph') + ('_time' if timing else '_solution')
    for ext in ['png', 'pdf']:
        fig.savefig(out / f'{name}.{ext}', bbox_inches='tight', pad_inches=.06)
    plt.close(fig)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--fullgraph', type=Path, required=True)
    p.add_argument('--subgraphs', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=False)
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'pdf.fonttype': 42,
                         'ps.fonttype': 42, 'savefig.dpi': 220})
    full = json.loads(a.fullgraph.read_text())
    small = json.loads(a.subgraphs.read_text())
    rows = [r for r in full['rows'] if r['variant'] == 'parallel']
    assert len(rows) == len(small['summary']) == 25
    for timing in [True, False]:
        draw(rows, False, timing, a.out)
        draw(small['summary'], True, timing, a.out)
    for name, data in [('fullgraph_snapshot', full), ('subgraphs_snapshot', small)]:
        (a.out / f'{name}.json').write_text(json.dumps(data, indent=2))
    notes = dict(reference='/mnt/workspace/ling/HNSN_latex/graphs/runtime_real.pdf',
                 fullgraph_source=str(a.fullgraph.resolve()),
                 subgraphs_source=str(a.subgraphs.resolve()), data_changed=False,
                 time='Solve time excludes input construction and validation; subgraphs use arithmetic means.',
                 solution='Raw objective values, not normalized solution quality. Log axis retained for CFD visibility.',
                 subgraphs='500 outcome-conditioned selected subgraphs per dataset, not an unbiased random benchmark. Patents/Wikipedia MILP and heuristics ran on separate nodes.',
                 timeout='Crosses mark the 12h limit, not completed runtimes. Wikipedia MILP was cancelled and retains the previously requested Time out display label; this is not an observed timeout.',
                 style='Black outlines, muted colors/hatching, no grid, 2-row 3-column legend. Hatching denotes methods, not missing results.')
    (a.out / 'figure_notes.json').write_text(json.dumps(notes, indent=2))
    print(a.out)


if __name__ == '__main__':
    main()
