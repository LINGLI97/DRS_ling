# Multi-node Wikipedia Clickstream Case

- Source: union of existing C++ outputs
- Local graph: `datasets/Wikipedia_Clickstream/processed/clickstream_k5_knb_clicks_ndrs_local.txt`
- Used outputs: `['results/real_parallel/Wikipedia_Clickstream_job_35673791/dynSinglePathNDRSParallel/dynSinglePathNDRSParallel.out', 'results/real_parallel/Wikipedia_Clickstream_job_35673791/dynSinglePathPDRSParallel/dynSinglePathPDRSParallel.out', 'results/real_parallel/Wikipedia_Clickstream_job_35674077/CGPNDRSParallel/CGPNDRSParallel.out']`
- Layer counts: `{0: 3, 1: 3, 2: 4, 3: 4, 4: 4}`
- Nodes: `18`
- Edges among selected nodes: `15`

## Edges

- `(0, 3684, 5938)`
- `(0, 54068, 94777)`
- `(0, 83471, 48468)`
- `(1, 5938, 275958)`
- `(1, 5938, 1138656)`
- `(1, 48468, 867680)`
- `(1, 94777, 326795)`
- `(2, 275958, 864957)`
- `(2, 326795, 580505)`
- `(2, 867680, 466109)`
- `(2, 1138656, 187246)`
- `(3, 187246, 90093)`
- `(3, 466109, 52767)`
- `(3, 580505, 133178)`
- `(3, 864957, 242403)`

## Mapped Nodes

| layer | local_id | title | strength |
|---:|---:|---|---:|
| 0 | 3684 | `Abraham_Lim` | 66 |
| 0 | 54068 | `Main_page_(disambiguation)` | 2836 |
| 0 | 83471 | `The_Deal` | 202 |
| 1 | 5938 | `Abraham_Lim_(actor)` | 1307 |
| 1 | 48468 | `Elle_Kennedy` | 179062 |
| 1 | 94777 | `Main_Page` | 2509949 |
| 2 | 275958 | `Clickbait_(miniseries)` | 10174 |
| 2 | 326795 | `Deaths_in_2026` | 3904423 |
| 2 | 867680 | `Off_Campus` | 2043374 |
| 2 | 1138656 | `The_Boys_(TV_series)` | 2224153 |
| 3 | 187246 | `Cathedral_Church_of_St._James_(Toronto)` | 372 |
| 3 | 466109 | `Khobe_Clarke` | 51320 |
| 3 | 580505 | `Michael_Sollis` | 14456 |
| 3 | 864957 | `Tony_Ayres` | 579 |
| 4 | 52767 | `Calgary_Academy` | 275 |
| 4 | 90093 | `Frederick_William_Cumberland` | 22 |
| 4 | 133178 | `Larry_Sitsky` | 116 |
| 4 | 242403 | `Walking_on_Water_(2002_film)` | 37 |