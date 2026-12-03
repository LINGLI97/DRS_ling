"""Audit the selected Wikipedia cohort and refresh the paper's small-graph plots.

Does not run experiments. Old BSP results remain a separate ablation cohort.
"""
import csv
import hashlib
import json
import statistics
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

PAPER = Path('/mnt/workspace/ling/DRS_latex')
OUT = PAPER / 'figures/results'
BASE = Path('/mnt/spark/ling/DRS_ling/ndrs-bench')
SELECT = BASE / 'wiki-conditioned-quality-time-20261108/selected/Wikipedia_Clickstream'
EXACT = BASE / 'wiki-conditioned-quality-time-milp-20261108'
METHODS = ['SNP', 'WRP', 'RRP', 'MILP', 'DPA', 'SLP', 'CGP']
DATASETS = ['CFD', 'AML', 'Patents', 'Wikipedia_Clickstream', 'XBlock-ETH']
STYLES = [('white', '/'), ('#b59bc2', '\\'), ('#82b8bd', '+'),
          ('black', ''), ('#798dc2', '-'), ('#808080', ''), ('#b5c9bb', 'xx')]


def read(path):
    return json.loads(path.read_text())


def save(path, data):
    path.write_text(json.dumps(data, indent=2) + '\n')


def main():
    selected = read(SELECT / 'manifest.json')
    manifest = read(EXACT / 'manifest.json')
    measurements = list(csv.DictReader((SELECT / 'results.csv').open()))
    assert len(measurements) == 3000
    indexed = {(int(r['selected_id']), r['method']): r for r in measurements}
    assert len(indexed) == 3000
    assert selected['all_selected_solutions_revalidated']

    def verify(row):
        i = row['selected_id']
        key = f'Wikipedia_Clickstream_{i:03d}'
        graph = SELECT / f'sample_{i:03d}.txt'
        digest = hashlib.sha256(graph.read_bytes()).hexdigest()
        assert digest == row['sha256'] == manifest['datasets'][key]['sha256']
        result = read(EXACT / 'results' / (key + '_MILP_parallel') / 'result.json')
        assert result['sample_id'] == i and result['candidate_id'] == row['candidate_id']
        assert Path(result['input']) == graph
        assert result['status'] == 'finished' and result['validation_passed']
        assert result['optimality_proved'] and result['solver_status'] == 2
        for method in METHODS:
            if method == 'MILP':
                continue
            r = indexed[i, method]
            assert int(r['candidate_id']) == row['candidate_id']
            assert abs(float(r['objective']) - row['objectives'][method]) < 1e-9
            assert float(r['objective']) <= result['recomputed_objective'] + 1e-6
        return i, result

    with ThreadPoolExecutor(max_workers=16) as pool:
        exact = dict(pool.map(verify, selected['rows']))
    assert set(exact) == set(range(500))
    new = []
    for method in METHODS:
        objectives = [exact[i]['recomputed_objective'] if method == 'MILP'
                      else float(indexed[i, method]['objective']) for i in range(500)]
        times = [exact[i]['query_seconds'] if method == 'MILP'
                 else float(indexed[i, method]['query_seconds']) for i in range(500)]
        new.append(dict(dataset='Wikipedia_Clickstream', method=method,
                        cohort='Quality-and-runtime-conditioned Wikipedia 20261108',
                        expected=500, ended=500, valid=500, failed=0, milp_ended=500,
                        mean_query_seconds=statistics.mean(times),
                        mean_objective=statistics.mean(objectives), quality_n=500,
                        mean_quality=statistics.mean(objectives[i] / exact[i]['recomputed_objective'] for i in range(500)),
                        reference_complete=True, time_display='Finished', quality_display='Finished'))
    snapshot_path = OUT / 'fullgraph_subgraphs/subgraphs_snapshot.json'
    snapshot = read(snapshot_path)
    old_wiki = [r for r in snapshot['summary'] if r['dataset'] == 'Wikipedia_Clickstream']
    snapshot.setdefault('archived_wikipedia_ablation_cohort', old_wiki)
    snapshot['summary'] = [r for r in snapshot['summary'] if r['dataset'] != 'Wikipedia_Clickstream'] + new
    snapshot['progress']['Wikipedia_Clickstream'] = dict(milp=dict(state='finished', samples=500, configurations=500),
                                                        screening=dict(state='finished', candidates=3077, selected=500))
    audit = dict(selected_manifest=str(SELECT / 'manifest.json'), milp_manifest=str(EXACT / 'manifest.json'),
                 graph_hashes_verified=500, candidate_ids_matched=500, heuristic_measurements=3000,
                 milp_validated_and_proven=500, summary=new,
                 selection=selected['selection_rule'],
                 ablation='Wikipedia BSP/DPA ablation retains the prior paired 500-input cohort; no new BSP measurement exists.')
    save(OUT / 'wikipedia_update_audit.json', audit)
    snapshot['wikipedia_update'] = audit
    save(snapshot_path, snapshot)
    csvpath = OUT / 'subgraphs_merged.csv'
    with csvpath.open() as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames
        rows = [r for r in reader if r['dataset'] != 'Wikipedia_Clickstream']
    with csvpath.open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore', lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows + new)
    for path in [OUT / 'baseline_merge_provenance.json', OUT / 'fullgraph_subgraphs/figure_notes.json']:
        data = read(path)
        data['wikipedia_update'] = audit
        if 'data_changed' in data:
            data['data_changed'] = True
        save(path, data)
    draw(snapshot['summary'])
    print(json.dumps(new, indent=2))


