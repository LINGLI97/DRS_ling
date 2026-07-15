# Iterative Packed Subgraph: XBlock-ETH

- Local graph: `datasets/XBlock-ETH/processed/xblock_eth_k4_knb_amount_ndrs_local.txt`
- Executable: `dynSinglePathPDRSParallel`
- Min nodes per layer target: `3`
- Accepted iterations: `[1, 2, 3]`
- Union layer counts: `{0: 3, 1: 3, 2: 3, 3: 3}`
- Union nodes: `12`
- Union edges: `9`
- Positive `isp` labels in union: `0`

## Iterations

| iter | objective | nodes | layer_counts |
|---:|---:|---:|---|
| 1 | 2.63043e+06 | 4 | `{0: 1, 1: 1, 2: 1, 3: 1}` |
| 2 | 2.23384e+06 | 4 | `{0: 1, 1: 1, 2: 1, 3: 1}` |
| 3 | 929326 | 4 | `{0: 1, 1: 1, 2: 1, 3: 1}` |

## Union Edges

- `(0, 19508, 8620)`
- `(0, 301275, 2878)`
- `(0, 325999, 2198)`
- `(1, 2198, 396066)`
- `(1, 2878, 570761)`
- `(1, 8620, 419539)`
- `(2, 396066, 6787)`
- `(2, 419539, 44807)`
- `(2, 570761, 26629)`

## Mapped Nodes

| layer | local_id | fields |
|---:|---:|---|
| 0 | 19508 | `{'global_id': '19508', 'local_id': '19508', 'layer': '0', 'role': 'core', 'address': '0x07c62a47ebe0fa853bb83375e488896ce71266df', 'isp': '0', 'strength': '2604101.1', 'weight': '2604101.1'}` |
| 0 | 301275 | `{'global_id': '301275', 'local_id': '301275', 'layer': '0', 'role': 'core', 'address': '0xb96d4b3b90738985638db91c8cf156c002f8864c', 'isp': '0', 'strength': '0.05', 'weight': '0.05'}` |
| 0 | 325999 | `{'global_id': '325999', 'local_id': '325999', 'layer': '0', 'role': 'core', 'address': '0xc912507940c2fa345557dae96a9fff1c4575cd36', 'isp': '0', 'strength': '5.0', 'weight': '5.0'}` |
| 1 | 2198 | `{'global_id': '415321', 'local_id': '2198', 'layer': '1', 'role': 'core', 'address': '0x1cce2a89b31a9539333af0e61ee92de869c1acb7', 'isp': '0', 'strength': '791.747506', 'weight': '791.7475064925553'}` |
| 1 | 2878 | `{'global_id': '416001', 'local_id': '2878', 'layer': '1', 'role': 'core', 'address': '0x267be1c1d684f78cb4f6a176c4911b741e4ffdc0', 'isp': '0', 'strength': '8925958.526612', 'weight': '8925958.526611933'}` |
| 1 | 8620 | `{'global_id': '421743', 'local_id': '8620', 'layer': '1', 'role': 'core', 'address': '0x73957709695e73fd175582105c44743cf0fb6f2f', 'isp': '0', 'strength': '3901181.546124', 'weight': '3901181.546123811'}` |
| 2 | 396066 | `{'global_id': '827970', 'local_id': '396066', 'layer': '2', 'role': 'core', 'address': '0x7727e5113d1d161373623e5f49fd568b4f543a9e', 'isp': '0', 'strength': '8001262.907795', 'weight': '8001262.907795478'}` |
| 2 | 419539 | `{'global_id': '851443', 'local_id': '419539', 'layer': '2', 'role': 'core', 'address': '0x7e48555451c7e46afe4ee81e95069440bea6d0c8', 'isp': '0', 'strength': '1.1371', 'weight': '1.1371'}` |
| 2 | 570761 | `{'global_id': '1002665', 'local_id': '570761', 'layer': '2', 'role': 'core', 'address': '0xabf3cbba4a3b5a2bafc728a9f07cabda41a1846a', 'isp': '0', 'strength': '9290.345175', 'weight': '9290.345174789993'}` |
| 3 | 6787 | `{'global_id': '1284967', 'local_id': '6787', 'layer': '3', 'role': 'core', 'address': '0x1151314c646ce4e0efd76d1af4760ae66a9fe30f', 'isp': '0', 'strength': '23563131.738978', 'weight': '23563131.73897772'}` |
| 3 | 26629 | `{'global_id': '1304809', 'local_id': '26629', 'layer': '3', 'role': 'core', 'address': '0x454f0409efe89ddbdb0ff8c24cefb82942b1bed5', 'isp': '0', 'strength': '99.331401', 'weight': '99.33140103999999'}` |
| 3 | 44807 | `{'global_id': '1322987', 'local_id': '44807', 'layer': '3', 'role': 'core', 'address': '0x74e2bd47fbff5e3e01e49b46df3f141f3a0e7239', 'isp': '0', 'strength': '0.25', 'weight': '0.25'}` |

## All Iteration Records

- `{'iteration': 1, 'returncode': 0, 'objective': '2.63043e+06', 'nodes': [(0, 325999), (1, 2198), (2, 396066), (3, 6787)], 'layer_counts': {0: 1, 1: 1, 2: 1, 3: 1}}`
- `{'iteration': 2, 'returncode': 0, 'objective': '2.23384e+06', 'nodes': [(0, 301275), (1, 2878), (2, 570761), (3, 26629)], 'layer_counts': {0: 1, 1: 1, 2: 1, 3: 1}}`
- `{'iteration': 3, 'returncode': 0, 'objective': '929326', 'nodes': [(0, 19508), (1, 8620), (2, 419539), (3, 44807)], 'layer_counts': {0: 1, 1: 1, 2: 1, 3: 1}}`