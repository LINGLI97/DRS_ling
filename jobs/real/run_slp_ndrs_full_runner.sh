#!/bin/bash
set -u

if type module >/dev/null 2>&1; then
  module load gurobi/9.5.2-gcc-13.2.0
fi

BASE=/scratch/prj/proj_loukides/ling/DRS_ling
BIN=$BASE/build/bin
JOB_ID=${SLURM_JOB_ID:-manual_$(date +%Y%m%d_%H%M%S)}
THREADS=${SLURM_CPUS_PER_TASK:-1}
PER_EXE_TIMEOUT=${PER_EXE_TIMEOUT:-86400}

case "${DATASET_KEY:?DATASET_KEY is required}" in
  aml)
    DATASET=AML
    INPUT=$BASE/datasets/AML/processed/aml_HI-Small_bfs_k4_knb_ndrs_local.txt
    ;;
  cfd)
    DATASET=CFD
    INPUT=$BASE/datasets/CFD/cfd_tripartite_pertx_ndrs_local.txt
    ;;
  patents)
    DATASET=Patents
    INPUT=$BASE/datasets/Patents/processed/patents_k4_knb_log-citations_ndrs_local.txt
    ;;
  wikipedia)
    DATASET=Wikipedia_Clickstream
    INPUT=$BASE/datasets/Wikipedia_Clickstream/processed/clickstream_k5_knb_clicks_ndrs_local.txt
    ;;
  xblock)
    DATASET=XBlock-ETH
    INPUT=$BASE/datasets/XBlock-ETH/processed/xblock_eth_k4_knb_amount_ndrs_local.txt
    ;;
  dblp)
    DATASET=dblp
    INPUT=$BASE/datasets/dblp/processed/dblp_4layer_topic_knb_drs_local.txt
    ;;
  *)
    echo "unknown DATASET_KEY=$DATASET_KEY" >&2
    exit 2
    ;;
esac

OUT_DIR=$BASE/results/real_slp_ndrs/${DATASET}_job_${JOB_ID}
RUN_DIR=$OUT_DIR/SLPNDRS

export OMP_NUM_THREADS=$THREADS
export GRB_LICENSE_FILE=${GRB_LICENSE_FILE:-/software/licenses/gurobi/gurobi.lic}
export LD_LIBRARY_PATH=/software/spackages_v0_21_prod/apps/linux-ubuntu22.04-zen2/gcc-13.2.0/gurobi-9.5.2-ed63g4pd2q5zfulyuexvruwzmzinkk3q/linux64/lib:${LD_LIBRARY_PATH:-}

cd "$BASE"
mkdir -p "$RUN_DIR"

SUMMARY=$OUT_DIR/summary.csv
OUT=$RUN_DIR/SLPNDRS.out
STDOUT=$RUN_DIR/SLPNDRS.stdout
TIMEFILE=$RUN_DIR/SLPNDRS.time

csv_escape() {
  local value=${1:-}
  value=${value//\"/\"\"}
  printf '"%s"' "$value"
}

graph_metadata() {
  local input=$1
  awk 'NR==2{L=$1} NR>=3 && NR<=2+L{nodes+=$1} NR==3+L{edges=$1; print L "," nodes "," edges; exit}' "$input"
}

meta=$(graph_metadata "$INPUT")
IFS=',' read -r layers nodes edges <<< "$meta"

printf 'dataset,graph_file,graph_layers,graph_nodes,graph_edges,executable,status,objective,time_elapsed,completed_before_max_time,nr_nodes,wall_seconds,max_rss_kb,threads,output_file,stdout_file\n' > "$SUMMARY"

rm -f "$OUT" "$STDOUT" "$TIMEFILE"
echo "[$(date --iso-8601=seconds)] dataset=$DATASET executable=SLPNDRS node=$(hostname) timeout=$PER_EXE_TIMEOUT input=$INPUT"

if [[ ! -x "$BIN/SLPNDRS.exe" ]]; then
  status=missing_executable
  objective= elapsed= completed= nr_nodes= wall= rss=
else
  /usr/bin/time -f 'wall_seconds=%e\nmax_rss_kb=%M' -o "$TIMEFILE" \
    timeout "$PER_EXE_TIMEOUT" "$BIN/SLPNDRS.exe" -i "$INPUT" -o "$OUT" > "$STDOUT" 2>&1
  rc=$?

  if [[ $rc -eq 0 ]]; then
    status=ok
  elif [[ $rc -eq 124 ]]; then
    status=timeout
  else
    status=failed_${rc}
  fi

  objective=$(awk -F': ' '/^ObjectiveValue:/ {print $2; exit}' "$OUT" 2>/dev/null || true)
  elapsed=$(awk -F': ' '/^TimeElapsed:/ {print $2; exit}' "$OUT" 2>/dev/null || true)
  completed=$(awk -F': ' '/^CompletedBeforeMaxTime:/ {print $2; exit}' "$OUT" 2>/dev/null || true)
  nr_nodes=$(awk -F':' '/^NrNodes:/ {print $2; exit}' "$OUT" 2>/dev/null || true)
  wall=$(awk -F'=' '/^wall_seconds=/ {print $2; exit}' "$TIMEFILE" 2>/dev/null || true)
  rss=$(awk -F'=' '/^max_rss_kb=/ {print $2; exit}' "$TIMEFILE" 2>/dev/null || true)
fi

{
  csv_escape "$DATASET"; printf ','
  csv_escape "$INPUT"; printf ','
  csv_escape "$layers"; printf ','
  csv_escape "$nodes"; printf ','
  csv_escape "$edges"; printf ','
  csv_escape "SLPNDRS"; printf ','
  csv_escape "$status"; printf ','
  csv_escape "$objective"; printf ','
  csv_escape "$elapsed"; printf ','
  csv_escape "$completed"; printf ','
  csv_escape "$nr_nodes"; printf ','
  csv_escape "$wall"; printf ','
  csv_escape "$rss"; printf ','
  csv_escape "$THREADS"; printf ','
  csv_escape "$OUT"; printf ','
  csv_escape "$STDOUT"; printf '\n'
} >> "$SUMMARY"

echo "summary: $SUMMARY"
cat "$SUMMARY"
