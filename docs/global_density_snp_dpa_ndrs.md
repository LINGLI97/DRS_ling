# NDRS global-density sweep: SNP vs DPA

This is the corrected density experiment where the structure of the whole graph
changes. The planted signal is fixed; the sweep variable is the total number of
edges in the full layered graph.

Only NDRS is considered.

- SNP executable: `greedyPeelingNDRSParallel.exe`
- DPA executable: `greedySinglePathsNDRSParallel.exe`

## Graph construction

Each graph has 4 layers and 25,000 nodes per layer:

```text
total nodes = 4 * 25,000 = 100,000
```

Edges are only between adjacent layers:

```text
Layer 0 -> Layer 1 -> Layer 2 -> Layer 3
```

The maximum possible number of inter-layer edges is:

```text
(layers - 1) * layer_size * layer_size
= 3 * 25,000 * 25,000
= 1,875,000,000
```

The global graph density is:

```text
graph_density = total_edges / 1,875,000,000
```

This is different from the previous planted-block density. Here, when density
changes, the whole graph has more or fewer edges.

## Fixed planted signal

The planted signal is kept fixed across all graphs so the experiment isolates
the effect of global graph structure. Each layer has 300 high-weight planted
nodes. Between each adjacent pair of layers, the planted 300-by-300 block has
fixed density 0.12, and the one-to-one backbone edges are always present.

The fixed planted signal keeps DPA meaningful, while the global background
connectivity changes around it.

## Generated inputs

Current generated inputs:

| Graph | Nodes | Edges | Global density | Avg inter-layer degree |
| --- | ---: | ---: | ---: | ---: |
| `global_edges_001000000.txt` | 100,000 | 1,000,000 | 0.000533333 | 13.333 |
| `global_edges_002000000.txt` | 100,000 | 2,000,000 | 0.001066667 | 26.667 |
| `global_edges_003000000.txt` | 100,000 | 3,000,000 | 0.001600000 | 40.000 |
| `global_edges_004000000.txt` | 100,000 | 4,000,000 | 0.002133333 | 53.333 |
| `global_edges_006000000.txt` | 100,000 | 6,000,000 | 0.003200000 | 80.000 |
| `global_edges_008000000.txt` | 100,000 | 8,000,000 | 0.004266667 | 106.667 |

## Reproduce

Generate the synthetic inputs:

```bash
python3 scripts/generate_global_density_sweep.py
```

Run the benchmark on the cluster with `interruptible_cpu`:

```bash
sbatch jobs/syn/benchmark_global_density_ndrs_snp_dpa.sbatch
```

Generate the plot after the benchmark finishes:

```bash
python3 scripts/plot_global_density_snp_dpa.py \
  results/syn_global_density_ndrs_snp_dpa/summary.csv \
  --out results/syn_global_density_ndrs_snp_dpa/global_density_snp_dpa.pdf
```
