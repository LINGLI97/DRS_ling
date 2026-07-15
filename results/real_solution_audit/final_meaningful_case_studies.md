# Meaningful Real-Dataset Case Studies

This report keeps only small, displayable subgraphs whose nodes can be mapped back to real-world entities. Ground-truth labels are used when available, but a label is not required if the subgraph has clear semantic meaning.

All real graph inputs used here are layer-local NDRS files. The local-id requirement was validated for AML, CFD, Patents, Wikipedia Clickstream, XBlock-ETH, and DBLP with `scripts/validate_local_graphs.py`.

The previous XBlock-only case study was removed because it over-emphasized an unlabeled risk candidate. Here, XBlock is kept only as a semantic high-value transaction funnel, not as a phishing accusation.

## Summary

| Dataset | Source | Size | Evidence type | Meaningful solution |
|---|---|---:|---|---|
| AML | `dynSinglePathPDRSParallel` output on local graph | 4 nodes / 3 edges | semantic | high-balance money-flow path; no laundering label hit |
| CFD | `dynSinglePathPDRSParallel` output | 3 nodes / 2 edges | label-supported | loan-risk middle account routes incoming external funds to an outgoing target |
| Patents | `dynSinglePathPDRSParallel` output | 4 nodes / 3 edges | semantic | category-2 patent citation chain with high received-citation weights |
| Wikipedia_Clickstream | `dynSinglePathPDRSParallel` output | 5 nodes / 4 edges | semantic | high-traffic clickstream navigation path from Main Page to current-event pages |
| XBlock-ETH | `dynSinglePathPDRSParallel` output | 4 nodes / 3 edges | semantic | high-value Ethereum transaction funnel among unlabeled addresses |
| DBLP | fallback extraction on real graph | 4 nodes / 3 edges | semantic | topic-author-paper-venue academic path |

## AML: High-Balance Money Flow

Status: `meaningful_semantic`

Algorithm output:

`results/real_parallel/AML_local_20260714_0805/dynSinglePathPDRSParallel/dynSinglePathPDRSParallel.out`

Path:

`80099F520 -> 8027E31E0 -> 807A787F0 -> 80B7D58B0`

Edges:

- `(0, 2510) -> (1, 6751)`
- `(1, 6751) -> (2, 33753)`
- `(2, 33753) -> (3, 32744)`

| Layer | Entity | Meaning | Key fields |
|---:|---|---|---|
| 0 | `80099F520` | source account | out_flow `1732621.7`, laundering `0` |
| 1 | `8027E31E0` | relay account | in_flow `31575.04`, out_flow `34720.72`, weight `0.9094`, laundering `0` |
| 2 | `807A787F0` | relay account | in_flow `26637.58`, out_flow `26964.49`, weight `0.9879`, laundering `0` |
| 3 | `80B7D58B0` | sink account | in_flow `26964.49`, laundering `0` |

Why it is meaningful: this is a compact algorithm-discovered money-flow path with two highly balanced pass-through accounts. It does not hit the AML laundering label, so it should be treated as semantic evidence of pass-through behavior rather than a confirmed laundering case.

Label-supported fallback path:

`80193AA40 -> 801938870 -> 80681D590 -> 8110EA3F0`

This fallback path is extracted directly from the real local graph and mapping, not from the C++ optimizer output. It contains account `80681D590` with `is_laundering=1`, and is kept as a displayable label-supported sanity check.

## CFD: Loan-Risk Transfer Path

Status: `meaningful_label_supported`

Algorithm output:

`results/real_parallel/CFD_job_35673788/dynSinglePathPDRSParallel/dynSinglePathPDRSParallel.out`

Path:

`U:1144882 -> account 3916 -> W:1144915`

Edges:

- `(0, 7417) -> (1, 1317)`
- `(1, 1317) -> (2, 9780)`

| Layer | Entity | Meaning | Key fields |
|---:|---|---|---|
| 0 | `U:1144882` | external source | source transfer node |
| 1 | account `3916` | Czech bank account | in_flow `266673.0`, out_flow `176190.2`, weight `0.660698`, loan_status `C` |
| 2 | `W:1144915` | external target | target transfer node |

Why it is meaningful: the selected middle account has real `loan_status=C`, a risk/default label in the CFD preprocessing. The subgraph is tiny and directly explains a cross-bank inflow-to-outflow pattern around a risky account.

## Patents: High-Citation Category-2 Citation Chain

Status: `meaningful_semantic`

Algorithm output:

`results/real_parallel/Patents_job_35673790/dynSinglePathPDRSParallel/dynSinglePathPDRSParallel.out`

