"""Produce an honest result matrix from retained per-case validation records."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
from check_new_dataset_algorithms import sanitize
from preprocess_aml_usd import digest


def main():
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);a=p.parse_args()
    rows=[json.loads(path.read_text()) for path in sorted(a.root.glob('*/validation.json'))]
    for log in a.root.rglob('*.log'):
        raw=log.read_text(errors='replace');redacted=sanitize(raw)
        if raw!=redacted:log.write_text(redacted)
    input_hashes={path:digest(Path(path)) for path in {r['input'] for r in rows}}
    for row in rows:
        row['input_sha256']=input_hashes[row['input']]
        log=(a.root/row['case']/'run.log').read_text()
        if 'No solution found' in log and not row['validation_passed']:
            row['failure_category']='heuristic_no_solution'
    with (a.root/'validation_runs.csv').open('w',newline='') as f:
        fields=sorted(set().union(*(r.keys() for r in rows)));w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    datasets=['CFD','AML','Patents','Wikipedia_Clickstream','XBlock-ETH','DBLP'];methods=['MILP','DPA','SNP','SLP','CGP']
    text=['# 五种方法的新图校验结果','',
          '本报告由逐次运行记录生成；失败、超时不排除出分母。不是性能基准，不代表 3,000×5 次实验已经完成。',
          '',f'已记录 {len(rows)} 次运行；可行性与目标值同时通过 {sum(r["validation_passed"] for r in rows)} 次。',
          '', '## 全图（4 线程）','', '| 数据集 | MILP | DPA | SNP | SLP | CGP |','| --- | --- | --- | --- | --- | --- |']
    def label(r):
        if r['validation_passed']:return '通过/最优' if r['optimality_proved'] else '通过'
        if r.get('failure_category')=='license_or_license_service':return '许可证连接错误'
        if r.get('failure_category')=='heuristic_no_solution':return '返回 No solution found'
        if r['status']=='wall_timeout':return '90s 超时' if r['scope']=='full' else '墙钟超时'
        if r.get('selected_nodes') is not None and not r.get('feasible'):return '解不可行'
        if r.get('feasible') and not r.get('reported_matches'):return '目标值不一致'
        if r.get('solver_status')==9:return '求解超时/无有效非空解'
        return r['status']
    for name in datasets:
        cells=[]
        for method in methods:
            found=[r for r in rows if r['dataset']==name and r['scope']=='full' and r['method']==method]
            cells.append(label(found[-1]) if found else '未执行')
        text.append('| '+' | '.join([name,*cells])+' |')
    text += ['','## 每数据集首个代表子图','',
             '四种启发式分别跑串行 1 线程和并行 4 线程，MILP 跑 4 线程；重试另行保留。',
             '', '| 数据集 | 通过/运行 | MILP 已证明最优 |','| --- | ---: | --- |']
    for name in datasets:
        rs=[r for r in rows if r['dataset']==name and r['scope']!='full']
        text.append(f'| {name} | {sum(r["validation_passed"] for r in rs)}/{len(rs)} | {any(r["optimality_proved"] for r in rs)} |')
    for name in datasets:
        rs=[r for r in rows if r['dataset']==name and r['scope']!='full' and r['validation_passed']]
        optima=[r['recomputed'] for r in rs if r['optimality_proved']]
        if optima:
            best=max(optima)
            assert all(r['recomputed'] <= best+max(1e-7,abs(best)*1e-4) for r in rs), 'Heuristic exceeds certified optimum'
    text += ['','## 判断口径','',
             '- 非空、无重复且编号合法的选点，必须在解内部满足首层到末层的可达性；独立以完整前驱/后继邻域并集重算目标值。',
             '- 原算法使用浮点和默认文本精度；目标值比较预设相对容差 1e-4、绝对容差 1e-7，并逐次记录误差。',
             '- 只有 GRB_OPTIMAL 且独立验证通过才记为已证明最优。时间限制内的有效 incumbent 与最优性证明不同。',
             '- 全图墙钟 90 秒（含输入解析/建模），子图 45 秒，MILP 优化阶段 20 秒；地址空间上限 64 GiB，SoftMemLimit 32 GB。',
             '- 同时最多两个启发式进程；MILP 在主检查器中串行执行。日志隐藏许可证参数。',
             '- 全图超时不等于图不合法；许可证连接失败不等于许可证已过期；没有可核验输出不算通过。',
             '- 原模型允许零节点的零目标候选；在预算不足时它可能是唯一 incumbent，本验证器按非空 NDRS 要求拒绝它。',
             '', '详细原始数据见 `validation_runs.csv`、各案例 `validation.json` / `solution.txt` / `run.log`。']
    (a.root/'REPORT.md').write_text('\n'.join(text)+'\n')
    print(json.dumps(dict(runs=len(rows),passed=sum(r['validation_passed'] for r in rows),statuses=Counter(r['status'] for r in rows)),indent=2))


if __name__=='__main__':main()
