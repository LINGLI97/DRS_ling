#!/bin/bash
set -u

export LD_LIBRARY_PATH=/software/spackages_v0_21_prod/apps/linux-ubuntu22.04-zen2/gcc-13.2.0/gurobi-9.5.2-ed63g4pd2q5zfulyuexvruwzmzinkk3q/linux64/lib:${LD_LIBRARY_PATH:-}
export GRB_LICENSE_FILE=${GRB_LICENSE_FILE:-/software/licenses/gurobi/gurobi.lic}

BASE=/scratch/prj/proj_loukides/ling/DRS_ling
BIN=$BASE/build/bin
NAME=SLPNDRS
PER_EXE_TIMEOUT=120

DATASET=$1
SAMPLE_DIR=$2
GLOB_PATTERN=$3
OUT_DIR=$4

mkdir -p "$OUT_DIR"
SUMMARY=$OUT_DIR/summary.csv
if [[ ! -f "$SUMMARY" ]]; then
  printf 'dataset,sample_file,graph_layers,graph_nodes,graph_edges,executable,status,objective,time_elapsed,completed_before_max_time,nr_nodes,wall_seconds,max_rss_kb,threads,output_file,stdout_file\n' > "$SUMMARY"
fi

csv_escape() {
  local value=${1:-}
  value=${value//\"/\"\"}
  printf '"%s"' "$value"
}

graph_metadata() {
  local input=$1
  # Token-based (not line-based): sample_subgraph.py writes all layer
  # sizes on a single line, unlike the full-dataset files which have one
  # size per line, so a line-number-indexed parse silently misreads it.
  awk '{for(i=1;i<=NF;i++) a[++n]=$i} END{L=a[2]; s=0; for(i=1;i<=L;i++) s+=a[2+i]; e=a[2+L+1]; print L","s","e}' "$input"
}

exe=$BIN/${NAME}.exe
run_dir=$OUT_DIR/$NAME
mkdir -p "$run_dir"

i=0
mapfile -t SAMPLES < <(find "$SAMPLE_DIR" -maxdepth 1 -type f -name "$GLOB_PATTERN" | sort)
echo "[$(date --iso-8601=seconds)] dataset=$DATASET samples=${#SAMPLES[@]}"

for sample_path in "${SAMPLES[@]}"; do
  i=$((i+1))
  sample_name=$(basename "$sample_path")
  out=$run_dir/${sample_name}.out
  stdout=$run_dir/${sample_name}.stdout
  timefile=$run_dir/${sample_name}.time

  meta=$(graph_metadata "$sample_path")
  IFS=',' read -r layers nodes edges <<< "$meta"

  /usr/bin/time -f 'wall_seconds=%e\nmax_rss_kb=%M' -o "$timefile" \
    timeout "$PER_EXE_TIMEOUT" "$exe" -i "$sample_path" -o "$out" > "$stdout" 2>&1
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
    csv_escape "$DATASET"; printf ','
    csv_escape "$sample_name"; printf ','
    csv_escape "$layers"; printf ','
    csv_escape "$nodes"; printf ','
    csv_escape "$edges"; printf ','
    csv_escape "$NAME"; printf ','
    csv_escape "$status"; printf ','
    csv_escape "$objective"; printf ','
    csv_escape "$elapsed"; printf ','
    csv_escape "$completed"; printf ','
    csv_escape "$nr_nodes"; printf ','
    csv_escape "$wall"; printf ','
    csv_escape "$rss"; printf ','
    csv_escape "1"; printf ','
    csv_escape "$out"; printf ','
    csv_escape "$stdout"; printf '\n'
  } >> "$SUMMARY"

  if (( i % 100 == 0 )); then
    echo "[$(date --iso-8601=seconds)] $i/${#SAMPLES[@]} done"
  fi
done

echo "summary: $SUMMARY"
echo "total SLPNDRS rows: $(grep -c ',SLPNDRS,' "$SUMMARY")"