Path:

`4309756 -> 4558413 -> 4887204 -> 5218697`

Edges:

- `(0, 203884) -> (1, 342397)`
- `(1, 342397) -> (2, 88293)`
- `(2, 88293) -> (3, 19395)`

| Layer | Patent | Year | Category | Citations received | Weight |
|---:|---|---:|---:|---:|---:|
| 0 | `4309756` | 1982 | 2 | 19 | 2.995732 |
| 1 | `4558413` | 1985 | 2 | 267 | 5.590987 |
| 2 | `4887204` | 1989 | 2 | 87 | 4.477337 |
| 3 | `5218697` | 1993 | 2 | 30 | 3.433987 |

Why it is meaningful: it is a coherent temporal citation chain within the same patent category, centered on a highly cited 1985 patent. There is no fraud label here, but the subgraph is interpretable as a compact influential technology lineage.

## Wikipedia Clickstream: High-Traffic Navigation Path

Status: `meaningful_semantic`

Algorithm output:

`results/real_parallel/Wikipedia_Clickstream_job_35673791/dynSinglePathPDRSParallel/dynSinglePathPDRSParallel.out`

Path:

`Main_page_(disambiguation) -> Main_Page -> Deaths_in_2026 -> Michael_Sollis -> Larry_Sitsky`

Edges:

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

Why it is meaningful: the subgraph captures a real clickstream path from the Main Page into a high-attention current-events page and then into biographical pages. It is small, displayable, and semantically coherent as user navigation behavior.

## XBlock-ETH: High-Value Ethereum Transaction Funnel

Status: `meaningful_semantic`

Algorithm output:

`results/real_parallel/XBlock-ETH_job_35673789/dynSinglePathPDRSParallel/dynSinglePathPDRSParallel.out`

Path:

`0xc912...cd36 -> 0x1cce...acb7 -> 0x7727...a9e -> 0x1151...30f`

Edges:

- `(0, 325999) -> (1, 2198)`
- `(1, 2198) -> (2, 396066)`
- `(2, 396066) -> (3, 6787)`

| Layer | Address | `isp` | Strength |
|---:|---|---:|---:|
| 0 | `0xc912507940c2fa345557dae96a9fff1c4575cd36` | 0 | 5.0 |
| 1 | `0x1cce2a89b31a9539333af0e61ee92de869c1acb7` | 0 | 791.747506 |
| 2 | `0x7727e5113d1d161373623e5f49fd568b4f543a9e` | 0 | 8,001,262.907795 |
| 3 | `0x1151314c646ce4e0efd76d1af4760ae66a9fe30f` | 0 | 23,563,131.738978 |

Why it is meaningful: this is not label-supported phishing evidence because all selected `isp` values are `0`. It is still a meaningful semantic subgraph: a compact, high-strength transaction funnel where value concentrates sharply in the downstream addresses. The correct use is investigation prioritization, not classification.

## DBLP: Topic-Author-Paper-Venue Path

Status: `meaningful_semantic`

Path:

`optimization problem -> Dennis Ommen -> paper 53e9a6bbb7602d9702fed15f -> CogRobKR`

Edges:

- `(0, 7034) -> (1, 588382)`
- `(1, 588382) -> (2, 1478699)`
- `(2, 1478699) -> (3, 46579)`

| Layer | Entity | Meaning | Weight |
|---:|---|---|---:|
| 0 | `optimization problem` | topic | 10,795 |
| 1 | `Dennis Ommen` | author | 48 |
| 2 | `53e9a6bbb7602d9702fed15f` | paper | 4.0 |
| 3 | `CogRobKR` | venue | 4.0 |

Why it is meaningful: the historical DBLP algorithm outputs could not be fully mapped because the graph and topic mapping are version-mismatched. This fallback path uses only nodes with valid mapping and real graph edges, producing a clean topic-author-paper-venue explanation.

## Removed Or Rejected Outputs

- Old `results/case_study_xblock_eth.md`: deleted because it framed an unlabeled XBlock path too strongly.
- CFD outputs with no selected edge after mapping: rejected.
- Patents/Wikipedia/XBlock empty or failed outputs: rejected.
- Historical DBLP outputs: rejected for final case-study use because layer-0 nodes could not be mapped with the current topic mapping.
- Gurobi runtime issue: resolved by running `module load gurobi/9.5.2-gcc-13.2.0`. The original AML file used global edge ids, so it was converted with `datasets/convert_global_to_local.py` before running C++ algorithms. All final graph inputs are local-id files.
