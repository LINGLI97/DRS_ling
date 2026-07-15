# 真实数据集 Case Study

本文只使用已经验证为 **layer-local id** 的真实输入图。所有小图都满足：

- 节点可以映射回真实实体；
- 边在 local 输入图中真实存在；
- 子图规模足够小，可以直接展示；
- 有 label 的数据集会标注 label 命中情况；没有 label 的数据集只做语义解释，不做异常/欺诈断言。

Local 输入图已由 `scripts/validate_local_graphs.py` 验证：

| Dataset | Local graph | Nodes | Edges |
|---|---|---:|---:|
| AML | `datasets/AML/processed/aml_HI-Small_bfs_k4_knb_ndrs_local.txt` | 201,389 | 228,295 |
| CFD | `datasets/CFD/cfd_tripartite_pertx_ndrs_local.txt` | 139,752 | 138,256 |
| Patents | `datasets/Patents/processed/patents_k4_knb_log-citations_ndrs_local.txt` | 1,395,705 | 3,088,294 |
| Wikipedia_Clickstream | `datasets/Wikipedia_Clickstream/processed/clickstream_k5_knb_clicks_ndrs_local.txt` | 2,752,260 | 5,919,362 |
| XBlock-ETH | `datasets/XBlock-ETH/processed/xblock_eth_k4_knb_amount_ndrs_local.txt` | 1,375,462 | 1,751,130 |
| DBLP | `datasets/dblp/processed/dblp_4layer_topic_knb_drs_local.txt` | 8,519,721 | 77,071,858 |

## 总览

| Dataset | 子图来源 | 小图 | 证据类型 | 是否保留为 solution |
|---|---|---:|---|---|
| AML | C++ `dynSinglePathPDRSParallel` | 4 nodes / 3 edges | semantic | 保留，但不声称 laundering |
| AML | fallback path extraction | 4 nodes / 3 edges | label-supported | 作为 label sanity check |
| CFD | C++ `dynSinglePathPDRSParallel` | 3 nodes / 2 edges | label-supported | 保留 |
| Patents | C++ `dynSinglePathPDRSParallel` | 4 nodes / 3 edges | semantic | 保留 |
| Wikipedia_Clickstream | C++ `dynSinglePathPDRSParallel` | 5 nodes / 4 edges | semantic | 保留 |
| XBlock-ETH | C++ `dynSinglePathPDRSParallel` | 4 nodes / 3 edges | semantic | 保留，但不声称 phishing |
| DBLP | fallback path extraction | 4 nodes / 3 edges | semantic | 保留 |

## Case 1: AML 资金流小图

### 算法发现的小图

来源：

`results/real_parallel/AML_local_20260714_0805/dynSinglePathPDRSParallel/dynSinglePathPDRSParallel.out`

算法输出：

- Objective: `0.474319`
- TimeElapsed: `0.0887627`
- Nodes: 4

路径：

`80099F520 -> 8027E31E0 -> 807A787F0 -> 80B7D58B0`

边：

- `(0, 2510) -> (1, 6751)`
- `(1, 6751) -> (2, 33753)`
- `(2, 33753) -> (3, 32744)`

| Layer | Account | Role | in_flow | out_flow | weight | is_laundering |
|---:|---|---|---:|---:|---:|---:|
| 0 | `80099F520` | source | 0.0 | 1,732,621.7 | 0.0 | 0 |
| 1 | `8027E31E0` | relay | 31,575.04 | 34,720.72 | 0.9094 | 0 |
| 2 | `807A787F0` | relay | 26,637.58 | 26,964.49 | 0.9879 | 0 |
| 3 | `80B7D58B0` | sink | 26,964.49 | 0.0 | 0.0 | 0 |

分析：

这个小图是一个非常清晰的资金传递链。Layer 1 和 Layer 2 的出入金额高度平衡，尤其 Layer 2 的 `weight=0.9879`，很接近“收到后几乎等额转出”的 pass-through 行为。

