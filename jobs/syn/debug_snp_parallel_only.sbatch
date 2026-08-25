#!/bin/bash
#SBATCH --job-name=snp_dbg_par
#SBATCH --partition=interruptible_cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=60
#SBATCH --mem=200G
#SBATCH --time=01:00:00
#SBATCH --output=jobs/syn/debug_snp_parallel_only_%j.log

set -u

BASE=/cephfs/volumes/hpc_data_prj/proj_loukides/bde7318a-93a3-4cd6-90a4-9007857ac4ea/ling/DRS_ling
BIN=$BASE/build/bin
OUT_DIR=$BASE/results/debug_snp_parallel_only/job_${SLURM_JOB_ID}
INPUT=${INPUT:-$BASE/datasets/syn/varyE/graph_E01000000.txt}

export OMP_NUM_THREADS=${SLURM_CPUS_PER_TASK:-60}
export DRS_PROFILE_GREEDY=1
export LD_LIBRARY_PATH=/software/spackages_v0_21_prod/apps/linux-ubuntu22.04-zen2/gcc-13.2.0/gurobi-9.5.2-ed63g4pd2q5zfulyuexvruwzmzinkk3q/linux64/lib:${LD_LIBRARY_PATH:-}

mkdir -p "$OUT_DIR"

echo "[$(date --iso-8601=seconds)] parallel greedyPeelingNDRSParallel.exe"
/usr/bin/time -f 'wall_seconds=%e\nmax_rss_kb=%M' -o "$OUT_DIR/parallel.time" \
  timeout 3600 "$BIN/greedyPeelingNDRSParallel.exe" -i "$INPUT" -o "$OUT_DIR/parallel.out" \
  > "$OUT_DIR/parallel.stdout" 2>&1
rc=$?
echo "parallel rc=$rc"
sed -n '1,12p' "$OUT_DIR/parallel.out" 2>/dev/null || true
cat "$OUT_DIR/parallel.time" 2>/dev/null || true
tail -n 5 "$OUT_DIR/parallel.stdout" 2>/dev/null || true
echo "out_dir=$OUT_DIR"
