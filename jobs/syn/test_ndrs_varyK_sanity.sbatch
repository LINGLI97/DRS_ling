#!/bin/bash
#SBATCH --job-name=ndrs_varyK_test
#SBATCH --partition=interruptible_cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=4G
#SBATCH --time=00:10:00
#SBATCH --output=jobs/syn/test_ndrs_varyK_sanity_%j.log

set -euo pipefail

BASE=/cephfs/volumes/hpc_data_prj/proj_loukides/bde7318a-93a3-4cd6-90a4-9007857ac4ea/ling/DRS_ling
BIN=$BASE/build/bin
OUT_DIR=$BASE/results/syn_ndrs_scalability_simple/test_varyK_sanity/job_${SLURM_JOB_ID}
GRAPH=$OUT_DIR/tiny_ndrs.txt

if type module >/dev/null 2>&1; then
  module load gurobi/9.5.2-gcc-13.2.0
fi

export OMP_NUM_THREADS=${SLURM_CPUS_PER_TASK:-2}
export GRB_LICENSE_FILE=${GRB_LICENSE_FILE:-/software/licenses/gurobi/gurobi.lic}
export LD_LIBRARY_PATH=/software/spackages_v0_21_prod/apps/linux-ubuntu22.04-zen2/gcc-13.2.0/gurobi-9.5.2-ed63g4pd2q5zfulyuexvruwzmzinkk3q/linux64/lib:${LD_LIBRARY_PATH:-}

cd "$BASE"
mkdir -p "$OUT_DIR"

{
  printf 'node=%s\n' "$(hostname)"
  printf 'base=%s\n' "$BASE"
  printf 'out=%s\n' "$OUT_DIR"
  printf 'omp=%s\n' "$OMP_NUM_THREADS"
  printf 'varyK_graph_count=%s\n' "$(find "$BASE/datasets/syn/varyK" -maxdepth 1 -type f -name '*.txt' | wc -l)"
  printf 'first_varyK_graph=%s\n' "$(find "$BASE/datasets/syn/varyK" -maxdepth 1 -type f -name '*.txt' | sort | head -1)"
} | tee "$OUT_DIR/environment.txt"

cat > "$GRAPH" <<'EOF'
1
3
2 2 2
4

10 1
8 2
7 1

0 0 0
0 1 1
1 0 0
1 1 1
EOF

for exe in SLPNDRS greedyPeelingNDRSParallel greedySinglePathsNDRSParallel altGurobiNDRS CGPNDRSParallel; do
  test -x "$BIN/$exe.exe"
  echo "[$(date --iso-8601=seconds)] running $exe"
  timeout 30 "$BIN/$exe.exe" -i "$GRAPH" -o "$OUT_DIR/$exe.out" > "$OUT_DIR/$exe.stdout" 2>&1
  rc=$?
  echo "$exe rc=$rc"
  sed -n '1,8p' "$OUT_DIR/$exe.out"
done

echo "sanity test done: $OUT_DIR"
