# Wikipedia Clickstream Strongly Interpretable Case Study

- Source: one-pass beam mining on local Wikipedia Clickstream graph
- Acceptance rule: page-title sequence must have obvious semantic continuity
- Connectivity rule: after the seed path, every accepted path must overlap the existing union and add at least one new node
- Subgraph expansion rule: if a layer is still short, add only adjacent real edges whose endpoint titles directly explain the click
- Rejection behavior: failed or disconnected candidates are discarded, then mining continues through the ranked candidate list
- Candidate paths checked: `30000`
- Accepted paths: `12`
- Rejected candidates before success: `29988`
- Min nodes per layer target: `3`
- Layer counts: `{0: 3, 1: 3, 2: 3, 3: 4, 4: 10}`
- Nodes: `23`
- Edges: `24`

## Accepted paths

### Path 1
- Score: `49.9200`
- Local path: `[(0, 24780), (1, 120704), (2, 51634), (3, 47772), (4, 19164)]`
- Why accepted: each click step has direct title support=["alias `EPL` expands to ['league', 'premier']", "shared words ['league', 'premier']", "shared words ['league']", "shared words ['league', 'uefa', 'youth']"]; recurring theme words=['league']

| layer | local_id | title | strength | role |
|---:|---:|---|---:|---|
| 0 | 24780 | `EPL` | 2125 | core |
| 1 | 120704 | `Premier League` | 861726 | core |
| 2 | 51634 | `2025–26 Premier League` | 1117704 | core |
| 3 | 47772 | `2025–26 UEFA Youth League` | 10623 | core |
| 4 | 19164 | `2025–26 UEFA Youth League Domestic Champions Path` | 219 | core |

### Path 2
- Score: `49.7993`
- Local path: `[(0, 24780), (1, 120704), (2, 51634), (3, 47772), (4, 19165)]`
- Why accepted: each click step has direct title support=["alias `EPL` expands to ['league', 'premier']", "shared words ['league', 'premier']", "shared words ['league']", "shared words ['league', 'uefa', 'youth']"]; recurring theme words=['league']

| layer | local_id | title | strength | role |
|---:|---:|---|---:|---|
| 0 | 24780 | `EPL` | 2125 | core |
| 1 | 120704 | `Premier League` | 861726 | core |
| 2 | 51634 | `2025–26 Premier League` | 1117704 | core |
| 3 | 47772 | `2025–26 UEFA Youth League` | 10623 | core |
| 4 | 19165 | `2025–26 UEFA Youth League league phase` | 194 | core |

### Path 3
- Score: `49.6030`
- Local path: `[(0, 24780), (1, 120704), (2, 51827), (3, 47772), (4, 19164)]`
- Why accepted: each click step has direct title support=["alias `EPL` expands to ['league', 'premier']", "shared words ['league']", "shared words ['league', 'uefa']", "shared words ['league', 'uefa', 'youth']"]; recurring theme words=['league', 'uefa']

| layer | local_id | title | strength | role |
|---:|---:|---|---:|---|
| 0 | 24780 | `EPL` | 2125 | core |
| 1 | 120704 | `Premier League` | 861726 | core |
| 2 | 51827 | `2025–26 UEFA Champions League` | 814078 | core |
| 3 | 47772 | `2025–26 UEFA Youth League` | 10623 | core |
| 4 | 19164 | `2025–26 UEFA Youth League Domestic Champions Path` | 219 | core |

### Path 4
- Score: `47.7839`
- Local path: `[(0, 24780), (1, 120704), (2, 51827), (3, 47767), (4, 188305)]`
- Why accepted: each click step has direct title support=["alias `EPL` expands to ['league', 'premier']", "shared words ['league']", "shared words ['champions', 'league', 'uefa']", "shared words ['futsal']"]; recurring theme words=['league']

| layer | local_id | title | strength | role |
|---:|---:|---|---:|---|
| 0 | 24780 | `EPL` | 2125 | core |
| 1 | 120704 | `Premier League` | 861726 | core |
| 2 | 51827 | `2025–26 UEFA Champions League` | 814078 | core |
| 3 | 47767 | `2025–26 UEFA Futsal Champions League` | 7431 | core |
| 4 | 188305 | `RSC Anderlecht Futsal` | 50 | core |

