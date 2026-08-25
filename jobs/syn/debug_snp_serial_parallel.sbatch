#!/bin/bash
#SBATCH --job-name=snp_debug
#SBATCH --partition=interruptible_cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=60
#SBATCH --mem=200G
#SBATCH --time=04:00:00
#SBATCH --output=jobs/syn/debug_snp_serial_parallel_%j.log

set -u

BASE=/cephfs/volumes/hpc_data_prj/proj_loukides/bde7318a-93a3-4cd6-90a4-9007857ac4ea/ling/DRS_ling
BIN=$BASE/build/bin
OUT_DIR=$BASE/results/debug_snp_serial_parallel/job_${SLURM_JOB_ID}
INPUT=${INPUT:-$BASE/datasets/syn/varyE/graph_E01000000.txt}

export OMP_NUM_THREADS=${SLURM_CPUS_PER_TASK:-60}
export DRS_PROFILE_GREEDY=1
export LD_LIBRARY_PATH=/software/spackages_v0_21_prod/apps/linux-ubuntu22.04-zen2/gcc-13.2.0/gurobi-9.5.2-ed63g4pd2q5zfulyuexvruwzmzinkk3q/linux64/lib:${LD_LIBRARY_PATH:-}

mkdir -p "$OUT_DIR"

run_one() {
  local label=$1
  local exe=$2
  local out=$OUT_DIR/${label}.out
  local stdout=$OUT_DIR/${label}.stdout
  local timefile=$OUT_DIR/${label}.time

  echo "[$(date --iso-8601=seconds)] $label $exe"
  /usr/bin/time -f 'wall_seconds=%e\nmax_rss_kb=%M' -o "$timefile" \
    timeout 14400 "$BIN/$exe" -i "$INPUT" -o "$out" > "$stdout" 2>&1
  local rc=$?
  echo "$label rc=$rc"
  sed -n '1,8p' "$out" 2>/dev/null || true
  cat "$timefile" 2>/dev/null || true
  tail -n 5 "$stdout" 2>/dev/null || true
}

run_one parallel greedyPeelingNDRSParallel.exe
run_one serial greedyPeelingNDRS.exe

echo "out_dir=$OUT_DIR"
