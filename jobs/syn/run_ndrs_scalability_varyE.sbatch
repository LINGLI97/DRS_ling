#!/bin/bash
#SBATCH --job-name=ndrs_varyE
#SBATCH --partition=cpu
#SBATCH --qos=public_cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=32
#SBATCH --exclusive
#SBATCH --mem=512G
#SBATCH --time=2-00:00:00
#SBATCH --output=jobs/syn/run_ndrs_scalability_varyE_%j.log

BASE=/cephfs/volumes/hpc_data_prj/proj_loukides/bde7318a-93a3-4cd6-90a4-9007857ac4ea/ling/DRS_ling
DATA_DIR=$BASE/datasets/syn/varyE
BIN=$BASE/build/bin
OUT_DIR=$BASE/results/syn_ndrs_scalability_simple/varyE/job_${SLURM_JOB_ID}
TIMEOUT=43200

export OMP_NUM_THREADS=${SLURM_CPUS_PER_TASK:-32}
export GRB_LICENSE_FILE=/software/licenses/gurobi/gurobi.lic
export LD_LIBRARY_PATH=/software/spackages_v0_21_prod/apps/linux-ubuntu22.04-zen2/gcc-13.2.0/gurobi-9.5.2-ed63g4pd2q5zfulyuexvruwzmzinkk3q/linux64/lib:${LD_LIBRARY_PATH}

module load gurobi/9.5.2-gcc-13.2.0

cd "$BASE"
mkdir -p "$OUT_DIR"

for graph in "$DATA_DIR"/*.txt; do
  name=$(basename "$graph" .txt)
  mkdir -p "$OUT_DIR/$name"

  echo "[$(date)] $name SLP"
  timeout "$TIMEOUT" "$BIN/SLPNDRS.exe" -i "$graph" -o "$OUT_DIR/$name/SLPNDRS.out" > "$OUT_DIR/$name/SLPNDRS.log" 2>&1

  echo "[$(date)] $name SNP"
  timeout "$TIMEOUT" "$BIN/greedyPeelingNDRSParallel.exe" -i "$graph" -o "$OUT_DIR/$name/greedyPeelingNDRSParallel.out" > "$OUT_DIR/$name/greedyPeelingNDRSParallel.log" 2>&1

  echo "[$(date)] $name DPA"
  timeout "$TIMEOUT" "$BIN/greedySinglePathsNDRSParallel.exe" -i "$graph" -o "$OUT_DIR/$name/greedySinglePathsNDRSParallel.out" > "$OUT_DIR/$name/greedySinglePathsNDRSParallel.log" 2>&1

  echo "[$(date)] $name ILP"
  timeout "$TIMEOUT" "$BIN/altGurobiNDRS.exe" -i "$graph" -o "$OUT_DIR/$name/altGurobiNDRS.out" > "$OUT_DIR/$name/altGurobiNDRS.log" 2>&1

  echo "[$(date)] $name GCP"
  timeout "$TIMEOUT" "$BIN/CGPNDRSParallel.exe" -i "$graph" -o "$OUT_DIR/$name/CGPNDRSParallel.out" > "$OUT_DIR/$name/CGPNDRSParallel.log" 2>&1
done

echo "done: $OUT_DIR"