### Path 5
- Score: `47.6786`
- Local path: `[(0, 24780), (1, 120704), (2, 51827), (3, 47334), (4, 19075)]`
- Why accepted: each click step has direct title support=["alias `EPL` expands to ['league', 'premier']", "shared words ['league']", "shared words ['champions', 'league']", "shared words ['aquatics', 'champions', 'european', 'league', 'women']"]; recurring theme words=['champions', 'league']

| layer | local_id | title | strength | role |
|---:|---:|---|---:|---|
| 0 | 24780 | `EPL` | 2125 | core |
| 1 | 120704 | `Premier League` | 861726 | core |
| 2 | 51827 | `2025–26 UEFA Champions League` | 814078 | core |
| 3 | 47334 | `2025–26 European Aquatics Women's Champions League` | 1564 | core |
| 4 | 19075 | `2025–26 European Aquatics Women's Champions League quarterfinals` | 217 | core |

### Path 6
- Score: `47.4356`
- Local path: `[(0, 24780), (1, 120704), (2, 51827), (3, 47767), (4, 147622)]`
- Why accepted: each click step has direct title support=["alias `EPL` expands to ['league', 'premier']", "shared words ['league']", "shared words ['champions', 'league', 'uefa']", "shared words ['futsal']"]; recurring theme words=['league']

| layer | local_id | title | strength | role |
|---:|---:|---|---:|---|
| 0 | 24780 | `EPL` | 2125 | core |
| 1 | 120704 | `Premier League` | 861726 | core |
| 2 | 51827 | `2025–26 UEFA Champions League` | 814078 | core |
| 3 | 47767 | `2025–26 UEFA Futsal Champions League` | 7431 | core |
| 4 | 147622 | `Luxol St Andrews Futsal Club` | 35 | core |

### Path 7
- Score: `47.0913`
- Local path: `[(0, 24780), (1, 120704), (2, 51634), (3, 47772), (4, 22164)]`
- Why accepted: each click step has direct title support=["alias `EPL` expands to ['league', 'premier']", "shared words ['league', 'premier']", "shared words ['league']", "shared words ['youth']"]; recurring theme words=['league']

| layer | local_id | title | strength | role |
|---:|---:|---|---:|---|
| 0 | 24780 | `EPL` | 2125 | core |
| 1 | 120704 | `Premier League` | 861726 | core |
| 2 | 51634 | `2025–26 Premier League` | 1117704 | core |
| 3 | 47772 | `2025–26 UEFA Youth League` | 10623 | core |
| 4 | 22164 | `AZ Youth Academy` | 12 | core |

### Path 8
- Score: `47.0709`
- Local path: `[(0, 24780), (1, 120704), (2, 51827), (3, 47767), (4, 131158)]`
- Why accepted: each click step has direct title support=["alias `EPL` expands to ['league', 'premier']", "shared words ['league']", "shared words ['champions', 'league', 'uefa']", "shared words ['futsal']"]; recurring theme words=['league']

| layer | local_id | title | strength | role |
|---:|---:|---|---:|---|
| 0 | 24780 | `EPL` | 2125 | core |
| 1 | 120704 | `Premier League` | 861726 | core |
| 2 | 51827 | `2025–26 UEFA Champions League` | 814078 | core |
| 3 | 47767 | `2025–26 UEFA Futsal Champions League` | 7431 | core |
| 4 | 131158 | `Kyiv Futsal` | 24 | core |

### Path 9
- Score: `46.9763`
- Local path: `[(0, 24780), (1, 120704), (2, 51835), (3, 47767), (4, 188305)]`
- Why accepted: each click step has direct title support=["alias `EPL` expands to ['league', 'premier']", "shared words ['league']", "shared words ['league', 'uefa']", "shared words ['futsal']"]; recurring theme words=['league']

| layer | local_id | title | strength | role |
|---:|---:|---|---:|---|
| 0 | 24780 | `EPL` | 2125 | core |
| 1 | 120704 | `Premier League` | 861726 | core |
| 2 | 51835 | `2025–26 UEFA Europa League` | 363008 | core |
| 3 | 47767 | `2025–26 UEFA Futsal Champions League` | 7431 | core |
| 4 | 188305 | `RSC Anderlecht Futsal` | 50 | core |

