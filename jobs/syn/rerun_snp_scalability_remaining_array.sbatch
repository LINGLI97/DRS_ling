#!/bin/bash
#SBATCH --job-name=snp_scal_rem
#SBATCH --partition=interruptible_cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=32
#SBATCH --mem=256G
#SBATCH --time=06:00:00
#SBATCH --array=0-7
#SBATCH --output=jobs/syn/rerun_snp_scalability_remaining_array_%A_%a.log

set -u

BASE=/cephfs/volumes/hpc_data_prj/proj_loukides/bde7318a-93a3-4cd6-90a4-9007857ac4ea/ling/DRS_ling
BIN=$BASE/build/bin
OUT_ROOT=$BASE/results/syn_ndrs_scalability_no_ilp_snp_rerun_array/job_${SLURM_ARRAY_JOB_ID}
TIMEOUT=21600

CASES=(
  "varyK graph_k7"
  "varyK graph_k9"
  "varyK graph_k11"
  "varyK graph_k13"
  "varyK graph_k16"
  "varyK graph_k20"
  "varyK graph_k25"
  "varyV graph_V0600000"
)

read -r DATASET GRAPH <<< "${CASES[$SLURM_ARRAY_TASK_ID]}"
INPUT=$BASE/datasets/syn/$DATASET/$GRAPH.txt
OUT_DIR=$OUT_ROOT/$DATASET/$GRAPH
OUT=$OUT_DIR/greedyPeelingNDRSParallel.out
LOG=$OUT_DIR/greedyPeelingNDRSParallel.log
SUMMARY=$OUT_ROOT/summary_${SLURM_ARRAY_TASK_ID}.csv

export OMP_NUM_THREADS=${SLURM_CPUS_PER_TASK:-32}
export GRB_LICENSE_FILE=/software/licenses/gurobi/gurobi.lic
export LD_LIBRARY_PATH=/software/spackages_v0_21_prod/apps/linux-ubuntu22.04-zen2/gcc-13.2.0/gurobi-9.5.2-ed63g4pd2q5zfulyuexvruwzmzinkk3q/linux64/lib:${LD_LIBRARY_PATH:-}

module load gurobi/9.5.2-gcc-13.2.0

cd "$BASE"
mkdir -p "$OUT_DIR"

{
  echo "array_job_id=${SLURM_ARRAY_JOB_ID}"
  echo "array_task_id=${SLURM_ARRAY_TASK_ID}"
  echo "date=$(date --iso-8601=seconds)"
  echo "host=$(hostname)"
  echo "dataset=$DATASET"
  echo "graph=$GRAPH"
  echo "omp_threads=${OMP_NUM_THREADS}"
  stat -c 'binary_mtime=%y binary=%n' "$BIN/greedyPeelingNDRSParallel.exe"
  stat -c 'source_mtime=%y source=%n' src/greedyHNSNPathDirected.cpp src/greedyHNSNPathDirectedParallel.cpp
} > "$OUT_DIR/environment.txt"

echo "[$(date --iso-8601=seconds)] $DATASET $GRAPH SNP"
timeout "$TIMEOUT" "$BIN/greedyPeelingNDRSParallel.exe" -i "$INPUT" -o "$OUT" > "$LOG" 2>&1
rc=$?

status=ok
if [[ $rc -eq 124 ]]; then
  status=timeout
elif [[ $rc -ne 0 ]]; then
  status=failed_$rc
elif [[ ! -s "$OUT" ]]; then
  status=empty
fi

objective=""
time_elapsed=""
completed=""
nr_nodes=""
if [[ -s "$OUT" ]]; then
  objective=$(awk -F': ' '/^ObjectiveValue:/ {print $2; exit}' "$OUT" 2>/dev/null || true)
  time_elapsed=$(awk -F': ' '/^TimeElapsed:/ {print $2; exit}' "$OUT" 2>/dev/null || true)
  completed=$(awk -F': ' '/^CompletedBeforeMaxTime:/ {print $2; exit}' "$OUT" 2>/dev/null || true)
  nr_nodes=$(awk -F':' '/^NrNodes:/ {print $2; exit}' "$OUT" 2>/dev/null || true)
fi

echo "dataset,graph,input_file,status,objective,time_elapsed,completed_before_max_time,nr_nodes,out_file,log_file" > "$SUMMARY"
printf '"%s","%s","%s","%s","%s","%s","%s","%s","%s","%s"\n' \
  "$DATASET" "$GRAPH" "$INPUT" "$status" "$objective" "$time_elapsed" "$completed" "$nr_nodes" "$OUT" "$LOG" >> "$SUMMARY"

echo "done: $DATASET $GRAPH status=$status out=$OUT"
