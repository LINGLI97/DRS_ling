#!/bin/bash
#SBATCH --job-name=ndrs_scale_methods
#SBATCH --partition=cpu
#SBATCH --qos=public_cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=32
#SBATCH --exclusive
#SBATCH --mem=120G
#SBATCH --time=2-00:00:00
#SBATCH --output=jobs/syn/benchmark_ndrs_scalability_all_methods_%A_%a.log

set -u

if type module >/dev/null 2>&1; then
  module load gurobi/9.5.2-gcc-13.2.0
fi

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
BASE=${PROJECT_BASE:-$(cd "$SCRIPT_DIR/../.." && pwd)}
BIN=$BASE/build/bin
DATA_ROOT=${DATA_ROOT:-$BASE/datasets/syn}
RESULT_ROOT=${RESULT_ROOT:-$BASE/results/syn_ndrs_scalability_all_methods}
JOB_ID=${SLURM_ARRAY_JOB_ID:-${SLURM_JOB_ID:-manual_$(date +%Y%m%d_%H%M%S)}}
TASK_ID=${SLURM_ARRAY_TASK_ID:-}
THREADS=${SLURM_CPUS_PER_TASK:-32}
PER_EXE_TIMEOUT=${PER_EXE_TIMEOUT:-3600}

export OMP_NUM_THREADS=$THREADS
export GRB_LICENSE_FILE=${GRB_LICENSE_FILE:-/software/licenses/gurobi/gurobi.lic}
export LD_LIBRARY_PATH=/software/spackages_v0_21_prod/apps/linux-ubuntu22.04-zen2/gcc-13.2.0/gurobi-9.5.2-ed63g4pd2q5zfulyuexvruwzmzinkk3q/linux64/lib:${LD_LIBRARY_PATH:-}

cd "$BASE"

csv_escape() {
  local value=${1:-}
  value=${value//\"/\"\"}
  printf '"%s"' "$value"
}

graph_metadata() {
  local input=$1
  awk '
    NR==2 { layers=$1 }
    NR==3 {
      nodes=0
      sizes=$0
      for (i=1; i<=NF; i++) nodes += $i
    }
    NR==4 {
      edges=$1
      print layers "," nodes "," edges "," sizes
      exit
    }
  ' "$input"
}

run_one() {
  local input=$1
  local sweep=$2
  local graph_name=$3
  local out_dir=$4
  local method=$5
  local executable=$6
  local variant=$7
  local exe run_dir out stdout timefile rc status objective elapsed completed nr_nodes wall rss meta layers nodes edges sizes

  exe=$BIN/${executable}.exe
  run_dir=$out_dir/$method
  out=$run_dir/${executable}.out
  stdout=$run_dir/${executable}.stdout
  timefile=$run_dir/${executable}.time
  mkdir -p "$run_dir"
  rm -f "$out" "$stdout" "$timefile"

  meta=$(graph_metadata "$input")
  IFS=',' read -r layers nodes edges sizes <<< "$meta"

  if [[ ! -x "$exe" ]]; then
    status=missing_executable
    objective=
    elapsed=
    completed=
    nr_nodes=
    wall=
    rss=
  else
    echo "[$(date --iso-8601=seconds)] sweep=$sweep graph=$graph_name method=$method executable=$executable node=$(hostname)"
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
    csv_escape "$JOB_ID"; printf ','
    csv_escape "${TASK_ID:-single}"; printf ','
    csv_escape "$(hostname)"; printf ','
    csv_escape "$sweep"; printf ','
    csv_escape "$input"; printf ','
    csv_escape "$graph_name"; printf ','
    csv_escape "$layers"; printf ','
    csv_escape "$nodes"; printf ','
    csv_escape "$edges"; printf ','
    csv_escape "$sizes"; printf ','
    csv_escape "$method"; printf ','
    csv_escape "$executable"; printf ','
    csv_escape "$variant"; printf ','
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

benchmark_graph() {
  local input=$1
  local sweep graph_name out_dir

  sweep=$(basename "$(dirname "$input")")
  graph_name=$(basename "$input" .txt)
  out_dir=$RESULT_ROOT/job_${JOB_ID}/$sweep/$graph_name
  SUMMARY=$out_dir/summary.csv
  mkdir -p "$out_dir"

  {
    echo "job_id,$JOB_ID"
    echo "task_id,${TASK_ID:-single}"
    echo "node,$(hostname)"
    echo "cpus_per_task,$THREADS"
    echo "omp_num_threads,$OMP_NUM_THREADS"
    echo "per_exe_timeout,$PER_EXE_TIMEOUT"
    echo "data_root,$DATA_ROOT"
    echo "input,$input"
    echo "result_dir,$out_dir"
    echo "git_branch,$(git -C "$BASE" branch --show-current 2>/dev/null || true)"
    echo "git_commit,$(git -C "$BASE" rev-parse --short HEAD 2>/dev/null || true)"
  } > "$out_dir/job_metadata.csv"

  printf 'job_id,task_id,node,sweep,graph_file,graph_name,graph_layers,graph_nodes,graph_edges,layer_sizes,method,executable,variant,status,objective,time_elapsed,completed_before_max_time,nr_nodes,wall_seconds,max_rss_kb,threads,output_file,stdout_file\n' > "$SUMMARY"

  # NDRS scalability methods:
  # SLP has no parallel executable in this repo; ILP is the Gurobi solver.
  run_one "$input" "$sweep" "$graph_name" "$out_dir" SLP SLPNDRS serial_or_solver
  run_one "$input" "$sweep" "$graph_name" "$out_dir" SNP greedyPeelingNDRSParallel parallel
  run_one "$input" "$sweep" "$graph_name" "$out_dir" DPA greedySinglePathsNDRSParallel parallel
  run_one "$input" "$sweep" "$graph_name" "$out_dir" ILP altGurobiNDRS serial_or_solver
  run_one "$input" "$sweep" "$graph_name" "$out_dir" GCP CGPNDRSParallel parallel

  echo "summary: $SUMMARY"
}

inputs_from_manifest_or_env() {
  if [[ -n "${GRAPH_FILE:-}" ]]; then
    printf '%s\n' "$GRAPH_FILE"
    return
  fi

  if [[ -n "${MANIFEST:-}" ]]; then
    if [[ -z "${TASK_ID:-}" ]]; then
      sed '/^[[:space:]]*$/d' "$MANIFEST"
    else
      sed -n "${TASK_ID}p" "$MANIFEST"
    fi
    return
  fi

  if [[ -n "${ONLY_SWEEP:-}" ]]; then
    find "$DATA_ROOT/$ONLY_SWEEP" -maxdepth 1 -type f -name '*.txt' | sort
  else
    find "$DATA_ROOT/varyV" "$DATA_ROOT/varyE" "$DATA_ROOT/varyK" -maxdepth 1 -type f -name '*.txt' | sort
  fi
}

mapfile -t INPUTS < <(inputs_from_manifest_or_env)

if [[ ${#INPUTS[@]} -eq 0 || -z "${INPUTS[0]:-}" ]]; then
  echo "No graph input found. Set GRAPH_FILE, MANIFEST, or ONLY_SWEEP."
  exit 1
fi

echo "[$(date --iso-8601=seconds)] node=$(hostname) graphs=${#INPUTS[@]} methods=5 threads=$THREADS"
for input in "${INPUTS[@]}"; do
  if [[ ! -f "$input" ]]; then
    echo "Missing graph file: $input"
    exit 1
  fi
  benchmark_graph "$input"
done
