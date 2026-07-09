#!/bin/bash
module load gurobi/9.5.2-gcc-13.2.0
BASE=/scratch/prj/proj_loukides/ling/DRS_ling
BIN=$BASE/build/bin
DATA=$BASE/datasets/syn/sparseHeavy
RESULTS=$BASE/results/syn/sparseHeavy
LOGS=$BASE/jobs/syn/logs/sparseHeavy

export OMP_NUM_THREADS=32

EXES=(
    baseLinePickEverythingNDRS
    baseLinePickEverythingPDRS
    SLPNDRS
    SLPPDRS
    dynSinglePathNDRS
    dynSinglePathPDRS
    dynSinglePathNDRSParallel
    dynSinglePathPDRSParallel
    greedySinglePathsNDRS
    greedySinglePathsPDRS
    greedySinglePathsNDRSParallel
    greedySinglePathsPDRSParallel
    CGPNDRS
    CGPPDRS
    CGPNDRSParallel
    CGPPDRSParallel
    greedyPeelingNDRS
    greedyPeelingPDRS
    greedyPeelingNDRSParallel
    greedyPeelingPDRSParallel
)

mapfile -t DATASETS < <(find "$DATA" -name '*.txt' -printf '%s %p\n' | sort -n | cut -d' ' -f2-)

echo "Total datasets: ${#DATASETS[@]}, executables per dataset: ${#EXES[@]}, total runs: $((${#DATASETS[@]} * ${#EXES[@]}))"

for INPUT in "${DATASETS[@]}"; do
    name=$(basename "$INPUT" .txt)
    OUT="$RESULTS/$name"
    LOG="$LOGS/$name"
    mkdir -p "$OUT" "$LOG"

    for exe in "${EXES[@]}"; do
        outfile="$OUT/$exe.txt"
        logfile="$LOG/$exe.log"
        if grep -q "=== END" "$logfile" 2>/dev/null; then
            continue
        fi
        {
            echo "=== START $(date -Iseconds) ==="
            echo "exe: $BIN/$exe.exe"
            echo "input: $INPUT"
            timeout 300 "$BIN/$exe.exe" -i "$INPUT" -o "$outfile"
            echo "exit_code: $?"
            echo "=== END $(date -Iseconds) ==="
        } > "$logfile" 2>&1
    done
    echo "done dataset: $name at $(date -Iseconds)"
done