def draw(rows):
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'pdf.fonttype': 42, 'savefig.dpi': 220})
    lookup = {(r['dataset'], r['method']): r for r in rows}
    for timing in [False, True]:
        field = 'mean_query_seconds' if timing else 'mean_objective'
        values = [lookup[d, m][field] for d in DATASETS for m in METHODS]
        bottom, top = min(values) / 2, max(values) * (35 if timing else 8)
        fig, ax = plt.subplots(figsize=(8.5, 5.7))
        ax.set_yscale('log')
        ax.set_ylim(bottom, top)
        for i, dataset in enumerate(DATASETS):
            for j, (method, (color, hatch)) in enumerate(zip(METHODS, STYLES)):
                value = lookup[dataset, method][field]
                ax.bar(i + (j - 3) * .12, value - bottom, bottom=bottom, width=.12,
                       color=color, hatch=hatch, edgecolor='black', linewidth=1.1)
        ax.set_xlim(-.5, 4.5)
        ax.set_xticks(range(5), ['CFD', 'AML', 'Patents', 'Wikipedia', 'XBlock'])
        ax.set_ylabel(('Mean solve time (s)' if timing else 'Mean objective') + ' (logscale)', fontsize=22)
        ax.tick_params(axis='x', labelsize=17)
        ax.tick_params(axis='y', labelsize=21)
        for spine in ax.spines.values():
            spine.set_linewidth(1)
        handles = [Patch(facecolor=c, hatch=h, edgecolor='black', label='CGP$^{-}$' if m == 'SNP' else m)
                   for m, (c, h) in zip(METHODS, STYLES)]
        ax.legend(handles=[handles[i] for i in [0, 4, 1, 5, 2, 6, 3]], ncol=4,
                  loc='upper left', fontsize=15, frameon=True, fancybox=True,
                  framealpha=1, edgecolor='#d0d0d0', columnspacing=1.1, handlelength=2)
        fig.tight_layout(pad=.6)
        name = 'subgraphs_time' if timing else 'subgraphs_solution'
        fig.savefig(OUT / 'fullgraph_subgraphs' / (name + '.png'), bbox_inches='tight', pad_inches=.06)
        plt.close(fig)


if __name__ == '__main__':
    main()
