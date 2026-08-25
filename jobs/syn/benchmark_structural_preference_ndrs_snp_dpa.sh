#!/bin/bash
set -u

if type module >/dev/null 2>&1; then
  module load gurobi/9.5.2-gcc-13.2.0
fi

BASE=/cephfs/volumes/hpc_data_prj/proj_loukides/bde7318a-93a3-4cd6-90a4-9007857ac4ea/ling/DRS_ling
BIN=$BASE/build/bin
DATA_DIR=${DATA_DIR:-$BASE/datasets/syn/structuralPreference}
OUT_DIR=${OUT_DIR:-$BASE/results/syn_structural_preference_ndrs_snp_dpa}
SUMMARY=$OUT_DIR/summary.csv
THREADS=${SLURM_CPUS_PER_TASK:-16}
PER_EXE_TIMEOUT=${PER_EXE_TIMEOUT:-3600}

export OMP_NUM_THREADS=$THREADS
export DRS_PROFILE_GREEDY_PATHS=1
export DRS_PROFILE_CGP=1
export GRB_LICENSE_FILE=${GRB_LICENSE_FILE:-/software/licenses/gurobi/gurobi.lic}
export LD_LIBRARY_PATH=/software/spackages_v0_21_prod/apps/linux-ubuntu22.04-zen2/gcc-13.2.0/gurobi-9.5.2-ed63g4pd2q5zfulyuexvruwzmzinkk3q/linux64/lib:${LD_LIBRARY_PATH:-}

mkdir -p "$OUT_DIR"
printf 'graph_file,graph_name,graph_density,avg_interlayer_degree,graph_layers,graph_nodes,graph_edges,method,executable,status,objective,time_elapsed,completed_before_max_time,nr_nodes,wall_seconds,max_rss_kb,threads,output_file,stdout_file\n' > "$SUMMARY"

csv_escape() {
  local value=${1:-}
  value=${value//\"/\"\"}
  printf '"%s"' "$value"
}

graph_metadata() {
  local input=$1
  awk 'NR==2{layers=$1} NR==3{nodes=0; layer_size=$1; for(i=1;i<=NF;i++) nodes+=$i} NR==4{edges=$1; max_edges=(layers-1)*layer_size*layer_size; avg=edges/((layers-1)*layer_size); print layers "," nodes "," edges "," edges/max_edges "," avg; exit}' "$input"
}

run_one() {
  local input=$1
  local executable=$2
  local method=$3
  local graph_name run_dir out stdout timefile rc status objective elapsed completed nr_nodes wall rss meta layers nodes edges density avg_degree

  graph_name=$(basename "$input" .txt)
  run_dir=$OUT_DIR/$graph_name/$executable
  out=$run_dir/$executable.out
  stdout=$run_dir/$executable.stdout
  timefile=$run_dir/$executable.time
  mkdir -p "$run_dir"
  rm -f "$out" "$stdout" "$timefile"

  meta=$(graph_metadata "$input")
  IFS=',' read -r layers nodes edges density avg_degree <<< "$meta"

  echo "[$(date --iso-8601=seconds)] $graph_name $method"
  /usr/bin/time -f 'wall_seconds=%e\nmax_rss_kb=%M' -o "$timefile" \
    timeout "$PER_EXE_TIMEOUT" "$BIN/$executable.exe" -i "$input" -o "$out" > "$stdout" 2>&1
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

  {
    csv_escape "$input"; printf ','
    csv_escape "$graph_name"; printf ','
    csv_escape "$density"; printf ','
    csv_escape "$avg_degree"; printf ','
    csv_escape "$layers"; printf ','
    csv_escape "$nodes"; printf ','
    csv_escape "$edges"; printf ','
    csv_escape "$method"; printf ','
    csv_escape "$executable"; printf ','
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

mapfile -t GRAPHS < <(find "$DATA_DIR" -maxdepth 1 -type f -name '*.txt' | sort)

for input in "${GRAPHS[@]}"; do
  run_one "$input" SLPNDRS SLP
  run_one "$input" greedySinglePathsNDRSParallel DPA
  run_one "$input" greedyPeelingNDRSParallel SNP
  run_one "$input" CGPNDRSParallel CGP
done

echo "summary: $SUMMARY"
cat "$SUMMARY"
