# Multi-node DBLP Semantic Case

- Source: fallback disjoint path extraction on local DBLP graph
- Local graph: `datasets/dblp/processed/dblp_4layer_topic_knb_drs_local.txt`
- Reason: historical DBLP C++ output has layer-0 ids outside the available topic mapping
- Layer counts: `{0: 3, 1: 3, 2: 3, 3: 3}`
- Nodes: `12`
- Edges: `9`

## Paths

- Path 1, score `38.4843`: `[(0, 7034), (1, 588382), (2, 1478699), (3, 46579)]`
- Path 2, score `36.5156`: `[(0, 6392), (1, 179065), (2, 3431809), (3, 152458)]`
- Path 3, score `35.9642`: `[(0, 5699), (1, 22538), (2, 2234832), (3, 152573)]`

## Edges

- `(0, 7034, 588382)`
- `(1, 588382, 1478699)`
- `(2, 1478699, 46579)`
- `(0, 6392, 179065)`
- `(1, 179065, 3431809)`
- `(2, 3431809, 152458)`
- `(0, 5699, 22538)`
- `(1, 22538, 2234832)`
- `(2, 2234832, 152573)`

## Mapped Nodes

| layer | local_id | mapped fields |
|---:|---:|---|
| 0 | 5699 | `{'topic': 'manufacturing process', 'name': '', 'author_id': '', 'paper_id': '', 'venue': '', 'weight': '1232.0'}` |
| 0 | 6392 | `{'topic': 'multimedia learning', 'name': '', 'author_id': '', 'paper_id': '', 'venue': '', 'weight': '1084.0'}` |
| 0 | 7034 | `{'topic': 'optimization problem', 'name': '', 'author_id': '', 'paper_id': '', 'venue': '', 'weight': '10795.0'}` |
| 1 | 22538 | `{'topic': '', 'name': 'Johanna Daily', 'author_id': '53f36702dabfae4b3499da26', 'paper_id': '', 'venue': '', 'weight': '76.0'}` |
| 1 | 179065 | `{'topic': '', 'name': 'Sylvain Sardy', 'author_id': '53f431cadabfaee1c0a6cba8', 'paper_id': '', 'venue': '', 'weight': '541.0'}` |
| 1 | 588382 | `{'topic': '', 'name': 'Dennis Ommen', 'author_id': '53f4c7aedabfaee57c77c5c0', 'paper_id': '', 'venue': '', 'weight': '48.0'}` |
| 2 | 1478699 | `{'topic': '', 'name': '', 'author_id': '', 'paper_id': '53e9a6bbb7602d9702fed15f', 'venue': '', 'weight': '4.0'}` |
| 2 | 2234832 | `{'topic': '', 'name': '', 'author_id': '', 'paper_id': '5550417745ce0a409eb3b87a', 'venue': '', 'weight': '4.700439718141092'}` |
| 2 | 3431809 | `{'topic': '', 'name': '', 'author_id': '', 'paper_id': '5a73cb7417c44a0b3035a483', 'venue': '', 'weight': '4.700439718141092'}` |
| 3 | 46579 | `{'topic': '', 'name': '', 'author_id': '', 'paper_id': '', 'venue': 'CogRobKR', 'weight': '4.0'}` |
| 3 | 152458 | `{'topic': '', 'name': '', 'author_id': '', 'paper_id': '', 'venue': "dgo '17 Proceedings of the 18th Annual International Conference on Digital Government Research", 'weight': '19.0'}` |
| 3 | 152573 | `{'topic': '', 'name': '', 'author_id': '', 'paper_id': '', 'venue': 'emnlp 2022', 'weight': '2.0'}` |