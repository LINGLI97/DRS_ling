# Iterative Packed Subgraph: Patents

- Local graph: `datasets/Patents/processed/patents_k4_knb_log-citations_ndrs_local.txt`
- Executable: `dynSinglePathPDRSParallel`
- Min nodes per layer target: `3`
- Accepted iterations: `[1, 2, 3]`
- Union layer counts: `{0: 3, 1: 3, 2: 3, 3: 3}`
- Union nodes: `12`
- Union edges: `9`
- Positive labels in union: `n/a`

## Iterations

| iter | objective | nodes | layer_counts |
|---:|---:|---:|---|
| 1 | 4.12451 | 4 | `{0: 1, 1: 1, 2: 1, 3: 1}` |
| 2 | 3.97247 | 4 | `{0: 1, 1: 1, 2: 1, 3: 1}` |
| 3 | 3.94545 | 4 | `{0: 1, 1: 1, 2: 1, 3: 1}` |

## Union Edges

- `(0, 189588, 195413)`
- `(0, 203884, 342397)`
- `(0, 204083, 367106)`
- `(1, 195413, 19272)`
- `(1, 342397, 88293)`
- `(1, 367106, 76281)`
- `(2, 19272, 5053)`
- `(2, 76281, 9890)`
- `(2, 88293, 19395)`

## Mapped Nodes

| layer | local_id | fields |
|---:|---:|---|
| 0 | 189588 | `{'global_id': '189588', 'local_id': '189588', 'layer': '0', 'role': 'core', 'patent': '3813316', 'cat': '3', 'gyear': '1974', 'creceive': '15', 'weight': '2.772589'}` |
| 0 | 203884 | `{'global_id': '203884', 'local_id': '203884', 'layer': '0', 'role': 'core', 'patent': '4309756', 'cat': '2', 'gyear': '1982', 'creceive': '19', 'weight': '2.995732'}` |
| 0 | 204083 | `{'global_id': '204083', 'local_id': '204083', 'layer': '0', 'role': 'core', 'patent': '4343993', 'cat': '4', 'gyear': '1982', 'creceive': '134', 'weight': '4.905275'}` |
| 1 | 195413 | `{'global_id': '403406', 'local_id': '195413', 'layer': '1', 'role': 'core', 'patent': '4237224', 'cat': '3', 'gyear': '1980', 'creceive': '200', 'weight': '5.303305'}` |
| 1 | 342397 | `{'global_id': '550390', 'local_id': '342397', 'layer': '1', 'role': 'core', 'patent': '4558413', 'cat': '2', 'gyear': '1985', 'creceive': '267', 'weight': '5.590987'}` |
| 1 | 367106 | `{'global_id': '575099', 'local_id': '367106', 'layer': '1', 'role': 'core', 'patent': '4618767', 'cat': '4', 'gyear': '1986', 'creceive': '27', 'weight': '3.332205'}` |
| 2 | 19272 | `{'global_id': '991437', 'local_id': '19272', 'layer': '2', 'role': 'core', 'patent': '4419446', 'cat': '3', 'gyear': '1983', 'creceive': '54', 'weight': '4.007333'}` |
| 2 | 76281 | `{'global_id': '1048446', 'local_id': '76281', 'layer': '2', 'role': 'core', 'patent': '4823004', 'cat': '4', 'gyear': '1989', 'creceive': '34', 'weight': '3.555348'}` |
| 2 | 88293 | `{'global_id': '1060458', 'local_id': '88293', 'layer': '2', 'role': 'core', 'patent': '4887204', 'cat': '2', 'gyear': '1989', 'creceive': '87', 'weight': '4.477337'}` |
| 3 | 5053 | `{'global_id': '1331647', 'local_id': '5053', 'layer': '3', 'role': 'core', 'patent': '4727028', 'cat': '3', 'gyear': '1988', 'creceive': '44', 'weight': '3.806662'}` |
| 3 | 9890 | `{'global_id': '1336484', 'local_id': '9890', 'layer': '3', 'role': 'core', 'patent': '4935634', 'cat': '4', 'gyear': '1990', 'creceive': '53', 'weight': '3.988984'}` |
| 3 | 19395 | `{'global_id': '1345989', 'local_id': '19395', 'layer': '3', 'role': 'core', 'patent': '5218697', 'cat': '2', 'gyear': '1993', 'creceive': '30', 'weight': '3.433987'}` |

## All Iteration Records

- `{'iteration': 1, 'returncode': 0, 'objective': '4.12451', 'nodes': [(0, 203884), (1, 342397), (2, 88293), (3, 19395)], 'layer_counts': {0: 1, 1: 1, 2: 1, 3: 1}}`
- `{'iteration': 2, 'returncode': 0, 'objective': '3.97247', 'nodes': [(0, 189588), (1, 195413), (2, 19272), (3, 5053)], 'layer_counts': {0: 1, 1: 1, 2: 1, 3: 1}}`
- `{'iteration': 3, 'returncode': 0, 'objective': '3.94545', 'nodes': [(0, 204083), (1, 367106), (2, 76281), (3, 9890)], 'layer_counts': {0: 1, 1: 1, 2: 1, 3: 1}}`