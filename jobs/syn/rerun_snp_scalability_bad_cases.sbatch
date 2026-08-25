#!/bin/bash
#SBATCH --job-name=snp_scal_rerun
#SBATCH --partition=interruptible_cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=32
#SBATCH --exclusive
#SBATCH --mem=256G
#SBATCH --time=24:00:00
#SBATCH --output=jobs/syn/rerun_snp_scalability_bad_cases_%j.log

set -u

BASE=/cephfs/volumes/hpc_data_prj/proj_loukides/bde7318a-93a3-4cd6-90a4-9007857ac4ea/ling/DRS_ling
BIN=$BASE/build/bin
OUT_DIR=$BASE/results/syn_ndrs_scalability_no_ilp_snp_rerun/job_${SLURM_JOB_ID}
TIMEOUT=43200

export OMP_NUM_THREADS=${SLURM_CPUS_PER_TASK:-32}
export GRB_LICENSE_FILE=/software/licenses/gurobi/gurobi.lic
export LD_LIBRARY_PATH=/software/spackages_v0_21_prod/apps/linux-ubuntu22.04-zen2/gcc-13.2.0/gurobi-9.5.2-ed63g4pd2q5zfulyuexvruwzmzinkk3q/linux64/lib:${LD_LIBRARY_PATH:-}

module load gurobi/9.5.2-gcc-13.2.0

cd "$BASE"
mkdir -p "$OUT_DIR"

SUMMARY=$OUT_DIR/summary.csv
echo "dataset,graph,input_file,status,objective,time_elapsed,completed_before_max_time,nr_nodes,out_file,log_file" > "$SUMMARY"

{
  echo "job_id=${SLURM_JOB_ID}"
  echo "date=$(date --iso-8601=seconds)"
  echo "host=$(hostname)"
  echo "omp_threads=${OMP_NUM_THREADS}"
  stat -c 'binary_mtime=%y binary=%n' "$BIN/greedyPeelingNDRSParallel.exe"
  stat -c 'source_mtime=%y source=%n' src/greedyHNSNPathDirected.cpp src/greedyHNSNPathDirectedParallel.cpp
} > "$OUT_DIR/environment.txt"

run_snp() {
  local dataset=$1
  local graph=$2
  local input=$BASE/datasets/syn/$dataset/$graph.txt
  local dir=$OUT_DIR/$dataset/$graph
  local out=$dir/greedyPeelingNDRSParallel.out
  local log=$dir/greedyPeelingNDRSParallel.log
  local status=ok

  mkdir -p "$dir"
  echo "[$(date --iso-8601=seconds)] $dataset $graph SNP"
  timeout "$TIMEOUT" "$BIN/greedyPeelingNDRSParallel.exe" -i "$input" -o "$out" > "$log" 2>&1
  local rc=$?
  if [[ $rc -eq 124 ]]; then
    status=timeout
  elif [[ $rc -ne 0 ]]; then
    status=failed_$rc
  elif [[ ! -s "$out" ]]; then
    status=empty
  fi

  local objective=""
  local time_elapsed=""
  local completed=""
  local nr_nodes=""
  if [[ -s "$out" ]]; then
    objective=$(awk -F': ' '/^ObjectiveValue:/ {print $2; exit}' "$out" 2>/dev/null || true)
    time_elapsed=$(awk -F': ' '/^TimeElapsed:/ {print $2; exit}' "$out" 2>/dev/null || true)
    completed=$(awk -F': ' '/^CompletedBeforeMaxTime:/ {print $2; exit}' "$out" 2>/dev/null || true)
    nr_nodes=$(awk -F':' '/^NrNodes:/ {print $2; exit}' "$out" 2>/dev/null || true)
  fi

  printf '"%s","%s","%s","%s","%s","%s","%s","%s","%s","%s"\n' \
    "$dataset" "$graph" "$input" "$status" "$objective" "$time_elapsed" "$completed" "$nr_nodes" "$out" "$log" >> "$SUMMARY"
}

run_snp varyE graph_E01000000
run_snp varyE graph_E12000000
run_snp varyK graph_k7
run_snp varyK graph_k9
run_snp varyK graph_k11
run_snp varyK graph_k13
run_snp varyK graph_k16
run_snp varyK graph_k20
run_snp varyK graph_k25
run_snp varyV graph_V0600000

echo "done: $OUT_DIR"