### Path 10
- Score: `46.0645`
- Local path: `[(0, 24780), (1, 120704), (2, 51827), (3, 47833), (4, 19172)]`
- Why accepted: each click step has direct title support=["alias `EPL` expands to ['league', 'premier']", "shared words ['league']", "shared words ['league']", "shared words ['european', 'league', 'women']"]; recurring theme words=['league']

| layer | local_id | title | strength | role |
|---:|---:|---|---:|---|
| 0 | 24780 | `EPL` | 2125 | core |
| 1 | 120704 | `Premier League` | 861726 | core |
| 2 | 51827 | `2025–26 UEFA Champions League` | 814078 | core |
| 3 | 47833 | `2025–26 Women's EHF European League` | 2611 | core |
| 4 | 19172 | `2025–26 Women's EHF European League group stage` | 25 | core |

### Path 11
- Score: `45.8021`
- Local path: `[(0, 24780), (1, 120704), (2, 51827), (3, 47833), (4, 19173)]`
- Why accepted: each click step has direct title support=["alias `EPL` expands to ['league', 'premier']", "shared words ['league']", "shared words ['league']", "shared words ['european', 'league', 'women']"]; recurring theme words=['league']

| layer | local_id | title | strength | role |
|---:|---:|---|---:|---|
| 0 | 24780 | `EPL` | 2125 | core |
| 1 | 120704 | `Premier League` | 861726 | core |
| 2 | 51827 | `2025–26 UEFA Champions League` | 814078 | core |
| 3 | 47833 | `2025–26 Women's EHF European League` | 2611 | core |
| 4 | 19173 | `2025–26 Women's EHF European League qualification round` | 19 | core |

### Path 12
- Score: `44.8591`
- Local path: `[(0, 24780), (1, 120704), (2, 51827), (3, 47334), (4, 19074)]`
- Why accepted: each click step has direct title support=["alias `EPL` expands to ['league', 'premier']", "shared words ['league']", "shared words ['champions', 'league']", "shared words ['aquatics', 'champions', 'european', 'league', 'women']"]; recurring theme words=['champions', 'league']

| layer | local_id | title | strength | role |
|---:|---:|---|---:|---|
| 0 | 24780 | `EPL` | 2125 | core |
| 1 | 120704 | `Premier League` | 861726 | core |
| 2 | 51827 | `2025–26 UEFA Champions League` | 814078 | core |
| 3 | 47334 | `2025–26 European Aquatics Women's Champions League` | 1564 | core |
| 4 | 19074 | `2025–26 European Aquatics Women's Champions League group stage` | 12 | core |

## Edges
- `(0, 24780, 120704)`
- `(0, 26935, 155833)`
- `(0, 26945, 155822)`
- `(1, 120704, 51634)`
- `(1, 120704, 51827)`
- `(1, 120704, 51835)`
- `(1, 155822, 51827)`
- `(1, 155833, 51835)`
- `(2, 51634, 47772)`
- `(2, 51827, 47334)`
- `(2, 51827, 47767)`
- `(2, 51827, 47772)`
- `(2, 51827, 47833)`
- `(2, 51835, 47767)`
- `(3, 47334, 19074)`
- `(3, 47334, 19075)`
- `(3, 47767, 131158)`
- `(3, 47767, 147622)`
- `(3, 47767, 188305)`
- `(3, 47772, 19164)`
- `(3, 47772, 19165)`
- `(3, 47772, 22164)`
- `(3, 47833, 19172)`
- `(3, 47833, 19173)`

## Connected Subgraph Nodes

