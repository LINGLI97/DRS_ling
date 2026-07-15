# Iterative Packed Subgraph: AML

- Local graph: `datasets/AML/processed/aml_HI-Small_bfs_k4_knb_ndrs_local.txt`
- Executable: `dynSinglePathPDRSParallel`
- Min nodes per layer target: `3`
- Accepted iterations: `[1, 2, 3]`
- Union layer counts: `{0: 3, 1: 3, 2: 3, 3: 3}`
- Union nodes: `12`
- Union edges: `9`
- Positive `is_laundering` labels in union: `0`

## Iterations

| iter | objective | nodes | layer_counts |
|---:|---:|---:|---|
| 1 | 0.474319 | 4 | `{0: 1, 1: 1, 2: 1, 3: 1}` |
| 2 | 0.458459 | 4 | `{0: 1, 1: 1, 2: 1, 3: 1}` |
| 3 | 0.455921 | 4 | `{0: 1, 1: 1, 2: 1, 3: 1}` |

## Union Edges

- `(0, 521, 1165)`
- `(0, 2510, 6751)`
- `(0, 12219, 15002)`
- `(1, 1165, 53874)`
- `(1, 6751, 33753)`
- `(1, 15002, 40608)`
- `(2, 33753, 32744)`
- `(2, 40608, 41842)`
- `(2, 53874, 36018)`

## Mapped Nodes

| layer | local_id | fields |
|---:|---:|---|
| 0 | 521 | `{'global_id': '521', 'local_id': '521', 'layer': '0', 'role': 'core', 'account': '8001393D0', 'in_flow': '0.0', 'out_flow': '35593078.55', 'weight': '0.0', 'is_laundering': '0'}` |
| 0 | 2510 | `{'global_id': '2510', 'local_id': '2510', 'layer': '0', 'role': 'core', 'account': '80099F520', 'in_flow': '0.0', 'out_flow': '1732621.7', 'weight': '0.0', 'is_laundering': '0'}` |
| 0 | 12219 | `{'global_id': '12219', 'local_id': '12219', 'layer': '0', 'role': 'core', 'account': '805C44380', 'in_flow': '0.0', 'out_flow': '34723.15', 'weight': '0.0', 'is_laundering': '0'}` |
| 1 | 1165 | `{'global_id': '28702', 'local_id': '1165', 'layer': '1', 'role': 'core', 'account': '800542DA0', 'in_flow': '9639.14', 'out_flow': '9432.4', 'weight': '0.9786', 'is_laundering': '0'}` |
| 1 | 6751 | `{'global_id': '34288', 'local_id': '6751', 'layer': '1', 'role': 'core', 'account': '8027E31E0', 'in_flow': '31575.04', 'out_flow': '34720.72', 'weight': '0.9094', 'is_laundering': '0'}` |
| 1 | 15002 | `{'global_id': '42539', 'local_id': '15002', 'layer': '1', 'role': 'core', 'account': '806E72BA0', 'in_flow': '34723.15', 'out_flow': '34350.03', 'weight': '0.9893', 'is_laundering': '0'}` |
| 2 | 33753 | `{'global_id': '94126', 'local_id': '33753', 'layer': '2', 'role': 'core', 'account': '807A787F0', 'in_flow': '26637.58', 'out_flow': '26964.49', 'weight': '0.9879', 'is_laundering': '0'}` |
| 2 | 40608 | `{'global_id': '100981', 'local_id': '40608', 'layer': '2', 'role': 'core', 'account': '8094B9130', 'in_flow': '34350.03', 'out_flow': '40670.98', 'weight': '0.8446', 'is_laundering': '0'}` |
| 2 | 53874 | `{'global_id': '114247', 'local_id': '53874', 'layer': '2', 'role': 'core', 'account': '80CA759C0', 'in_flow': '3870.51', 'out_flow': '4579.77', 'weight': '0.8451', 'is_laundering': '0'}` |
| 3 | 32744 | `{'global_id': '176483', 'local_id': '32744', 'layer': '3', 'role': 'core', 'account': '80B7D58B0', 'in_flow': '26964.49', 'out_flow': '0.0', 'weight': '0.0', 'is_laundering': '0'}` |
| 3 | 36018 | `{'global_id': '179757', 'local_id': '36018', 'layer': '3', 'role': 'core', 'account': '80CA78DE0', 'in_flow': '4579.77', 'out_flow': '0.0', 'weight': '0.0', 'is_laundering': '0'}` |
| 3 | 41842 | `{'global_id': '185581', 'local_id': '41842', 'layer': '3', 'role': 'core', 'account': '80EC31D50', 'in_flow': '40670.98', 'out_flow': '0.0', 'weight': '0.0', 'is_laundering': '0'}` |

## All Iteration Records

- `{'iteration': 1, 'returncode': 0, 'objective': '0.474319', 'nodes': [(0, 2510), (1, 6751), (2, 33753), (3, 32744)], 'layer_counts': {0: 1, 1: 1, 2: 1, 3: 1}}`
- `{'iteration': 2, 'returncode': 0, 'objective': '0.458459', 'nodes': [(0, 12219), (1, 15002), (2, 40608), (3, 41842)], 'layer_counts': {0: 1, 1: 1, 2: 1, 3: 1}}`
- `{'iteration': 3, 'returncode': 0, 'objective': '0.455921', 'nodes': [(0, 521), (1, 1165), (2, 53874), (3, 36018)], 'layer_counts': {0: 1, 1: 1, 2: 1, 3: 1}}`