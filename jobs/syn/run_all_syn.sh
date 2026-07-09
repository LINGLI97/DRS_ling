#!/bin/bash
#SBATCH --job-name=syn_all
#SBATCH --partition=cpu
#SBATCH --qos=public_cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=120
#SBATCH --exclusive
#SBATCH --time=2-00:00:00
#SBATCH --output=/scratch/prj/proj_loukides/ling/DRS_ling/jobs/syn/run_all_syn_%j.log

module load gurobi/9.5.2-gcc-13.2.0

BASE=/scratch/prj/proj_loukides/ling/DRS_ling
BIN=$BASE/build/bin
DATA=$BASE/datasets/syn
RESULTS=$BASE/results/syn
LOGS=$BASE/jobs/syn/logs

export OMP_NUM_THREADS=$SLURM_CPUS_PER_TASK

# altGurobiNDRS/PDRS are intentionally excluded (unbounded up to 24h each per
# run, excluded by request rather than to fit walltime this time).
#
# Kept the smallest-dataset-first, riskiest-executable-last ordering from the
# interruptible_cpu attempt (job 35469306, preempted after 94/340 runs) as a
# safety net, even though this submission uses the non-preemptible `cpu`
# partition with a 2-day budget.
EXES=(
    baseLinePickEverythingNDRS
    baseLinePickEverythingPDRS
    dynSinglePathNDRS
    dynSinglePathPDRS
    dynSinglePathNDRSParallel
    dynSinglePathPDRSParallel
    greedySinglePathsNDRS
    greedySinglePathsPDRS
    greedySinglePathsNDRSParallel
    greedySinglePathsPDRSParallel
    SLPNDRS
    SLPPDRS
    CGPNDRS
    CGPPDRS
    greedyPeelingNDRS
    greedyPeelingPDRS
    CGPNDRSParallel
    CGPPDRSParallel
    greedyPeelingNDRSParallel
    greedyPeelingPDRSParallel
)

# Process datasets smallest-file-first so a walltime cutoff still leaves the
# largest number of completed runs across the sweep.
mapfile -t DATASETS < <(find "$DATA" -name '*.txt' -printf '%s %p\n' | sort -n | cut -d' ' -f2-)

echo "Total datasets: ${#DATASETS[@]}, executables per dataset: ${#EXES[@]}, total runs: $((${#DATASETS[@]} * ${#EXES[@]}))"

for INPUT in "${DATASETS[@]}"; do
    subdir=$(basename "$(dirname "$INPUT")")
    name=$(basename "$INPUT" .txt)

    OUT="$RESULTS/$subdir/$name"
    LOG="$LOGS/$subdir/$name"
    mkdir -p "$OUT" "$LOG"

    for exe in "${EXES[@]}"; do
        outfile="$OUT/$exe.txt"
        logfile="$LOG/$exe.log"
        {
            echo "=== START $(date -Iseconds) ==="
            echo "exe: $BIN/$exe.exe"
            echo "input: $INPUT"
            echo "output: $outfile"
            "$BIN/$exe.exe" -i "$INPUT" -o "$outfile"
            echo "exit_code: $?"
            echo "=== END $(date -Iseconds) ==="
        } > "$logfile" 2>&1
    done
done
