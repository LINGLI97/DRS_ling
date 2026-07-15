# All Multi-node Case Studies

All cases below use layer-local input graphs. Each selected subgraph has at least 3 nodes in every layer.

| Dataset | Method | Layer counts | Nodes | Edges | Evidence |
|---|---|---:|---:|---:|---|
| CFD | iterative packing over `dynSinglePathPDRSParallel` | `{0:3,1:3,2:3}` | 9 | 6 | label-supported: one `loan_status=C` account |
| AML | iterative packing over `dynSinglePathPDRSParallel` | `{0:3,1:3,2:3,3:3}` | 12 | 9 | semantic money-flow; no laundering label hit |
| Patents | iterative packing over `dynSinglePathPDRSParallel` | `{0:3,1:3,2:3,3:3}` | 12 | 9 | semantic patent citation chains |
| Wikipedia_Clickstream | union of existing C++ outputs | `{0:3,1:3,2:4,3:4,4:4}` | 18 | 15 | semantic clickstream navigation subgraph |
| XBlock-ETH | iterative packing over `dynSinglePathPDRSParallel` | `{0:3,1:3,2:3,3:3}` | 12 | 9 | semantic high-value transaction funnels; no `isp=1` hit |
| DBLP | disjoint path extraction on local graph | `{0:3,1:3,2:3,3:3}` | 12 | 9 | semantic topic-author-paper-venue subgraph |

## Case Files

- CFD: `results/iterative_packing/CFD_dynSinglePathPDRSParallel_m3/case_study_zh.md`
- AML: `results/iterative_packing/AML_dynSinglePathPDRSParallel_m3/packed_subgraph.md`
- Patents: `results/iterative_packing/Patents_dynSinglePathPDRSParallel_m3/packed_subgraph.md`
- Wikipedia Clickstream: `results/iterative_packing/Wikipedia_Clickstream_union_existing_m3/case_study_zh.md`
- XBlock-ETH: `results/iterative_packing/XBlock-ETH_dynSinglePathPDRSParallel_m3/packed_subgraph.md`
- DBLP: `results/iterative_packing/DBLP_semantic_disjoint_m3/case_study_zh.md`

## Interpretation

The strongest case remains CFD because it is both algorithm-derived and label-supported. AML and XBlock-ETH produce meaningful flow/funnel structures but do not hit their respective positive labels in the packed optimizer outputs, so they should be treated as semantic candidates rather than confirmed suspicious cases. Patents, Wikipedia, and DBLP do not have anomaly labels in the processed mapping, so their value is interpretability: citation lineage, navigation behavior, and academic topic-author-paper-venue structure.