| layer | local_id | title | strength | role |
|---:|---:|---|---:|---|
| 0 | 24780 | `EPL` | 2125 | core |
| 0 | 26935 | `Europa Cup` | 155 | core |
| 0 | 26945 | `European Champions Cup` | 75 | core |
| 1 | 120704 | `Premier League` | 861726 | core |
| 1 | 155822 | `UEFA Champions League` | 848441 | core |
| 1 | 155833 | `UEFA Europa League` | 371870 | core |
| 2 | 51634 | `2025–26 Premier League` | 1117704 | core |
| 2 | 51827 | `2025–26 UEFA Champions League` | 814078 | core |
| 2 | 51835 | `2025–26 UEFA Europa League` | 363008 | core |
| 3 | 47334 | `2025–26 European Aquatics Women's Champions League` | 1564 | core |
| 3 | 47767 | `2025–26 UEFA Futsal Champions League` | 7431 | core |
| 3 | 47772 | `2025–26 UEFA Youth League` | 10623 | core |
| 3 | 47833 | `2025–26 Women's EHF European League` | 2611 | core |
| 4 | 19074 | `2025–26 European Aquatics Women's Champions League group stage` | 12 | core |
| 4 | 19075 | `2025–26 European Aquatics Women's Champions League quarterfinals` | 217 | core |
| 4 | 19164 | `2025–26 UEFA Youth League Domestic Champions Path` | 219 | core |
| 4 | 19165 | `2025–26 UEFA Youth League league phase` | 194 | core |
| 4 | 19172 | `2025–26 Women's EHF European League group stage` | 25 | core |
| 4 | 19173 | `2025–26 Women's EHF European League qualification round` | 19 | core |
| 4 | 22164 | `AZ Youth Academy` | 12 | core |
| 4 | 131158 | `Kyiv Futsal` | 24 | core |
| 4 | 147622 | `Luxol St Andrews Futsal Club` | 35 | core |
| 4 | 188305 | `RSC Anderlecht Futsal` | 50 | core |

## Augmenting connected edges
- added `(1, 155822)` via edge `(1, 155822, 51827)` anchored at `(2, 51827)`: shared words ['champions', 'league', 'uefa']
- added `(1, 155833)` via edge `(1, 155833, 51835)` anchored at `(2, 51835)`: shared words ['europa', 'league', 'uefa']
- added `(0, 26935)` via edge `(0, 26935, 155833)` anchored at `(1, 155833)`: shared words ['europa']
- added `(0, 26945)` via edge `(0, 26945, 155822)` anchored at `(1, 155822)`: shared words ['champions']

