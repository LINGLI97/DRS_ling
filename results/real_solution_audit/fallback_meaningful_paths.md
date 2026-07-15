## AML fallback path
- Status: `meaningful_label_supported`
- Score: `1.285205`
- Path: `[(0, 5307), (1, 4720), (2, 29258), (3, 48229)]`
- Edges: `[(0, 5307, 4720), (1, 4720, 29258), (2, 29258, 48229)]`
- Positive labels on path: `1`
- Mapped node capacity by layer: `[27537, 32836, 83366, 57650]`

| layer | local_id | fields |
|---:|---:|---|
| 0 | 5307 | `{'global_id': '5307', 'local_id': '5307', 'layer': '0', 'role': 'core', 'account': '80193AA40', 'in_flow': '0.0', 'out_flow': '317.46', 'weight': '0.0', 'is_laundering': '0'}` |
| 1 | 4720 | `{'global_id': '32257', 'local_id': '4720', 'layer': '1', 'role': 'core', 'account': '801938870', 'in_flow': '317.46', 'out_flow': '317.1', 'weight': '0.9989', 'is_laundering': '0'}` |
| 2 | 29258 | `{'global_id': '89631', 'local_id': '29258', 'layer': '2', 'role': 'core', 'account': '80681D590', 'in_flow': '1820.67', 'out_flow': '2251.27', 'weight': '0.8087', 'is_laundering': '1'}` |
| 3 | 48229 | `{'global_id': '191968', 'local_id': '48229', 'layer': '3', 'role': 'core', 'account': '8110EA3F0', 'in_flow': '2251.27', 'out_flow': '0.0', 'weight': '0.0', 'is_laundering': '0'}` |

## DBLP fallback path
- Status: `meaningful_semantic`
- Score: `38.484331`
- Path: `[(0, 7034), (1, 588382), (2, 1478699), (3, 46579)]`
- Edges: `[(0, 7034, 588382), (1, 588382, 1478699), (2, 1478699, 46579)]`
- Positive labels on path: `0`
- Mapped node capacity by layer: `[11046, 2128189, 6090717, 153662]`

| layer | local_id | fields |
|---:|---:|---|
| 0 | 7034 | `{'global_id': '7034', 'local_id': '7034', 'layer': '0', 'role': 'core', 'topic': 'optimization problem', 'weight': '10795.0'}` |
| 1 | 588382 | `{'global_id': '599428', 'local_id': '588382', 'layer': '1', 'role': 'core', 'author_id': '53f4c7aedabfaee57c77c5c0', 'name': 'Dennis Ommen', 'weight': '48.0'}` |
| 2 | 1478699 | `{'global_id': '3617934', 'local_id': '1478699', 'layer': '2', 'role': 'core', 'paper_id': '53e9a6bbb7602d9702fed15f', 'weight': '4.0'}` |
| 3 | 46579 | `{'global_id': '8276531', 'local_id': '46579', 'layer': '3', 'role': 'core', 'venue': 'CogRobKR', 'weight': '4.0'}` |
