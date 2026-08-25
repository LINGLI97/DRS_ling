#!/bin/bash
#SBATCH --job-name=ndrs_varyV
#SBATCH --partition=cpu
#SBATCH --qos=public_cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=32
#SBATCH --exclusive
#SBATCH --mem=512G
#SBATCH --time=2-00:00:00
#SBATCH --output=jobs/syn/run_ndrs_scalability_varyV_%j.log

set -u

BASE=/cephfs/volumes/hpc_data_prj/proj_loukides/bde7318a-93a3-4cd6-90a4-9007857ac4ea/ling/DRS_ling
DATA_DIR=$BASE/datasets/syn/varyV
BIN=$BASE/build/bin
OUT_DIR=$BASE/results/syn_ndrs_scalability_simple/varyV/job_${SLURM_JOB_ID:-manual}
SUMMARY=$OUT_DIR/summary.csv
THREADS=${SLURM_CPUS_PER_TASK:-32}
PER_EXE_TIMEOUT=${PER_EXE_TIMEOUT:-43200}

export OMP_NUM_THREADS=$THREADS
export GRB_LICENSE_FILE=${GRB_LICENSE_FILE:-/software/licenses/gurobi/gurobi.lic}
export LD_LIBRARY_PATH=/software/spackages_v0_21_prod/apps/linux-ubuntu22.04-zen2/gcc-13.2.0/gurobi-9.5.2-ed63g4pd2q5zfulyuexvruwzmzinkk3q/linux64/lib:${LD_LIBRARY_PATH:-}

if type module >/dev/null 2>&1; then
  module load gurobi/9.5.2-gcc-13.2.0
fi

mkdir -p "$OUT_DIR"
cd "$BASE"

PROGRAMS=(
  "SLP:SLPNDRS"
  "SNP:greedyPeelingNDRSParallel"
  "DPA:greedySinglePathsNDRSParallel"
  "ILP:altGurobiNDRS"
  "GCP:CGPNDRSParallel"
)

printf 'dataset,graph,method,program,status,objective,time_elapsed,wall_seconds,max_rss_kb,output_file,stdout_file\n' > "$SUMMARY"

for graph in "$DATA_DIR"/*.txt; do
  graph_name=$(basename "$graph" .txt)

  for item in "${PROGRAMS[@]}"; do
    method=${item%%:*}
    program=${item#*:}
    run_dir=$OUT_DIR/$graph_name/$method
    out=$run_dir/$program.out
    stdout=$run_dir/$program.stdout
    timefile=$run_dir/$program.time

    mkdir -p "$run_dir"
    echo "[$(date --iso-8601=seconds)] graph=$graph_name method=$method program=$program node=$(hostname)"

    /usr/bin/time -f 'wall_seconds=%e\nmax_rss_kb=%M' -o "$timefile" \
      timeout "$PER_EXE_TIMEOUT" "$BIN/$program.exe" -i "$graph" -o "$out" > "$stdout" 2>&1
    rc=$?

    if [[ $rc -eq 0 ]]; then
      status=ok
    elif [[ $rc -eq 124 ]]; then
      status=timeout
    else
      status=failed_$rc
    fi

    objective=$(awk -F': ' '/^ObjectiveValue:/ {print $2; exit}' "$out" 2>/dev/null || true)
    elapsed=$(awk -F': ' '/^TimeElapsed:/ {print $2; exit}' "$out" 2>/dev/null || true)
    wall=$(awk -F'=' '/^wall_seconds=/ {print $2; exit}' "$timefile" 2>/dev/null || true)
    rss=$(awk -F'=' '/^max_rss_kb=/ {print $2; exit}' "$timefile" 2>/dev/null || true)

    printf '"varyV","%s","%s","%s","%s","%s","%s","%s","%s","%s","%s"\n' \
      "$graph_name" "$method" "$program" "$status" "$objective" "$elapsed" "$wall" "$rss" "$out" "$stdout" >> "$SUMMARY"
  done
done

echo "summary: $SUMMARY"
