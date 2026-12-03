# Synthetic scalability inputs

This suite generates independent synthetic layered graphs. It never reads real
dataset edges, nodes, or weights, and never selects graphs using solver outcomes.
The Wikipedia input has 11,681,751 layer-nodes; the user-selected maximum test
size is 10,000,000 (the same order of magnitude, not an exact match). These are
layer-nodes, not deduplicated real-world entity identities. The earlier
12,000,000-node smoke-test file is retained as a historical validation artifact,
not a member of the current grid.

## Five levels per dimension

| Dimension | Five values | Other parameters |
| --- | --- | --- |
| Total nodes | 1M; 2.5M; 5M; 7.5M; 10M | m=6n, L=4, p=16 |
| Total edges | 8M; 16M; 32M; 64M; 80M | n=10M, L=4, p=16 |
| Layers | 2; 3; 4; 6; 8 | n=10M, m=60M, p=16 |
| Threads | 1; 2; 4; 8; 16 | n=1M/5M/10M, m=6n, L=4 |

This is one-factor-at-a-time, not a Cartesian product. One seed
per graph configuration gives 14 unique graphs; shared baseline points and all
thread levels reuse the exact same files. Use the same parallel executable for
all thread counts. The five methods are MILP, DPA, SNP, SLP, CGP. No algorithm jobs
are submitted by these scripts. A 12-hour solve limit is still appropriate; a
small synthetic graph does not guarantee MILP will finish.

## Model and guarantees

- Balanced layers (sizes differ by at most one), edges only between adjacent layers.
- Explicit exact total edge count m (`--edges`), divided nearly evenly across layer pairs.
  The legacy degree CLI is still supported without that flag; degree is not an experiment dimension.
- A coverage backbone connects every node to the previous/next layer where present.
  Therefore every node lies on a complete first-to-last-layer path. This is an
  explicit model choice, stronger than merely requiring one feasible path.
- Random node-label permutations hide the deterministic backbone ordering.
- Extra edges are sampled without replacement per source row, excluding backbone
  edges. Source-row edge budgets are nearly equal, with seeded cyclic remainder
  assignment. This is NOT uniform G(n,m), a power-law generator, or an exact
  replacement for the old Bernoulli two-community model.
- Independent integer weights are sampled uniformly from [1,1024]. The legacy
  default weight function [0,1024] remains unchanged; this suite uses positive
  weights to avoid zero-only feasible paths.
- No solver-based screening. Size levels are not nested graphs. The common seed
  2026101400 is used once per configuration; this is not three independent realizations.
- Invalid/infeasible edge budgets are rejected; no silent clamping or hidden repair.
- The current solver readers use signed 32-bit counts; the CLI rejects larger N/m.
- Output uses the established legacy benchmark format: -1 sentinel, L, one
  layer size per line, m, one weight per line, then one (layer,u,v) triple per line.
  The actual generation seed is preserved in JSON metadata, not the first line.
- Existing output files are never intentionally overwritten. Incomplete writes
  remain as `.partial`, and the final path appears only after successful close.

Expected generation time is O(n+m), excluding filesystem throughput. Memory is
O(n+maximum row degree), mostly 32-bit label permutations, rather than O(m) edge
objects or O(n^2) candidate edges. The generator itself is sequential; thread
levels refer to the algorithms being benchmarked, not graph generation.

## Build and use

```bash
make build/bin/generate_scalability_graph build/bin/validate_streamed_graph
python scripts/test_scalability_generation.py
g++ -std=c++17 -O2 scripts/test_sparse_generation.cpp src/graphGeneration.cpp src/mpSetGraph.cpp -o build/bin/test_sparse_generation
build/bin/test_sparse_generation

# Print the plan without creating graphs.
python scripts/scalability_grid.py

# Write a plan only to a NEW directory.
python scripts/scalability_grid.py --output /path/to/new-plan-directory

# Generate all 14 graphs once to a NEW directory; takes storage and time.
python scripts/scalability_grid.py --generate --output /path/to/new-graph-directory

# Generate just one graph: N L m seed output weight_max --edges.
build/bin/generate_scalability_graph 10000000 4 60000000 2026101400 /path/to/new-large-graph.txt 1024 --edges
build/bin/validate_streamed_graph /path/to/new-large-graph.txt
```

`--generate` independently validates each graph and saves the validation, SHA-256,
and actual counts alongside the plan. The independent validator checks counts,
weights, endpoints, duplicates, and full-path coverage by scanning the whole file.
For reproducibility archive the generator sources, binary, and compiler/runtime
version too: C++ distribution/shuffle implementations may differ by standard library.
The batch runner archives these under `repro/`. The current output batch is
`/mnt/cpfs_A100/ling/DRS_ling/datasets_preprocessed/scalability_large_single_20261014`.
That original packed-format batch is retained unchanged for active-run provenance.
Legacy-compatible copies are stored under
`/mnt/cpfs_A100/ling/DRS_ling/datasets_preprocessed/scalability_large_single_20261015_legacy`;
`convert_scalability_format.py` changes only the sentinel and whitespace, never
the graph topology or weights. Active experiment manifests are not automatically
retargeted by conversion. The result validator is unchanged.

## Existing API improvements and compatibility

`generateEdges` and `generateEdgesRatio` in `src/graphGeneration.cpp` now use Floyd
sampling of 64-bit edge ranks. They preserve uniform edge-subset sampling without
materializing the full Cartesian product. Expected sampling memory is O(m) and
time O(m log L), including mapping ranks to layers. Seeds do NOT reproduce old
files because RNG consumption has changed. Previously generated files are untouched.

The old in-memory `MultipartiteSetGraph` still stores edges in `std::set`, so use
the standalone streaming entry point for million-node experiments. The legacy
two-community Bernoulli generators still enumerate node pairs; they are NOT used
by this suite. `totalEdgeVector` is retained for compatibility/small reference tests,
but no longer called by the fixed-edge sampling paths.
