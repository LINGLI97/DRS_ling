#!/bin/bash
#SBATCH --job-name=drs_profile_other
#SBATCH --partition=interruptible_cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=32
#SBATCH --exclusive
#SBATCH --mem=60G
#SBATCH --time=02:00:00
#SBATCH --output=/scratch/prj/proj_loukides/ling/DRS_ling/jobs/syn/profile_other_methods_large_%j.log

set -u

module load gurobi/9.5.2-gcc-13.2.0

BASE=/scratch/prj/proj_loukides/ling/DRS_ling
INPUT=$BASE/datasets/syn/varyEdges/graph_E00500000.txt
OUT_DIR=$BASE/results/syn_other_profile/job_${SLURM_JOB_ID}
SUMMARY=$OUT_DIR/summary.csv

export OMP_NUM_THREADS=$SLURM_CPUS_PER_TASK
export LD_LIBRARY_PATH=/software/spackages_v0_21_prod/apps/linux-ubuntu22.04-zen2/gcc-13.2.0/gurobi-9.5.2-ed63g4pd2q5zfulyuexvruwzmzinkk3q/linux64/lib:${LD_LIBRARY_PATH:-}

cd "$BASE"
mkdir -p "$OUT_DIR"

{
  echo "job_id,$SLURM_JOB_ID"
  echo "node,$(hostname)"
  echo "cpus_per_task,$SLURM_CPUS_PER_TASK"
  echo "omp_num_threads,$OMP_NUM_THREADS"
  echo "input,$INPUT"
  awk 'NR==2{layers=$1} NR==3{nodes=0; for(i=1;i<=NF;i++) nodes+=$i} NR==4{edges=$1; print "graph_layers,"layers"\ngraph_nodes,"nodes"\ngraph_edges,"edges; exit}' "$INPUT"
  echo "git_branch,$(git -C "$BASE" branch --show-current)"
  echo "git_commit,$(git -C "$BASE" rev-parse --short HEAD)"
} > "$OUT_DIR/job_metadata.csv"

printf 'executable,status,objective,time_elapsed,completed_before_max_time,nr_nodes,wall_seconds,max_rss_kb,output_file,stdout_file\n' > "$SUMMARY"

csv_escape() {
  local value=${1:-}
  value=${value//\"/\"\"}
  printf '"%s"' "$value"
}

run_one() {
  local profile_env=$1
  local name=$2
  local exe=$BASE/build/bin/${name}.exe
  local out=$OUT_DIR/${name}.out
  local stdout=$OUT_DIR/${name}.stdout
  local timefile=$OUT_DIR/${name}.time
  local rc status objective elapsed completed nr_nodes wall rss
  rm -f "$out" "$stdout" "$timefile"

  echo "[$(date --iso-8601=seconds)] running $name with $profile_env on $(hostname)"
  /usr/bin/time -f 'wall_seconds=%e\nmax_rss_kb=%M' -o "$timefile" \
    env "$profile_env=1" timeout 1800 "$exe" -i "$INPUT" -o "$out" > "$stdout" 2>&1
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
    csv_escape "$name"; printf ','
    csv_escape "$status"; printf ','
    csv_escape "$objective"; printf ','
    csv_escape "$elapsed"; printf ','
    csv_escape "$completed"; printf ','
    csv_escape "$nr_nodes"; printf ','
    csv_escape "$wall"; printf ','
    csv_escape "$rss"; printf ','
    csv_escape "$out"; printf ','
    csv_escape "$stdout"; printf '\n'
  } >> "$SUMMARY"
}

for name in \
  greedySinglePathsPDRS \
  greedySinglePathsPDRSParallel \
  greedySinglePathsNDRS \
  greedySinglePathsNDRSParallel
do
  run_one DRS_PROFILE_GREEDY_PATHS "$name"
done

for name in \
  CGPPDRS \
  CGPPDRSParallel \
  CGPNDRS \
  CGPNDRSParallel
do
  run_one DRS_PROFILE_CGP "$name"
done

echo "summary: $SUMMARY"
cat "$SUMMARY"