但它没有命中 `is_laundering=1`，所以不能把它解释成 confirmed laundering solution。合理解释是：算法确实挖到了一个结构上有意义的高平衡资金流小图，但不是 label-supported laundering case。

### Label-supported sanity check

为了确认数据和 mapping 能支持真实 label 案例，另外从同一个 local graph 中提取了一个包含 laundering label 的展示路径：

`80193AA40 -> 801938870 -> 80681D590 -> 8110EA3F0`

| Layer | Account | in_flow | out_flow | weight | is_laundering |
|---:|---|---:|---:|---:|---:|
| 0 | `80193AA40` | 0.0 | 317.46 | 0.0 | 0 |
| 1 | `801938870` | 317.46 | 317.1 | 0.9989 | 0 |
| 2 | `80681D590` | 1,820.67 | 2,251.27 | 0.8087 | 1 |
| 3 | `8110EA3F0` | 2,251.27 | 0.0 | 0.0 | 0 |

这个路径不是 C++ optimizer 的输出，因此不能混进算法结果表。但它说明 local graph 和 mapping 可以生成一个小而可展示的 label-supported laundering path。

## Case 2: CFD 贷款风险资金转移

来源：

`results/real_parallel/CFD_job_35673788/dynSinglePathPDRSParallel/dynSinglePathPDRSParallel.out`

算法输出：

- Objective: `0.0388646`
- TimeElapsed: `0.012382`
- Nodes: 3
- Label hit: `loan_status=C`

路径：

`U:1144882 -> account 3916 -> W:1144915`

边：

- `(0, 7417) -> (1, 1317)`
- `(1, 1317) -> (2, 9780)`

| Layer | Entity | Meaning | Key fields |
|---:|---|---|---|
| 0 | `U:1144882` | external source | source transfer node |
| 1 | account `3916` | Czech bank account | in_flow `266673.0`, out_flow `176190.2`, weight `0.660698`, loan_status `C` |
| 2 | `W:1144915` | external target | target transfer node |

分析：

这是目前最强的 label-supported case。算法找到的中间账户 `3916` 有真实 loan risk label `C`，同时它处在跨行入账到跨行出账的中间位置。这个小图可以直接作为“风险账户周围的资金转移结构”展示。

结论边界：

`loan_status=C` 表示贷款风险/违约状态，不等价于欺诈。这里的意义是：算法能在真实金融图中找到与风险标签对齐的紧凑资金流结构。

## Case 3: Patents 高引用技术链

来源：

`results/real_parallel/Patents_job_35673790/dynSinglePathPDRSParallel/dynSinglePathPDRSParallel.out`

路径：

`4309756 -> 4558413 -> 4887204 -> 5218697`

边：

- `(0, 203884) -> (1, 342397)`
- `(1, 342397) -> (2, 88293)`
- `(2, 88293) -> (3, 19395)`

| Layer | Patent | Year | Category | Citations received | Weight |
|---:|---|---:|---:|---:|---:|
| 0 | `4309756` | 1982 | 2 | 19 | 2.995732 |
| 1 | `4558413` | 1985 | 2 | 267 | 5.590987 |
| 2 | `4887204` | 1989 | 2 | 87 | 4.477337 |
| 3 | `5218697` | 1993 | 2 | 30 | 3.433987 |

分析：

这个小图是一个时间上连续的专利引用链，而且四个专利都属于 category 2。Layer 1 的 patent `4558413` received citations 高达 `267`，是链中的核心高影响节点。

这里没有异常 label，所以不能说“挖到 fraud/anomaly”。它的意义是发现了一个小而清楚的技术影响路径，适合做“高引用技术 lineage”的 case study。

## Case 4: Wikipedia Clickstream 用户导航路径

来源：

`results/real_parallel/Wikipedia_Clickstream_job_35673791/dynSinglePathPDRSParallel/dynSinglePathPDRSParallel.out`

路径：

`Main_page_(disambiguation) -> Main_Page -> Deaths_in_2026 -> Michael_Sollis -> Larry_Sitsky`

