#!/bin/bash
#SBATCH --job-name=drs_parallel_sweeps
#SBATCH --partition=cpu
#SBATCH --qos=public_cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=32
#SBATCH --exclusive
#SBATCH --mem=120G
#SBATCH --time=2-00:00:00
#SBATCH --output=jobs/syn/benchmark_parallel_sweeps_%j.log

set -u

if type module >/dev/null 2>&1; then
  module load gurobi/9.5.2-gcc-13.2.0
fi

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
BASE=$(cd "$SCRIPT_DIR/../.." && pwd)
BIN=$BASE/build/bin
GEN_ROOT=$BASE/data/graphs
RESULT_ROOT=$BASE/results/syn_parallel_sweeps
JOB_ID=${SLURM_JOB_ID:-manual_$(date +%Y%m%d_%H%M%S)}
OUT_DIR=$RESULT_ROOT/job_${JOB_ID}
SUMMARY=$OUT_DIR/summary.csv
PER_EXE_TIMEOUT=${PER_EXE_TIMEOUT:-1800}
THREADS=${SLURM_CPUS_PER_TASK:-$(nproc)}

export OMP_NUM_THREADS=$THREADS
export GRB_LICENSE_FILE=${GRB_LICENSE_FILE:-/software/licenses/gurobi/gurobi.lic}
export LD_LIBRARY_PATH=/software/spackages_v0_21_prod/apps/linux-ubuntu22.04-zen2/gcc-13.2.0/gurobi-9.5.2-ed63g4pd2q5zfulyuexvruwzmzinkk3q/linux64/lib:${LD_LIBRARY_PATH:-}

cd "$BASE"
mkdir -p "$BIN" "$GEN_ROOT/varyNodes" "$GEN_ROOT/varyEdges" "$GEN_ROOT/varyLayers" "$OUT_DIR"

echo "[$(date --iso-8601=seconds)] building executables"
make -j "$THREADS" all

echo "[$(date --iso-8601=seconds)] building graph generator"
g++ -std=c++17 -O3 -Iinclude genGraphs.cpp src/graphGeneration.cpp src/mpSetGraph.cpp -o "$BIN/genGraphs"

if [[ "${SKIP_GRAPH_GENERATION:-0}" == "1" ]]; then
  echo "[$(date --iso-8601=seconds)] skipping graph generation"
else
  echo "[$(date --iso-8601=seconds)] generating large graph sweeps"
  "$BIN/genGraphs" nodes
  "$BIN/genGraphs" edges
  "$BIN/genGraphs" layers
fi

{
  echo "job_id,$JOB_ID"
  echo "node,$(hostname)"
  echo "cpus_per_task,$THREADS"
  echo "omp_num_threads,$OMP_NUM_THREADS"
  echo "per_exe_timeout,$PER_EXE_TIMEOUT"
  echo "graph_root,$GEN_ROOT"
  echo "result_root,$OUT_DIR"
  echo "git_branch,$(git -C "$BASE" branch --show-current)"
  echo "git_commit,$(git -C "$BASE" rev-parse --short HEAD)"
} > "$OUT_DIR/job_metadata.csv"

printf 'sweep,graph_file,graph_name,graph_layers,graph_nodes,graph_edges,pair,variant,executable,status,objective,time_elapsed,completed_before_max_time,nr_nodes,wall_seconds,max_rss_kb,threads,output_file,stdout_file\n' > "$SUMMARY"

