#!/bin/bash
#SBATCH --job-name=drs_slp_full_wikipedia
#SBATCH --partition=cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=64G
#SBATCH --time=1-00:00:00
#SBATCH --output=/scratch/prj/proj_loukides/ling/DRS_ling/jobs/real/run_slp_full_wikipedia_%j.log

set -u

if type module >/dev/null 2>&1; then
  module load gurobi/9.5.2-gcc-13.2.0
fi

BASE=/scratch/prj/proj_loukides/ling/DRS_ling
BIN=$BASE/build/bin
DATASET=Wikipedia_Clickstream
INPUT=$BASE/datasets/Wikipedia_Clickstream/processed/clickstream_k5_knb_clicks_ndrs_local.txt
OUT_DIR=$BASE/results/real_full/${DATASET}

export GRB_LICENSE_FILE=${GRB_LICENSE_FILE:-/software/licenses/gurobi/gurobi.lic}
export LD_LIBRARY_PATH=/software/spackages_v0_21_prod/apps/linux-ubuntu22.04-zen2/gcc-13.2.0/gurobi-9.5.2-ed63g4pd2q5zfulyuexvruwzmzinkk3q/linux64/lib:${LD_LIBRARY_PATH:-}

cd "$BASE"
mkdir -p "$OUT_DIR"

out=$OUT_DIR/SLPNDRS.out
stdout=$OUT_DIR/SLPNDRS.stdout
timefile=$OUT_DIR/SLPNDRS.time

echo "[$(date --iso-8601=seconds)] $DATASET SLPNDRS starting on $(hostname)"
/usr/bin/time -f 'wall_seconds=%e\nmax_rss_kb=%M' -o "$timefile" \
  "$BIN/SLPNDRS.exe" -i "$INPUT" -o "$out" > "$stdout" 2>&1
rc=$?

if [[ $rc -eq 0 ]]; then
  status=ok
else
  status=failed_${rc}
fi

echo "[$(date --iso-8601=seconds)] $DATASET SLPNDRS finished: status=$status"
echo "--- $timefile ---"
cat "$timefile" 2>/dev/null
echo "--- $out (head) ---"
head -5 "$out" 2>/dev/null
echo "--- $stdout (tail, in case of no-solution/error) ---"
tail -5 "$stdout" 2>/dev/null