## Rejected examples
- score `58.0759`, path `[(0, 54068), (1, 94777), (2, 326795), (3, 244592), (4, 114880)]`: generic/list/disambiguation page in path: ['Main page (disambiguation)']; titles=`Main page (disambiguation) -> Main Page -> Deaths in 2026 -> Deaths in April 2026 -> Jade Kops`
- score `57.7216`, path `[(0, 54068), (1, 94777), (2, 326795), (3, 98091), (4, 166144)]`: generic/list/disambiguation page in path: ['Main page (disambiguation)']; titles=`Main page (disambiguation) -> Main Page -> Deaths in 2026 -> Anik Dutta -> Narendra Chandra Dutta`
- score `57.0009`, path `[(0, 53357), (1, 100031), (2, 53618), (3, 244592), (4, 114880)]`: weak title coherence: edge support=[(False, 'no direct title support'), (False, 'no direct title support'), (False, 'no direct title support'), (False, 'no direct title support')], recurring theme=[]; titles=`MJ -> Michael Jackson -> 2026 in film -> Deaths in April 2026 -> Jade Kops`
- score `56.9898`, path `[(0, 54068), (1, 94777), (2, 326795), (3, 244592), (4, 56848)]`: generic/list/disambiguation page in path: ['Main page (disambiguation)']; titles=`Main page (disambiguation) -> Main Page -> Deaths in 2026 -> Deaths in April 2026 -> Chantal Nobel`
- score `56.8763`, path `[(0, 54068), (1, 94777), (2, 326795), (3, 244592), (4, 120298)]`: generic/list/disambiguation page in path: ['Main page (disambiguation)']; titles=`Main page (disambiguation) -> Main Page -> Deaths in 2026 -> Deaths in April 2026 -> John F. Boyle Jr.`
- score `56.5858`, path `[(0, 54068), (1, 94777), (2, 326795), (3, 244592), (4, 27731)]`: generic/list/disambiguation page in path: ['Main page (disambiguation)']; titles=`Main page (disambiguation) -> Main Page -> Deaths in 2026 -> Deaths in April 2026 -> Aleksander Papiewski`
- score `56.4278`, path `[(0, 11266), (1, 100031), (2, 53618), (3, 244592), (4, 114880)]`: weak title coherence: edge support=[(False, 'no direct title support'), (False, 'no direct title support'), (False, 'no direct title support'), (False, 'no direct title support')], recurring theme=[]; titles=`Bigi -> Michael Jackson -> 2026 in film -> Deaths in April 2026 -> Jade Kops`
- score `56.3813`, path `[(0, 54068), (1, 94777), (2, 326795), (3, 244592), (4, 54347)]`: generic/list/disambiguation page in path: ['Main page (disambiguation)']; titles=`Main page (disambiguation) -> Main Page -> Deaths in 2026 -> Deaths in April 2026 -> Carla van Zon`
- score `56.2570`, path `[(0, 54068), (1, 94777), (2, 326795), (3, 244592), (4, 41083)]`: generic/list/disambiguation page in path: ['Main page (disambiguation)']; titles=`Main page (disambiguation) -> Main Page -> Deaths in 2026 -> Deaths in April 2026 -> Barbara Viera`
- score `56.2228`, path `[(0, 54068), (1, 94777), (2, 326795), (3, 244592), (4, 169501)]`: generic/list/disambiguation page in path: ['Main page (disambiguation)']; titles=`Main page (disambiguation) -> Main Page -> Deaths in 2026 -> Deaths in April 2026 -> Nicole Hollander`
- score `56.1810`, path `[(0, 54068), (1, 94777), (2, 326795), (3, 244592), (4, 117156)]`: generic/list/disambiguation page in path: ['Main page (disambiguation)']; titles=`Main page (disambiguation) -> Main Page -> Deaths in 2026 -> Deaths in April 2026 -> Jean-Bernard Pommier`
- score `56.1593`, path `[(0, 56966), (1, 100031), (2, 53618), (3, 244592), (4, 114880)]`: weak title coherence: edge support=[(True, "shared words ['jackson', 'michael']"), (False, 'no direct title support'), (False, 'no direct title support'), (False, 'no direct title support')], recurring theme=[]; titles=`Michael Jackson's Boys -> Michael Jackson -> 2026 in film -> Deaths in April 2026 -> Jade Kops`
- score `56.1551`, path `[(0, 54068), (1, 94777), (2, 326795), (3, 144487), (4, 59091)]`: generic/list/disambiguation page in path: ['Main page (disambiguation)']; titles=`Main page (disambiguation) -> Main Page -> Deaths in 2026 -> Beverly Afaglo -> Choirmaster (musician)`
- score `56.0417`, path `[(0, 2193), (1, 3590), (2, 326795), (3, 244592), (4, 114880)]`: weak title coherence: edge support=[(False, 'no direct title support'), (False, 'no direct title support'), (True, "shared words ['deaths']"), (False, 'no direct title support')], recurring theme=[]; titles=`2026 in Utah -> 2026 -> Deaths in 2026 -> Deaths in April 2026 -> Jade Kops`
- score `55.9149`, path `[(0, 53357), (1, 100031), (2, 53618), (3, 244592), (4, 56848)]`: weak title coherence: edge support=[(False, 'no direct title support'), (False, 'no direct title support'), (False, 'no direct title support'), (False, 'no direct title support')], recurring theme=[]; titles=`MJ -> Michael Jackson -> 2026 in film -> Deaths in April 2026 -> Chantal Nobel`
- score `55.8623`, path `[(0, 54068), (1, 94777), (2, 326795), (3, 244592), (4, 129489)]`: generic/list/disambiguation page in path: ['Main page (disambiguation)']; titles=`Main page (disambiguation) -> Main Page -> Deaths in 2026 -> Deaths in April 2026 -> Kiyoshi Kitagawa`
- score `55.8014`, path `[(0, 53357), (1, 100031), (2, 53618), (3, 244592), (4, 120298)]`: weak title coherence: edge support=[(False, 'no direct title support'), (False, 'no direct title support'), (False, 'no direct title support'), (False, 'no direct title support')], recurring theme=[]; titles=`MJ -> Michael Jackson -> 2026 in film -> Deaths in April 2026 -> John F. Boyle Jr.`
- score `55.7089`, path `[(0, 54068), (1, 94777), (2, 326795), (3, 244592), (4, 169634)]`: generic/list/disambiguation page in path: ['Main page (disambiguation)']; titles=`Main page (disambiguation) -> Main Page -> Deaths in 2026 -> Deaths in April 2026 -> Nigel Dunnett`
- score `55.7068`, path `[(0, 54068), (1, 94777), (2, 326795), (3, 244915), (4, 166470)]`: generic/list/disambiguation page in path: ['Main page (disambiguation)']; titles=`Main page (disambiguation) -> Main Page -> Deaths in 2026 -> Deaths in March 2026 -> Nathan Farb`
- score `55.6884`, path `[(0, 2193), (1, 3590), (2, 396541), (3, 890813), (4, 134767)]`: weak title coherence: edge support=[(False, 'no direct title support'), (False, 'no direct title support'), (False, 'no direct title support'), (False, 'no direct title support')], recurring theme=[]; titles=`2026 in Utah -> 2026 -> Eurovision Song Contest 2026 -> Vanilla Ninja -> Lenna Kuurmaa`
- score `55.6875`, path `[(0, 2193), (1, 3590), (2, 326795), (3, 98091), (4, 166144)]`: weak title coherence: edge support=[(False, 'no direct title support'), (False, 'no direct title support'), (False, 'no direct title support'), (True, "shared words ['dutta']")], recurring theme=[]; titles=`2026 in Utah -> 2026 -> Deaths in 2026 -> Anik Dutta -> Narendra Chandra Dutta`
- score `55.5131`, path `[(0, 54068), (1, 94777), (2, 326795), (3, 244592), (4, 154505)]`: generic/list/disambiguation page in path: ['Main page (disambiguation)']; titles=`Main page (disambiguation) -> Main Page -> Deaths in 2026 -> Deaths in April 2026 -> Matt Davidson (ice hockey)`
- score `55.5109`, path `[(0, 53357), (1, 100031), (2, 53618), (3, 244592), (4, 27731)]`: weak title coherence: edge support=[(False, 'no direct title support'), (False, 'no direct title support'), (False, 'no direct title support'), (False, 'no direct title support')], recurring theme=[]; titles=`MJ -> Michael Jackson -> 2026 in film -> Deaths in April 2026 -> Aleksander Papiewski`
- score `55.4663`, path `[(0, 54068), (1, 94777), (2, 326795), (3, 244592), (4, 194858)]`: generic/list/disambiguation page in path: ['Main page (disambiguation)']; titles=`Main page (disambiguation) -> Main Page -> Deaths in 2026 -> Deaths in April 2026 -> Robin Vanden-Bempde-Johnstone, 5th Baron Derwent`
- score `55.4286`, path `[(0, 54068), (1, 94777), (2, 326795), (3, 244592), (4, 118046)]`: generic/list/disambiguation page in path: ['Main page (disambiguation)']; titles=`Main page (disambiguation) -> Main Page -> Deaths in 2026 -> Deaths in April 2026 -> Jerry.K`
- score `55.3559`, path `[(0, 54068), (1, 94777), (2, 326795), (3, 244592), (4, 116179)]`: generic/list/disambiguation page in path: ['Main page (disambiguation)']; titles=`Main page (disambiguation) -> Main Page -> Deaths in 2026 -> Deaths in April 2026 -> Jan Williams (actress)`
- score `55.3436`, path `[(0, 54068), (1, 94777), (2, 326795), (3, 244592), (4, 190568)]`: generic/list/disambiguation page in path: ['Main page (disambiguation)']; titles=`Main page (disambiguation) -> Main Page -> Deaths in 2026 -> Deaths in April 2026 -> Raza Kazim`
- score `55.3418`, path `[(0, 11266), (1, 100031), (2, 53618), (3, 244592), (4, 56848)]`: weak title coherence: edge support=[(False, 'no direct title support'), (False, 'no direct title support'), (False, 'no direct title support'), (False, 'no direct title support')], recurring theme=[]; titles=`Bigi -> Michael Jackson -> 2026 in film -> Deaths in April 2026 -> Chantal Nobel`
- score `55.3273`, path `[(0, 54068), (1, 94777), (2, 326795), (3, 254719), (4, 129341)]`: generic/list/disambiguation page in path: ['Main page (disambiguation)']; titles=`Main page (disambiguation) -> Main Page -> Deaths in 2026 -> Dileep Raj -> Kismath (2018 film)`
- score `55.3064`, path `[(0, 53357), (1, 100031), (2, 53618), (3, 244592), (4, 54347)]`: weak title coherence: edge support=[(False, 'no direct title support'), (False, 'no direct title support'), (False, 'no direct title support'), (False, 'no direct title support')], recurring theme=[]; titles=`MJ -> Michael Jackson -> 2026 in film -> Deaths in April 2026 -> Carla van Zon`
- score `55.2865`, path `[(0, 54068), (1, 94777), (2, 326795), (3, 254719), (4, 167558)]`: generic/list/disambiguation page in path: ['Main page (disambiguation)']; titles=`Main page (disambiguation) -> Main Page -> Deaths in 2026 -> Dileep Raj -> Neene Neene`
- score `55.2642`, path `[(0, 54068), (1, 94777), (2, 326795), (3, 244592), (4, 113715)]`: generic/list/disambiguation page in path: ['Main page (disambiguation)']; titles=`Main page (disambiguation) -> Main Page -> Deaths in 2026 -> Deaths in April 2026 -> Ittai Gradel`
- score `55.2282`, path `[(0, 11266), (1, 100031), (2, 53618), (3, 244592), (4, 120298)]`: weak title coherence: edge support=[(False, 'no direct title support'), (False, 'no direct title support'), (False, 'no direct title support'), (False, 'no direct title support')], recurring theme=[]; titles=`Bigi -> Michael Jackson -> 2026 in film -> Deaths in April 2026 -> John F. Boyle Jr.`
- score `55.2144`, path `[(0, 54068), (1, 94777), (2, 326795), (3, 432275), (4, 50157)]`: generic/list/disambiguation page in path: ['Main page (disambiguation)']; titles=`Main page (disambiguation) -> Main Page -> Deaths in 2026 -> Joe Senser -> Brittani Senser`
- score `55.1837`, path `[(0, 54068), (1, 94777), (2, 326795), (3, 244592), (4, 192667)]`: generic/list/disambiguation page in path: ['Main page (disambiguation)']; titles=`Main page (disambiguation) -> Main Page -> Deaths in 2026 -> Deaths in April 2026 -> Ricardo Ortiz`
- score `55.1820`, path `[(0, 53357), (1, 100031), (2, 53618), (3, 244592), (4, 41083)]`: weak title coherence: edge support=[(False, 'no direct title support'), (False, 'no direct title support'), (False, 'no direct title support'), (False, 'no direct title support')], recurring theme=[]; titles=`MJ -> Michael Jackson -> 2026 in film -> Deaths in April 2026 -> Barbara Viera`
- score `55.1573`, path `[(0, 54068), (1, 94777), (2, 326795), (3, 746157), (4, 80895)]`: generic/list/disambiguation page in path: ['Main page (disambiguation)']; titles=`Main page (disambiguation) -> Main Page -> Deaths in 2026 -> Santhosh K. Nayar -> Enathu`
- score `55.1544`, path `[(0, 54068), (1, 94777), (2, 326795), (3, 244592), (4, 180976)]`: generic/list/disambiguation page in path: ['Main page (disambiguation)']; titles=`Main page (disambiguation) -> Main Page -> Deaths in 2026 -> Deaths in April 2026 -> Peter Aldington`
- score `55.1479`, path `[(0, 53357), (1, 100031), (2, 53618), (3, 244592), (4, 169501)]`: weak title coherence: edge support=[(False, 'no direct title support'), (False, 'no direct title support'), (False, 'no direct title support'), (False, 'no direct title support')], recurring theme=[]; titles=`MJ -> Michael Jackson -> 2026 in film -> Deaths in April 2026 -> Nicole Hollander`
- score `55.1061`, path `[(0, 53357), (1, 100031), (2, 53618), (3, 244592), (4, 117156)]`: weak title coherence: edge support=[(False, 'no direct title support'), (False, 'no direct title support'), (False, 'no direct title support'), (False, 'no direct title support')], recurring theme=[]; titles=`MJ -> Michael Jackson -> 2026 in film -> Deaths in April 2026 -> Jean-Bernard Pommier`