边：

- `(0, 54068) -> (1, 94777)`
- `(1, 94777) -> (2, 326795)`
- `(2, 326795) -> (3, 580505)`
- `(3, 580505) -> (4, 133178)`

| Layer | Page | Strength |
|---:|---|---:|
| 0 | `Main_page_(disambiguation)` | 2,836 |
| 1 | `Main_Page` | 2,509,949 |
| 2 | `Deaths_in_2026` | 3,904,423 |
| 3 | `Michael_Sollis` | 14,456 |
| 4 | `Larry_Sitsky` | 116 |

分析：

这个小图表达的是真实用户点击路径：从 Main Page 进入高关注的 current-event 页面，再进入人物页面。它不是异常检测 case，而是“高流量语义导航路径”的 case。

意义：

NDRS 在 clickstream 中可以提取短而高强度的 navigation chain，用于解释用户注意力如何从入口页流向具体实体页。

## Case 5: XBlock-ETH 高金额交易 funnel

来源：

`results/real_parallel/XBlock-ETH_job_35673789/dynSinglePathPDRSParallel/dynSinglePathPDRSParallel.out`

路径：

`0xc912...cd36 -> 0x1cce...acb7 -> 0x7727...a9e -> 0x1151...30f`

边：

- `(0, 325999) -> (1, 2198)`
- `(1, 2198) -> (2, 396066)`
- `(2, 396066) -> (3, 6787)`

| Layer | Address | isp | Strength |
|---:|---|---:|---:|
| 0 | `0xc912507940c2fa345557dae96a9fff1c4575cd36` | 0 | 5.0 |
| 1 | `0x1cce2a89b31a9539333af0e61ee92de869c1acb7` | 0 | 791.747506 |
| 2 | `0x7727e5113d1d161373623e5f49fd568b4f543a9e` | 0 | 8,001,262.907795 |
| 3 | `0x1151314c646ce4e0efd76d1af4760ae66a9fe30f` | 0 | 23,563,131.738978 |

分析：

这个子图的金额强度从上游到下游急剧增加，是一个 compact high-value funnel。它确实有交易结构意义。

但所有 `isp=0`，所以不能解释为 phishing solution。正确表达是：这是一个值得调查的高金额交易 funnel，不是 label-supported phishing case。

## Case 6: DBLP 主题-作者-论文-会场路径

来源：

由于历史 DBLP C++ 输出和当前 topic mapping 的 layer0 范围不一致，无法完整映射历史输出。这里使用 local graph 和当前 mapping 提取一个完全可解释的小路径。

路径：

`optimization problem -> Dennis Ommen -> paper 53e9a6bbb7602d9702fed15f -> CogRobKR`

边：

- `(0, 7034) -> (1, 588382)`
- `(1, 588382) -> (2, 1478699)`
- `(2, 1478699) -> (3, 46579)`

| Layer | Entity | Meaning | Weight |
|---:|---|---|---:|
| 0 | `optimization problem` | topic | 10,795 |
| 1 | `Dennis Ommen` | author | 48 |
| 2 | `53e9a6bbb7602d9702fed15f` | paper | 4.0 |
| 3 | `CogRobKR` | venue | 4.0 |

分析：

这是一个语义完整的 academic path：topic 连接到 author，再到 paper，再到 venue。没有异常 label，因此不能说是 anomaly case。它的价值在于可解释地展示 DBLP 多层图中的学术主题传播关系。

## 最终结论

最强 case 是 CFD，因为它同时满足：

- 来自 C++ 算法输出；
- 子图非常小；
- 节点可真实解释；
- 命中真实 label `loan_status=C`；
- 边结构清楚。

AML 的算法输出结构有意义，但没有命中 laundering label；AML 的 label-supported fallback path 可作为补充展示，不应混同为 optimizer solution。

Patents、Wikipedia、XBlock-ETH、DBLP 都是 semantic case study：它们有真实含义和可展示的小图，但不能用 label 语言过度解释。
