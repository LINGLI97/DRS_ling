"""Grouped bars from a recorded full-graph snapshot (no fabricated zero results)."""
import argparse
from datetime import datetime, timedelta
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from matplotlib.ticker import FuncFormatter
import numpy as np

DATASETS = ['CFD', 'AML', 'Patents', 'Wikipedia_Clickstream', 'XBlock-ETH']
METHODS = ['MILP', 'DPA', 'SNP', 'SLP', 'CGP']
COLORS = {'serial':'#3274A1', 'parallel':'#E68A35'}


def status(row):
    if row['status'] == 'wall_timeout': return '超时 ≥12h'
    if row.get('dependency_pending'): return '等待 XBlock'
    if row['status'] == 'pending':
        return '运行中' if row.get('started') else '排队中'
    return '失败 / 无有效解'


def main():
    parser=argparse.ArgumentParser();parser.add_argument('snapshot',type=Path)
    args=parser.parse_args(); data=json.loads(args.snapshot.read_text())
    rows={r['key']:r for r in data['latest']};out=args.snapshot.parent
    plt.rcParams.update({'font.family':'WenQuanYi Zen Hei','axes.unicode_minus':False,
                         'font.size':11,'savefig.dpi':180,'axes.spines.top':False,
                         'axes.spines.right':False})
    stamp=(datetime.fromisoformat(data['at_utc'])+timedelta(hours=8)).strftime('%m月%d日 %H:%M')
    for field,filename,title in [
        ('query_seconds','query_time_bars','求解时间：越低越好'),
        ('recomputed_objective','solution_bars','Solution 目标值：同一数据集内越高越好'),
        ('build_seconds','build_time_bars','输入读取与初始图构建时间：越低越好')]:
        timing=field!='recomputed_objective'
        fig,axes=plt.subplots(3,2,figsize=(15,12),layout='constrained')
        for ax,dataset in zip(axes.flat,DATASETS):
            relevant=[r for r in rows.values() if r['dataset']==dataset and r.get('validation_passed')]
            values=[r[field] for r in relevant if r.get(field) is not None and r[field]>0]
            lo=min(values)/3 if timing else 0
            hi=max(values)*8 if timing else max(values)*1.27
            if timing:
                ax.set_yscale('log')
                ax.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f'{value:g}'))
            ax.set_ylim(lo,hi); ax.set_axisbelow(True)
            ax.grid(axis='y',alpha=.18)
            ax.set_title(dataset.replace('Wikipedia_Clickstream','Wikipedia'),loc='left',fontweight='bold')
            ax.set_ylabel('秒（对数刻度）' if timing else '目标值（线性刻度）')
            for i,method in enumerate(METHODS):
                for variant,offset in [('serial',-.2),('parallel',.2)]:
                    x=i+offset; row=rows.get(f'{dataset}_{method}_{variant}')
                    if row is None:
                        ax.text(x,.025,'未设置',transform=ax.get_xaxis_transform(),rotation=90,
                                va='bottom',ha='center',fontsize=9,color='#777777')
                        continue
                    value=row.get(field)
                    if row.get('validation_passed') and value is not None:
                        ax.bar(x,value,width=.36,color=COLORS[variant],zorder=3)
                        label=f'{value:.2f}' if timing else f'{value:.5g}'
                        offset_y=18 if not timing and variant=='parallel' else 5
                        ax.annotate(label,(x,value),xytext=(0,offset_y),textcoords='offset points',
                                    ha='center',va='bottom',fontsize=9,rotation=0)
                    else:
                        ax.text(x,.025,status(row),transform=ax.get_xaxis_transform(),rotation=90,
                                va='bottom',ha='center',fontsize=10,
                                color='#b65717' if row['status']=='wall_timeout' else '#6b6575')
            ax.set_xticks(range(5),METHODS);ax.set_xlim(-.6,4.6)
        axes.flat[-1].axis('off')
        axes.flat[-1].legend(handles=[Patch(color=COLORS['serial'],label='串行（1 线程）'),
                                     Patch(color=COLORS['parallel'],label='并行（16 线程）')],
                             loc='upper left',frameon=False,fontsize=14)
        note=('仅绘制最新尝试中通过独立验证的结果。\n\n'
              '空位直接标明运行中、等待或超时，\n不将未完成结果画成 0。\n\n'
              'MILP 本轮仅测试 16 线程，无串行柱。\n'
              '各面板独立纵轴，仅在同一数据集内比较。\n\n'
              '单次测量，无误差线；DBLP 已排除。')
        if timing: note+='\n时间跨度大，纵轴使用对数刻度；柱顶为秒数。'
        else: note+='\n目标值采用独立重算值，不代表均已证明最优。'
        axes.flat[-1].text(.02,.73,note,transform=axes.flat[-1].transAxes,va='top',fontsize=12,linespacing=1.5)
        fig.suptitle('完整图实验 — '+title+'\n'+stamp+'（北京时间）',fontsize=19)
        fig.savefig(out/(filename+'.png'));fig.savefig(out/(filename+'.pdf'));plt.close(fig)
    print(out)


if __name__=='__main__':main()
