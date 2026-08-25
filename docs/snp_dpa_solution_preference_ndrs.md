# SNP vs DPA solution preference in NDRS

This note explains what the two methods prefer, based on the current code, and
how to measure the preference in the global-density experiment.

Only NDRS is considered.

- SNP executable: `greedyPeelingNDRSParallel.exe`
- DPA executable: `greedySinglePathsNDRSParallel.exe`

## Code paths

DPA uses:

```text
src/mains/greedySinglePathsNDRSParallel.cpp
  -> Algorithms::greedySinglePathsBiParallel
  -> greedyDynPaths2dirParallel
  -> src/greedyWithDynPathsParallel.cpp
```

SNP uses:

```text
src/mains/greedyPeelingNDRSParallel.cpp
  -> Algorithms::coneInitializedGreedyPeelingNDRSParallel
  -> selectBestConeParallel + peelActiveSetParallel
  -> src/coneInitializedGreedyPeelingParallel.cpp
```

## DPA preference

DPA is path-centered. In each iteration, it computes the best full-layer path
using dynamic programming and then greedily adds that path to the current
solution only if the global ratio improves.

For NDRS, the candidate score is effectively:

```text
(current solution weight + candidate path weight)
/
(current solution shadow/neighborhood size + candidate path shadow/neighborhood cost)
```

The selected object in each iteration is still a path: one node per layer. After
adding a path, DPA sets those node weights to zero and removes already-paid
neighbor contributions from future iterations.

So DPA prefers solutions with:

- few selected nodes;
- one or a few high-weight paths;
- low NDRS shadow cost around those paths;
- compact structures where each added path improves the ratio immediately.

DPA is therefore conservative: if a larger subgraph is only beneficial after
many nodes are taken together, DPA may stop early because each individual path
does not improve the ratio enough.

## SNP preference

SNP is subgraph-centered. It first maps the multipartite graph into a greedy
graph, then for NDRS:

1. For each first-layer root, build the forward cone reachable from that root.
2. Pick the cone with the best active-weight / NDRS-shadow-size score.
3. Run peeling: repeatedly remove the shadow node with the smallest supported
   active weight, prune nodes that no longer connect first-to-last layer, and
   keep the best ratio encountered.

For NDRS, the shadow set is:

```text
active nodes
+ predecessors of active nodes
+ successors of active nodes
```

So SNP prefers solutions with:

- a larger reachable active subgraph;
- enough total weight to pay for the NDRS shadow;
- shared neighbors, because shared shadow cost can be amortized;
- structures where peeling can remove weak boundary/noise nodes and keep a dense
  connected core.

SNP is therefore more willing than DPA to select a wider subgraph if the larger
active set improves weight divided by shadow size.

## Expected behavior under global-density sweep

The corrected experiment varies the whole graph structure:

```text
100,000 nodes fixed
total graph edges varied from 1M to 8M
fixed planted signal
```

As global edge density increases:

- DPA may suffer because each path accumulates more NDRS neighbors; its selected
  solution should stay path-like, with small picked node count.
- SNP may benefit if extra edges create shared reachable structure around the
  high-weight planted region; its selected solution should be wider and have a
  higher picked/shadow ratio.
- If global noise becomes too dense, SNP can also be penalized because the NDRS
  shadow grows; this is why the experiment should inspect solution shape, not
  only objective value.

## Metrics to compare

The benchmark writes raw algorithm outputs. The solution-shape script computes:

```bash
python3 scripts/analyze_global_density_solutions.py \
  results/syn_global_density_ndrs_snp_dpa/summary.csv \
  --out results/syn_global_density_ndrs_snp_dpa/solution_shape.csv
```

Important columns:

- `picked_nodes`: how many nodes the algorithm selected.
- `shadow_nodes`: NDRS denominator recomputed from picked nodes.
- `picked_shadow_ratio`: selected nodes divided by NDRS shadow size.
- `internal_edges`: edges inside the selected solution.
- `picked_internal_density`: density among selected nodes across adjacent layers.
- `planted_fraction`: fraction of selected nodes inside the fixed planted region.
- `picked_by_layer`: selected node count per layer.

These metrics should show the solution preference directly:

- DPA: small `picked_nodes`, roughly path-like `picked_by_layer`, high
  `planted_fraction` if it follows the planted backbone.
- SNP: larger `picked_nodes`, larger `internal_edges`, and potentially better
  `picked_shadow_ratio` when global structure supports a wider subgraph.
