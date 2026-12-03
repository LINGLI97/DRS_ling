# Dense Reachable Subgraphs — Clean Code

This folder contains cleaned-up implementations of algorithms for finding dense reachable subgraphs in multipartite set graphs.

## Dependencies

- **Gurobi C++ SDK**: configured for 13.0.3; a valid license is required to run `altGurobi*`.
- **g++** with C++17, OpenMP, and GNU Make.
- SFML is only needed for the separate visualization sources; the current Makefile does not build them.

The default SDK location is `.deps/gurobi1303/linux64`. To install it from the official distribution:

```bash
mkdir -p .deps
curl -fL --retry 3 https://packages.gurobi.com/13.0/gurobi13.0.3_linux64.tar.gz -o .deps/gurobi13.0.3_linux64.tar.gz
tar -xzf .deps/gurobi13.0.3_linux64.tar.gz -C .deps
source scripts/env.sh
```

See the [official installation instructions](https://support.gurobi.com/hc/en-us/articles/4534161999889-How-do-I-install-Gurobi-Optimizer).
For another installation, set `GUROBI_HOME` before sourcing the environment script, or run `make GUROBI_DIR=/path/to/linux64 GUROBI_LIB=gurobi130` (adjust the library name for that version).
The executables embed the SDK library path; moving the SDK requires relinking.

To use an existing Gurobi license, set `GRB_LICENSE_FILE=/absolute/path/to/gurobi.lic`, then check it with `gurobi_cl --license`. Do not commit license files. Before running Gurobi programs from the project root, create their log directory with `mkdir -p output/logs`. Other algorithms do not require a Gurobi license.

## Build

```bash
cd /mnt/workspace/ling/DRS_ling
source scripts/env.sh
make        # builds all executables into build/bin/
make clean  # removes all compiled files
make -j4    # parallel build (faster)
```

The Makefile builds all 21 entry points, including SLP and the nine `Parallel` variants. `OMP_NUM_THREADS` controls OpenMP parallelism (the environment script defaults to 4).

Example using the downloaded dataset:

```bash
mkdir -p build/smoke
./build/bin/CGPNDRS.exe -i datasets/example/graph0000.txt -o build/smoke/CGPNDRS.txt
```

### NDRS SLP parallel execution

`SLPNDRSParallel.exe` shares the serial SLP implementation. OpenMP parallelizes
initial score computation, independent Top-K set copies, and the final forward/backward
reachability passes. Layer selection, peeling order, and ranking/tie handling remain
sequential. Small workloads use a 4096-node threshold to avoid parallel-region overhead.
Default Top-K is 5, so its copy loop has at most 6 independent tasks; speedup is not
expected to scale indefinitely with thread count.

```bash
make -j4 build/bin/SLPNDRS.exe build/bin/SLPNDRSParallel.exe
OMP_NUM_THREADS=4 ./build/bin/SLPNDRSParallel.exe -i datasets/example/graph0000.txt -o build/smoke/slp_parallel.txt -k 5
python3 scripts/check_slp_parallel.py
bash scripts/submit_slp_dlc.sh
```

The DLC script requests 16 CPU cores, 64 GiB memory and **zero GPUs** from the A100
resource pool. It uses the configured Aliyun credentials profile without saving keys.
The benchmark compiles both binaries on the worker with the same flags, runs each
configuration three times, and checks objective values and selected-node hashes.
Results are stored under `build/slp-bench/<run-name>/` (`runs.csv`, `summary.json`,
per-run outputs/logs, and compiler/host/source/input metadata).
Each invocation has a 90-second limit. Failed/timeout runs are retained, not scored
as zero. Algorithm-only speedup and end-to-end speedup are reported separately;
the latter includes process launch, parsing, output and measurement overhead.

Measured on DLC job `dlc5670neelkyf00` (A100 resource pool, 16 CPU / 64 GiB / 0 GPU):

| Variant | CFD algorithm seconds | Speedup | Synthetic algorithm seconds | Speedup |
|---|---:|---:|---:|---:|
| Serial | 23.8370 | 1.00 | 18.5317 | 1.00 |
| Parallel, 1 thread | 23.8554 | 1.00 | 17.7715 | 1.04 |
| Parallel, 2 threads | 25.2064 | 0.95 | 15.6693 | 1.18 |
| Parallel, 4 threads | 22.4822 | 1.06 | 14.5991 | 1.27 |
| Parallel, 8 threads | 21.8932 | 1.09 | 13.3287 | 1.39 |
| Parallel, 16 threads | 22.3320 | 1.07 | 13.4843 | 1.37 |

These are medians of three repetitions, with Top-K=5. CFD has 139,752 nodes and
138,256 edges; the synthetic `varyV/graph_V0050000.txt` has 50,000 nodes and
2,000,000 edges. Eight-thread end-to-end speedups were 1.09 and 1.34 respectively.
Eight-thread algorithm times ranged from 21.19–26.05 seconds on CFD and
13.30–17.45 seconds on the synthetic graph, so these medians are not guarantees.
The sequential peeling dependencies and limited Top-K parallelism remain.

Raw results: `build/slp-bench/slp-cpu-20261004-035250/`. Of 162 runs, 144 produced
validly parsed outputs with identical objective and selected-node set to serial.
The selected Wikipedia sample returned `No solution found` for all 18 runs,
recorded as `invalid_output` and excluded from speedup summaries. The regression
suite additionally passed 90 runs including the original serial implementation,
checking reachability and independently recomputing the NDRS objective.

### Large NDRS DLC batch

`python3 scripts/submit_ndrs_dlc.py --submit` freezes source code and submits
11 CPU-only jobs to the A100 pool: all six full real graphs, synthetic graphs with
50k/200k/1M vertices, 12M edges, and 11 layers. Each job requests 16 CPUs and
128 GiB memory (256 GiB for DBLP), with no GPUs. Within a job, algorithms run
sequentially. The 5 heuristic families run serial and parallel at 1/2/4/8/16 threads,
3 repetitions, plus one Gurobi run: up to 1,001 executions in total.

Each heuristic invocation has a 300-second wall limit. A failed configuration's
later repeats are recorded as skipped, but other configurations still run.
Gurobi uses a 300-second solver limit in the frozen benchmark source and a
900-second process limit; a shared file lock serializes Gurobi invocations across
the batch. Logs contain solver termination information; do not assume a feasible
value or `CompletedBeforeMaxTime` alone is an optimality certificate.
Workers rebuild isolated binaries, record input/source hashes, CPU information,
wall time, algorithm time, peak RSS, objectives, node-set hashes, and agreement
with serial. Output parsing/agreement is not an independent feasibility proof.

```bash
# Submit a small end-to-end DLC test first (31 runs):
python3 scripts/submit_ndrs_dlc.py --smoke --submit
# Inspect the existing large batch without submitting duplicates:
python3 scripts/status_ndrs_dlc.py build/ndrs-bench/large-20261005-034811
```

Batch manifests, job IDs, frozen source, per-job logs and CSV/JSON results live
under `build/ndrs-bench/<batch>/`. Submission does not mean the experiments have
finished; inspect the job status and per-dataset `DONE` files.

## Run

All executables share the same interface:

```bash
./build/bin/<executable>.exe -i <input_graph> -o <output_file>
```

**Available executables:**

| Executable | Algorithm | Problem |
|---|---|---|
| `greedySinglePathsPDRS.exe` | Greedy Single Paths | PDRS |
| `greedySinglePathsNDRS.exe` | Greedy Single Paths | NDRS |
| `greedyPeelingPDRS.exe` | Greedy Peeling | PDRS |
| `greedyPeelingNDRS.exe` | Greedy Peeling | NDRS |
| `CGPPDRS.exe` | Cone-Initialized Greedy Peeling | PDRS |
| `CGPNDRS.exe` | Cone-Initialized Greedy Peeling | NDRS |
| `dynSinglePathPDRS.exe` | Dynamic Single Path | PDRS |
| `dynSinglePathNDRS.exe` | Dynamic Single Path | NDRS |
| `altGurobiPDRS.exe` | Gurobi ILP | PDRS |
| `altGurobiNDRS.exe` | Gurobi ILP | NDRS |

**Example:**

```bash
./build/bin/greedySinglePathsPDRS.exe \
    -i data/graphs/example/graph0000.txt \
    -o data/results/example/out_greedySP_PDRS.txt

./build/bin/altGurobiPDRS.exe \
    -i data/graphs/example/graph0000.txt \
    -o data/results/example/out_gurobi_PDRS.txt
```

## Input Format

Plain text file with the following structure:

```
<seed>
<num_layers>
<size_layer_0> <size_layer_1> ... <size_layer_k-1>
<num_edges>
<weight_0_0> <weight_0_1> ... <weight_0_n0-1>   ← weights for layer 0
<weight_1_0> ...                                  ← weights for layer 1
...
<layer> <node_from> <node_to>                     ← edge (repeated num_edges times)
...
```

Each edge line `layer node_from node_to` represents a directed edge from node `node_from` in `layer` to node `node_to` in `layer+1`.

**Example (`data/graphs/example/graph0000.txt`):**

```
5
3
30 30 30
426

36 49 40 ...   ← 30 weights for layer 0
17 94 24 ...   ← 30 weights for layer 1
22 71 8  ...   ← 30 weights for layer 2

0 0 13         ← edge: layer 0, node 0 → layer 1, node 13
0 0 16
...
```

## Output Format

```
ObjectiveValue: <float>
TimeElapsed: <seconds>
CompletedBeforeMaxTime: <0 or 1>
NrNodes:<count>
<layer> <node>
<layer> <node>
...
```

- `ObjectiveValue`: total weight of the selected subgraph
- `TimeElapsed`: wall-clock time in seconds
- `CompletedBeforeMaxTime`: `1` = finished normally, `0` = timed out
- Each subsequent line is a selected node given as `layer element_index`

## Project Structure

```
cleanCode/
├── src/
│   ├── mains/          ← one .cpp per executable
│   ├── algorithmWrappers.cpp
│   ├── graphGeneration.cpp
│   └── ...
├── include/            ← header files
├── data/
│   ├── graphs/         ← input graph files
│   └── results/        ← output result files
├── python/             ← utilities for reading/analysing results
├── build/
│   ├── bin/            ← compiled executables
│   └── obj/            ← object files
└── Makefile
```

## Notes

- The `python/` folder contains helper functions for reading and analysing output files.
- `graphGeneration` files generate single graph instances; full dataset generation scripts are in `finalExperimentsForThesis/`.
## NDRS recovery batch (2026-10-06)

The recovery batch is `build/ndrs-bench/repair-20261006-064851`; the original
`large-20261005-034811` batch is preserved. Only unsuccessful or skipped slots
are selected for retry, using the original frozen algorithms with updated
measurement/error handling and diagnostic phase markers.

| Dataset | DLC memory | Process address-space limit |
| --- | --- | --- |
| Normal datasets | 256 GiB | 240 GiB |
| XBlock | 512 GiB | 496 GiB |
| DBLP | 768 GiB | 752 GiB |

All jobs request 16 CPUs and **0 GPUs** in the A100 resource pool. Heuristic
wall limits increase from 300 to 1800 seconds per run. Planned solver limits
are 3600 seconds inside Gurobi and 7200 seconds wall time; its soft memory
limit now scales with the allocated memory instead of remaining at 80 GB.
Larger budgets do not guarantee completion.

32 heuristic jobs have been submitted (497 requested retry slots). The 10
solver jobs were initially deferred due to DLC TLS hostname verification
failures for `token.gurobi.com`. A subsequent DLC check with `gurobi-new.lic`
succeeded (`dlc9yi13eaassr0f`), and all 10 solver jobs were submitted on
2026-10-07 using that license file. TLS verification remains enabled. The
manifest records the previous license path; existing results are preserved.

```bash
python3 scripts/status_ndrs_dlc.py build/ndrs-bench/repair-20261006-064851
python3 -m unittest discover -s scripts -p test_ndrs_results.py
```

Empty/truncated output no longer crashes the runner. Allocation failures,
external timeouts, solver limits, and license-service errors are classified
separately; available solver incumbents are retained. Per-task `current.json`
and per-run `BENCH_PHASE` log entries indicate progress. Old successful serial
results may serve as correctness references (`parent_reference`), but timings
from different resource budgets are not pooled for speedup summaries.

To resume submission after an interruption (already recorded jobs are skipped):

```bash
python3 scripts/retry_ndrs_dlc.py build/ndrs-bench/large-20261005-034811 \
    --prepared build/ndrs-bench/repair-20261006-064851
```

# DRS
