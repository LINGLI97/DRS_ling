# Case Study: CFD 多节点资金流子图

## 目标

之前的结果多是单条路径，不适合作为“子图”展示。这里采用迭代 packing：

1. 在 local 输入图上运行 `dynSinglePathPDRSParallel`；
2. 得到当前最优 solution；
3. 将该 solution 的节点从下一轮图中屏蔽；
4. 重新运行算法；
5. 合并多轮 solution，直到每层至少 3 个节点。

这样得到的是一个由多个高分、互不重叠路径组成的多节点子图，而不是单一路径。

## 输入图

Dataset: CFD Czech financial dataset

Local graph:

`datasets/CFD/cfd_tripartite_pertx_ndrs_local.txt`

图结构：

- Layer 0: 外部入账源节点 `U`
- Layer 1: 本行中间账户 `V`
- Layer 2: 外部出账目标节点 `W`
- 边含义：`U -> V -> W`，即跨行入账后再跨行出账
- 中间层 `V` 有真实金融语义字段：`in_flow`, `out_flow`, `weight`, `loan_status`

图规模：

- Nodes: 139,752
- Edges: 138,256
- Layer sizes: `[60605, 1496, 77651]`

## 迭代结果

输出目录：

`results/iterative_packing/CFD_dynSinglePathPDRSParallel_m3/`

参数：

- Executable: `dynSinglePathPDRSParallel`
- Min nodes per layer: `3`
- Accepted iterations: `[1, 2, 3]`

每轮结果：

| Iteration | Objective | Selected nodes | Layer counts |
|---:|---:|---:|---|
| 1 | 0.0388646 | 3 | `{0: 1, 1: 1, 2: 1}` |
| 2 | 0.0317366 | 3 | `{0: 1, 1: 1, 2: 1}` |
| 3 | 0.0317352 | 3 | `{0: 1, 1: 1, 2: 1}` |

合并后子图：

- Nodes: 9
- Edges: 6
- Layer counts: `{0: 3, 1: 3, 2: 3}`
- Positive `loan_status` labels: 1

## 子图结构

边列表：

```text
U:1143481 -> account 3911 -> W:1143509
U:1144882 -> account 3916 -> W:1144915
U:265279  -> account 906  -> W:265307
```

Local edge ids:

```text
(0, 7349)  -> (1, 1315)
(1, 1315)  -> (2, 9670)

(0, 7417)  -> (1, 1317)
(1, 1317)  -> (2, 9780)

(0, 19888) -> (1, 315)
(1, 315)   -> (2, 25181)
```

## 节点映射

| Layer | Local ID | Real entity | Role | in_flow | out_flow | weight | loan_status |
|---:|---:|---|---|---:|---:|---:|---|
| 0 | 7349 | `U:1143481` | external source | | | | |
| 0 | 7417 | `U:1144882` | external source | | | | |
| 0 | 19888 | `U:265279` | external source | | | | |
| 1 | 315 | account `906` | bank account | 40,332.0 | 17,920.0 | 0.444312 | |
| 1 | 1315 | account `3911` | bank account | 35,040.0 | 15,568.0 | 0.444292 | |
| 1 | 1317 | account `3916` | bank account | 266,673.0 | 176,190.2 | 0.660698 | C |
| 2 | 9670 | `W:1143509` | external target | | | | |
| 2 | 9780 | `W:1144915` | external target | | | | |
| 2 | 25181 | `W:265307` | external target | | | | |

## 为什么这个子图有意义

这个子图不是一条单路径，而是三个结构相同的跨行资金流模式：

```text
external source -> bank account -> external target
```

中间层的 3 个本行账户都表现出明显的过手行为：

- account `906`: 转出/入账比例约 `0.444`
- account `3911`: 转出/入账比例约 `0.444`
- account `3916`: 转出/入账比例约 `0.661`

其中 account `3916` 有真实 `loan_status=C`。这说明该子图不仅结构上有意义，而且包含一个真实风险标签账户。

## 原图语义检查

CFD 原始图的语义是 Czech financial dataset 中跨行转账关系：

- `U` 节点表示外部入账来源；
- `V` 节点表示本行账户；
- `W` 节点表示外部出账目标；
- `loan_status` 来自原始 `loan.csv`；
- `C` 是真实账户状态标签，不是算法生成的标签。

因此该子图可以解释为：

> 三个本行账户处在跨行资金入口和跨行资金出口之间，其中一个账户带有真实贷款风险状态 `C`。算法通过迭代移除最优解，挖出了多个相似的资金过手结构，形成一个每层至少 3 个节点的可展示子图。

## 结论边界

这个 case 可以说明：

- 算法能在真实金融图中发现紧凑、可解释的资金流子图；
- 迭代移除最优解后，可以从路径扩展到多节点子图；
- 该子图中包含真实风险标签 `loan_status=C`。

不能过度解释为：

- 不能说所有 3 个中间账户都有风险；
- 不能把 `loan_status=C` 直接等价为欺诈；
- 不能说该子图本身证明异常，只能说它是一个有真实语义、且包含风险标签的优先分析对象。

## 复现命令

```bash
module load gurobi/9.5.2-gcc-13.2.0
python3 scripts/iterative_solution_packing.py \
  --dataset CFD \
  --executable dynSinglePathPDRSParallel \
  --min-per-layer 3 \
  --max-iters 12 \
  --timeout 120
```
