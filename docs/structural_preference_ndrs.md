# NDRS structural-preference datasets

This experiment is designed to compare DPA, SNP, SLP, and CGP on medium-sized
synthetic graphs without embedding a target solution.

The data generator does not plant a path, a dense block, or any preselected
solution nodes. It changes only the original graph structure and the node-weight
distribution.

## Goal

The expected qualitative behavior is:

- DPA is path-centered and should prefer thin, high-weight solutions when the
  graph is sparse and weights are heavy-tailed.
- SNP is subgraph-centered and should prefer wider solutions when graph
  structure naturally supports larger reachable regions with shared shadow cost.
- SLP and CGP are included as additional NDRS baselines.

## Generated Graphs

All current graphs have:

```text
layers = 4
nodes per layer = 5000
total nodes = 20000
```

The six datasets vary graph density, global structure, and weight distribution:

| Dataset | Model | Edges | Avg inter-layer degree | Weight distribution |
| --- | --- | ---: | ---: | --- |
| `sparse_heavytail.txt` | Erdos-Renyi | 200,000 | 13.333 | lognormal sigma=2.0 |
| `medium_midtail.txt` | Erdos-Renyi | 500,000 | 33.333 | lognormal sigma=1.0 |
| `dense_smooth.txt` | Erdos-Renyi | 1,000,000 | 66.667 | lognormal sigma=0.35 |
| `community_sparse_heavytail.txt` | community-biased | 200,000 | 13.333 | lognormal sigma=2.0 |
| `community_medium_midtail.txt` | community-biased | 500,000 | 33.333 | lognormal sigma=1.0 |
| `community_dense_smooth.txt` | community-biased | 1,000,000 | 66.667 | lognormal sigma=0.35 |

The community-biased graphs still do not embed a solution. They only make the
whole graph clustered by sampling most cross-layer edges within matching
communities.

## Files

Generator:

```bash
python3 scripts/generate_structural_preference_sweep.py
```

Datasets:

```text
datasets/syn/structuralPreference/
```

Benchmark:

```bash
sbatch jobs/syn/benchmark_structural_preference_ndrs_snp_dpa.sbatch
```

Methods run:

```text
SLP: SLPNDRS.exe
DPA: greedySinglePathsNDRSParallel.exe
SNP: greedyPeelingNDRSParallel.exe
CGP: CGPNDRSParallel.exe
```

Solution-shape analysis:

```bash
python3 scripts/analyze_solution_shape.py \
  results/syn_structural_preference_ndrs_snp_dpa/summary.csv \
  --out results/syn_structural_preference_ndrs_snp_dpa/solution_shape.csv
```

Important shape metrics:

- `picked_nodes`
- `shadow_nodes`
- `picked_shadow_ratio`
- `avg_weight`
- `top10_weight_share`
- `internal_edges`
- `picked_internal_density`
- `picked_by_layer`

These metrics are needed because the purpose is not only to compare objective
values, but also to show which type of solution each method prefers.
