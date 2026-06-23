# Dense Reachable Subgraphs — Clean Code

This folder contains cleaned-up implementations of algorithms for finding dense reachable subgraphs in multipartite set graphs.

## Dependencies

- **Gurobi** (≥ 9.1): ILP solver, used by `altGurobi*` executables
- **SFML**: graphics library (`libsfml-dev`)
- **g++** with C++14, OpenMP

Adjust the Gurobi paths in `Makefile` lines 7–9 if your installation differs.

## Build

```bash
cd cleanCode
make        # builds all executables into build/bin/
make clean  # removes all compiled files
make -j4    # parallel build (faster)
```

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
| `baseLinePickEverythingPDRS.exe` | Baseline (pick all) | PDRS |
| `baseLinePickEverythingNDRS.exe` | Baseline (pick all) | NDRS |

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
# DRS
