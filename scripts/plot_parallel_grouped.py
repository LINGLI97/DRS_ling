"""Five parallel methods grouped by dataset, using a validated result snapshot."""
import argparse
import csv
from datetime import datetime, timedelta
import json

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from matplotlib.ticker import FuncFormatter
from pathlib import Path

from plot_fullgraph_bars import DATASETS, METHODS, status


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('snapshot', type=Path)
    args = parser.parse_args()
    snapshot = json.loads(args.snapshot.read_text())
    rows = {r['key']: r for r in snapshot['latest']}
    out = args.snapshot.parent
    parallel_rows = [rows[f'{d}_{m}_parallel'] for d in DATASETS for m in METHODS]
    fields = ['dataset','method','batch','status','reason','query_seconds','build_seconds',
              'wall_seconds','recomputed_objective','validation_passed','job_id']
    with (out/'parallel_results.csv').open('w') as stream:
        writer=csv.DictWriter(stream,fields,extrasaction='ignore')
        writer.writeheader();writer.writerows(parallel_rows)
    stamp = (datetime.fromisoformat(snapshot['at_utc'])+timedelta(hours=8)).strftime('%m月%d日 %H:%M')
    colors = ['#7A5195', '#2B83BA', '#E69F00', '#57A773', '#D65F5F']
    plt.rcParams.update({'font.family': 'WenQuanYi Zen Hei', 'axes.unicode_minus': False,
                         'font.size': 12, 'savefig.dpi': 190,
                         'axes.spines.top': False, 'axes.spines.right': False})
    for field, filename, title in [
        ('query_seconds', 'parallel_query_grouped', '求解时间（越低越好）'),
        ('recomputed_objective', 'parallel_solution_grouped', 'Solution 目标值（同一数据集内越高越好）'),
        ('build_seconds', 'parallel_build_grouped', '输入读取与初始图构建时间（越低越好）')]:
        timing = field != 'recomputed_objective'
        values = [rows[f'{d}_{m}_parallel'].get(field) for d in DATASETS for m in METHODS
                  if rows[f'{d}_{m}_parallel'].get('validation_passed')]
        values = [v for v in values if v is not None and v > 0]
        fig, ax = plt.subplots(figsize=(16, 7))
        fig.subplots_adjust(left=.075, right=.985, top=.78, bottom=.2)
        if timing:
            ax.set_yscale('log')
            ax.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f'{value:g}'))
            ax.set_ylim(min(values)/4, max(values)*5)
        else:
            ax.set_ylim(0, max(values)*1.3)
        ax.set_axisbelow(True)
        ax.grid(axis='y', alpha=.18)
        for i, dataset in enumerate(DATASETS):
            if i % 2 == 0: ax.axvspan(i-.47, i+.47, color='#f3f5f7', zorder=0)
            for j, method in enumerate(METHODS):
                row = rows[f'{dataset}_{method}_parallel']
                x = i+(j-2)*.165
                value = row.get(field)
                if row.get('validation_passed') and value is not None:
                    ax.bar(x, value, width=.145, color=colors[j], zorder=3)
                    label = f'{value:.2f}' if timing else f'{value:.5g}'
                    ax.annotate(label, (x, value), xytext=(0, 5), textcoords='offset points',
                                ha='center', va='bottom', rotation=90, fontsize=9)
                else:
                    ax.text(x, .025, status(row), transform=ax.get_xaxis_transform(),
                            rotation=90, ha='center', va='bottom', color=colors[j], fontsize=11)
            if i < len(DATASETS)-1: ax.axvline(i+.5, color='#d5d9dd', lw=.7)
        ax.set_xlim(-.52, 4.52)
        ax.set_xticks(range(5), ['CFD', 'AML', 'Patents', 'Wikipedia', 'XBlock-ETH'])
        ax.set_ylabel('秒（对数刻度）' if timing else '目标值（线性刻度）')
        fig.suptitle('完整图 · 仅并行（16 线程）— '+title, fontsize=20, y=.97)
        fig.text(.5, .905, stamp+'（北京时间） | 每组依次为 MILP、DPA、SNP、SLP、CGP',
                 ha='center', fontsize=12)
        fig.legend(handles=[Patch(color=c, label=m) for m,c in zip(METHODS,colors)],
                   loc='upper center', bbox_to_anchor=(.5,.88), ncol=5, frameon=False)
        note = '仅展示通过独立验证的最新结果；空位标注未完成原因，不代表 0。DBLP 已排除。'
        note += '\n时间为单次测量，柱顶单位为秒；纵轴采用对数刻度。' if timing else '\n目标值在同一数据集内比较；可行解不等于已证明最优解。'
        optimized = [r['dataset'].replace('Wikipedia_Clickstream','Wikipedia') for r in parallel_rows
                     if r['method']=='SLP' and r['batch'].startswith('slpcheckpoints-')]
        if len(optimized)==len(DATASETS):
            note += '\n五个数据集的 SLP 均已统一为避免逐轮集合复制的优化版。'
        elif optimized:
            note += '\n'+ '、'.join(optimized)+' 的 SLP 使用避免逐轮集合复制的优化版；其余 SLP 保留原版结果。'
        fig.text(.075, .06, note, fontsize=11, linespacing=1.6, color='#555555')
        fig.savefig(out/(filename+'.png'))
        fig.savefig(out/(filename+'.pdf'))
        plt.close(fig)
    print(out)


if __name__ == '__main__':
    main()
