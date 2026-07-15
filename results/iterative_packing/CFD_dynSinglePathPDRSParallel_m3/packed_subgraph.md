# Iterative Packed Subgraph: CFD

- Local graph: `datasets/CFD/cfd_tripartite_pertx_ndrs_local.txt`
- Executable: `dynSinglePathPDRSParallel`
- Min nodes per layer target: `3`
- Accepted iterations: `[1, 2, 3]`
- Union layer counts: `{0: 3, 1: 3, 2: 3}`
- Union nodes: `9`
- Union edges: `6`
- Positive `loan_status` labels in union: `1`

## Iterations

| iter | objective | nodes | layer_counts |
|---:|---:|---:|---|
| 1 | 0.0388646 | 3 | `{0: 1, 1: 1, 2: 1}` |
| 2 | 0.0317366 | 3 | `{0: 1, 1: 1, 2: 1}` |
| 3 | 0.0317352 | 3 | `{0: 1, 1: 1, 2: 1}` |

## Union Edges

- `(0, 7349, 1315)`
- `(0, 7417, 1317)`
- `(0, 19888, 315)`
- `(1, 315, 25181)`
- `(1, 1315, 9670)`
- `(1, 1317, 9780)`

## Mapped Nodes

| layer | local_id | fields |
|---:|---:|---|
| 0 | 7349 | `{'global_id': '7349', 'local_id': '7349', 'layer': '0', 'role': 'U_source', 'node': 'U:1143481'}` |
| 0 | 7417 | `{'global_id': '7417', 'local_id': '7417', 'layer': '0', 'role': 'U_source', 'node': 'U:1144882'}` |
| 0 | 19888 | `{'global_id': '19888', 'local_id': '19888', 'layer': '0', 'role': 'U_source', 'node': 'U:265279'}` |
| 1 | 315 | `{'global_id': '60920', 'local_id': '315', 'layer': '1', 'role': 'V_middle', 'node': '906', 'in_flow': '40332.0', 'out_flow': '17920.0', 'b_v': '0.0', 'weight': '0.444312', 'loan_status': ''}` |
| 1 | 1315 | `{'global_id': '61920', 'local_id': '1315', 'layer': '1', 'role': 'V_middle', 'node': '3911', 'in_flow': '35040.0', 'out_flow': '15568.0', 'b_v': '0.0', 'weight': '0.444292', 'loan_status': ''}` |
| 1 | 1317 | `{'global_id': '61922', 'local_id': '1317', 'layer': '1', 'role': 'V_middle', 'node': '3916', 'in_flow': '266673.0', 'out_flow': '176190.2', 'b_v': '0.0', 'weight': '0.660698', 'loan_status': 'C'}` |
| 2 | 9670 | `{'global_id': '71771', 'local_id': '9670', 'layer': '2', 'role': 'W_target', 'node': 'W:1143509'}` |
| 2 | 9780 | `{'global_id': '71881', 'local_id': '9780', 'layer': '2', 'role': 'W_target', 'node': 'W:1144915'}` |
| 2 | 25181 | `{'global_id': '87282', 'local_id': '25181', 'layer': '2', 'role': 'W_target', 'node': 'W:265307'}` |

## All Iteration Records

- `{'iteration': 1, 'returncode': 0, 'objective': '0.0388646', 'nodes': [(0, 7417), (1, 1317), (2, 9780)], 'layer_counts': {0: 1, 1: 1, 2: 1}}`
- `{'iteration': 2, 'returncode': 0, 'objective': '0.0317366', 'nodes': [(0, 19888), (1, 315), (2, 25181)], 'layer_counts': {0: 1, 1: 1, 2: 1}}`
- `{'iteration': 3, 'returncode': 0, 'objective': '0.0317352', 'nodes': [(0, 7349), (1, 1315), (2, 9670)], 'layer_counts': {0: 1, 1: 1, 2: 1}}`