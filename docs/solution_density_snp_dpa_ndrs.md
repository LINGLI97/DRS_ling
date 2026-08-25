# NDRS solution-density sweep: SNP vs DPA

This experiment varies the density of a planted feasible solution while keeping
the graph size, planted node weights, and background noise fixed.

Only NDRS is considered.

- SNP executable: `greedyPeelingNDRSParallel.exe`
- DPA executable: `greedySinglePathsNDRSParallel.exe`

The generated graph has 4 layers and 25,000 nodes per layer, so every graph has
100,000 nodes. The generator samples 1,000,000 background edges and then adds
the planted edges, so every generated graph has at least 1,000,000 edges.

The planted solution uses 300 high-weight nodes in each layer. A high-weight
one-to-one backbone edge is always inserted between consecutive planted layers,
so DPA has a meaningful path-based solution at every density. The varied
parameter is the edge density inside the planted 300-by-300 block between
consecutive layers.

The planted density is not the global graph density. For each adjacent layer
pair, it is:

```text
planted_density =
  number of edges inside the planted 300-by-300 block
  / (300 * 300)
```

For example, planted density `0.40` means that each adjacent layer pair has
about `0.40 * 300 * 300 = 36000` planted-block edges, including the mandatory
backbone edges.

This setup is intended to show when SNP benefits from denser local structure,
without making DPA fail or look artificially bad.

## Reproduce

Generate the synthetic inputs:

```bash
python3 scripts/generate_solution_density_sweep.py
```

Run the benchmark on the cluster with `interruptible_cpu`:

```bash
sbatch jobs/syn/benchmark_solution_density_ndrs_snp_dpa.sbatch
```

The same runner can also be executed directly when Gurobi libraries are
available:

```bash
bash jobs/syn/benchmark_solution_density_ndrs_snp_dpa.sh
```

Generate the plot:

```bash
python3 scripts/plot_solution_density_snp_dpa.py \
  results/syn_solution_density_ndrs_snp_dpa/summary.csv \
  --out results/syn_solution_density_ndrs_snp_dpa/solution_density_snp_dpa.pdf
```

## Generated inputs

Current generated inputs:

| Graph | Nodes | Edges | Planted density per adjacent layer pair |
| --- | ---: | ---: | --- |
| `solution_density_010.txt` | 100,000 | 1,002,534 | 0.010 / 0.010 / 0.010 |
| `solution_density_030.txt` | 100,000 | 1,007,957 | 0.030 / 0.030 / 0.030 |
| `solution_density_060.txt` | 100,000 | 1,016,068 | 0.060 / 0.060 / 0.060 |
| `solution_density_120.txt` | 100,000 | 1,032,269 | 0.120 / 0.120 / 0.120 |
| `solution_density_240.txt` | 100,000 | 1,064,658 | 0.240 / 0.240 / 0.240 |
| `solution_density_400.txt` | 100,000 | 1,107,866 | 0.400 / 0.400 / 0.400 |

## Previous small-graph results

The following table was produced by the earlier small 1,000-node version of the
generator. It is kept only as a sanity check of the experiment direction. After
regenerating the inputs with the current 100,000-node defaults, rerun the
benchmark before using the table or plot in a report.

Summary CSV:

```text
results/syn_solution_density_ndrs_snp_dpa/summary.csv
```

Plot:

```text
results/syn_solution_density_ndrs_snp_dpa/solution_density_snp_dpa.pdf
```

| Planted density | DPA objective | SNP objective | SNP / DPA | DPA nodes | SNP nodes | DPA wall s | SNP wall s |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.040 | 50.0000 | 44.7026 | 0.894 | 4 | 145 | 0.42 | 336.10 |
| 0.060 | 40.1000 | 43.2694 | 1.079 | 5 | 143 | 0.01 | 344.28 |
| 0.080 | 31.5789 | 46.3347 | 1.467 | 6 | 146 | 0.01 | 343.39 |
| 0.100 | 31.3125 | 45.5568 | 1.455 | 6 | 147 | 0.06 | 333.28 |
| 0.120 | 25.0000 | 44.0549 | 1.762 | 5 | 147 | 0.01 | 323.13 |
| 0.160 | 25.0000 | 44.2167 | 1.769 | 4 | 145 | 0.01 | 325.77 |

Interpretation: DPA remains competitive at the lowest density because the
backbone path captures a compact high-weight solution. As planted block density
increases, SNP can keep a much larger connected subgraph and improves the NDRS
objective by about 1.08x to 1.77x over DPA on the higher-density instances.