csv_escape() {
  local value=${1:-}
  value=${value//\"/\"\"}
  printf '"%s"' "$value"
}

graph_metadata() {
  local input=$1
  awk 'NR==2{layers=$1} NR==3{nodes=0; for(i=1;i<=NF;i++) nodes+=$i} NR==4{edges=$1; print layers "," nodes "," edges; exit}' "$input"
}

run_one() {
  local input=$1
  local sweep=$2
  local pair=$3
  local variant=$4
  local name=$5
  local graph_name graph_dir run_dir exe out stdout timefile rc status objective elapsed completed nr_nodes wall rss meta layers nodes edges

  graph_name=$(basename "$input" .txt)
  graph_dir=$OUT_DIR/$sweep/$graph_name
  run_dir=$graph_dir/$name
  exe=$BIN/${name}.exe
  out=$run_dir/${name}.out
  stdout=$run_dir/${name}.stdout
  timefile=$run_dir/${name}.time
  mkdir -p "$run_dir"
  rm -f "$out" "$stdout" "$timefile"

  meta=$(graph_metadata "$input")
  IFS=',' read -r layers nodes edges <<< "$meta"

  if [[ ! -x "$exe" ]]; then
    status=missing_executable
    objective= elapsed= completed= nr_nodes= wall= rss=
  else
    echo "[$(date --iso-8601=seconds)] $sweep/$graph_name $name"
    /usr/bin/time -f 'wall_seconds=%e\nmax_rss_kb=%M' -o "$timefile" \
      timeout "$PER_EXE_TIMEOUT" "$exe" -i "$input" -o "$out" > "$stdout" 2>&1
    rc=$?

    if [[ $rc -eq 0 ]]; then
      status=ok
    elif [[ $rc -eq 124 ]]; then
      status=timeout
    else
      status=failed_${rc}
    fi

    objective=$(awk -F': ' '/^ObjectiveValue:/ {print $2; exit}' "$out" 2>/dev/null || true)
    elapsed=$(awk -F': ' '/^TimeElapsed:/ {print $2; exit}' "$out" 2>/dev/null || true)
    completed=$(awk -F': ' '/^CompletedBeforeMaxTime:/ {print $2; exit}' "$out" 2>/dev/null || true)
    nr_nodes=$(awk -F':' '/^NrNodes:/ {print $2; exit}' "$out" 2>/dev/null || true)
    wall=$(awk -F'=' '/^wall_seconds=/ {print $2; exit}' "$timefile" 2>/dev/null || true)
    rss=$(awk -F'=' '/^max_rss_kb=/ {print $2; exit}' "$timefile" 2>/dev/null || true)
  fi

  {
    csv_escape "$sweep"; printf ','
    csv_escape "$input"; printf ','
    csv_escape "$graph_name"; printf ','
    csv_escape "$layers"; printf ','
    csv_escape "$nodes"; printf ','
    csv_escape "$edges"; printf ','
    csv_escape "$pair"; printf ','
    csv_escape "$variant"; printf ','
    csv_escape "$name"; printf ','
    csv_escape "$status"; printf ','
    csv_escape "$objective"; printf ','
    csv_escape "$elapsed"; printf ','
    csv_escape "$completed"; printf ','
    csv_escape "$nr_nodes"; printf ','
    csv_escape "$wall"; printf ','
    csv_escape "$rss"; printf ','
    csv_escape "$THREADS"; printf ','
    csv_escape "$out"; printf ','
    csv_escape "$stdout"; printf '\n'
  } >> "$SUMMARY"
}

run_pair() {
  local input=$1
  local sweep=$2
  local pair=$3
  local serial=$4
  local parallel=$5
  run_one "$input" "$sweep" "$pair" serial "$serial"
  run_one "$input" "$sweep" "$pair" parallel "$parallel"
}

benchmark_graph() {
  local input=$1
  local sweep
  sweep=$(basename "$(dirname "$input")")

  run_pair "$input" "$sweep" dynSinglePathPDRS dynSinglePathPDRS dynSinglePathPDRSParallel
  run_pair "$input" "$sweep" dynSinglePathNDRS dynSinglePathNDRS dynSinglePathNDRSParallel
  run_pair "$input" "$sweep" greedySinglePathsPDRS greedySinglePathsPDRS greedySinglePathsPDRSParallel
  run_pair "$input" "$sweep" greedySinglePathsNDRS greedySinglePathsNDRS greedySinglePathsNDRSParallel
  run_pair "$input" "$sweep" greedyPeelingPDRS greedyPeelingPDRS greedyPeelingPDRSParallel
  run_pair "$input" "$sweep" greedyPeelingNDRS greedyPeelingNDRS greedyPeelingNDRSParallel
  run_pair "$input" "$sweep" CGPPDRS CGPPDRS CGPPDRSParallel
  run_pair "$input" "$sweep" CGPNDRS CGPNDRS CGPNDRSParallel
}

if [[ -n "${ONLY_SWEEP:-}" ]]; then
  mapfile -t DATASETS < <(find "$GEN_ROOT/$ONLY_SWEEP" -maxdepth 1 -type f -name '*.txt' -printf '%p\n' | sort)
else
  mapfile -t DATASETS < <(find "$GEN_ROOT/varyNodes" "$GEN_ROOT/varyEdges" "$GEN_ROOT/varyLayers" -maxdepth 1 -type f -name '*.txt' -printf '%p\n' | sort)
fi

echo "[$(date --iso-8601=seconds)] datasets: ${#DATASETS[@]}"
for input in "${DATASETS[@]}"; do
  benchmark_graph "$input"
done

echo "summary: $SUMMARY"
cat "$SUMMARY"
