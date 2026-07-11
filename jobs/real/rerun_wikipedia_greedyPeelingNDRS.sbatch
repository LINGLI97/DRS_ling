#!/bin/bash
#SBATCH --job-name=drs_rerun_wikipedia_greedyPeelingNDRS
#SBATCH --partition=interruptible_cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=32
#SBATCH --mem=200G
#SBATCH --time=1-00:00:00
#SBATCH --output=/scratch/prj/proj_loukides/ling/DRS_ling/jobs/real/rerun_wikipedia_greedyPeelingNDRS_%j.log

set -u

if type module >/dev/null 2>&1; then
  module load gurobi/9.5.2-gcc-13.2.0
fi

BASE=/scratch/prj/proj_loukides/ling/DRS_ling
BIN=$BASE/build/bin
DATASET=Wikipedia_Clickstream
INPUT=$BASE/datasets/Wikipedia_Clickstream/processed/clickstream_k5_knb_clicks_ndrs_local.txt
NAME=greedyPeelingNDRSParallel
JOB_ID=${SLURM_JOB_ID:-manual_$(date +%Y%m%d_%H%M%S)}
OUT_DIR=$BASE/results/real_parallel/${DATASET}_rerun_${NAME}_job_${JOB_ID}
PER_EXE_TIMEOUT=${PER_EXE_TIMEOUT:-82800}   # 23h; leaves ~1h headroom under the 24h partition cap
THREADS=${SLURM_CPUS_PER_TASK:-32}

export OMP_NUM_THREADS=$THREADS
export GRB_LICENSE_FILE=${GRB_LICENSE_FILE:-/software/licenses/gurobi/gurobi.lic}
export LD_LIBRARY_PATH=/software/spackages_v0_21_prod/apps/linux-ubuntu22.04-zen2/gcc-13.2.0/gurobi-9.5.2-ed63g4pd2q5zfulyuexvruwzmzinkk3q/linux64/lib:${LD_LIBRARY_PATH:-}

cd "$BASE"
mkdir -p "$OUT_DIR"

SUMMARY=$OUT_DIR/summary.csv
printf 'dataset,graph_file,graph_layers,graph_nodes,graph_edges,executable,status,objective,time_elapsed,completed_before_max_time,nr_nodes,wall_seconds,max_rss_kb,threads,output_file,stdout_file\n' > "$SUMMARY"

csv_escape() {
  local value=${1:-}
  value=${value//\"/\"\"}
  printf '"%s"' "$value"
}

graph_metadata() {
  local input=$1
  awk 'NR==2{L=$1} NR>=3 && NR<=2+L{nodes+=$1} NR==3+L{edges=$1; print L "," nodes "," edges; exit}' "$input"
}

exe=$BIN/${NAME}.exe
out=$OUT_DIR/${NAME}.out
stdout=$OUT_DIR/${NAME}.stdout
timefile=$OUT_DIR/${NAME}.time

meta=$(graph_metadata "$INPUT")
IFS=',' read -r layers nodes edges <<< "$meta"

echo "[$(date --iso-8601=seconds)] $DATASET $NAME (rerun, timeout=${PER_EXE_TIMEOUT}s, mem=200G)"
/usr/bin/time -f 'wall_seconds=%e\nmax_rss_kb=%M' -o "$timefile" \
  timeout "$PER_EXE_TIMEOUT" "$exe" -i "$INPUT" -o "$out" > "$stdout" 2>&1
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
  csv_escape "$INPUT"; printf ','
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
  csv_escape "$THREADS"; printf ','
  csv_escape "$out"; printf ','
  csv_escape "$stdout"; printf '\n'
} >> "$SUMMARY"

echo "summary: $SUMMARY"
cat "$SUMMARY"
