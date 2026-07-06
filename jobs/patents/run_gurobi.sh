#!/bin/bash
#SBATCH --job-name=patents_gurobi
#SBATCH --partition=cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=128
#SBATCH --exclusive
#SBATCH --mem=900G
#SBATCH --time=2-00:00:00
#SBATCH --output=/scratch/prj/proj_loukides/ling/DRS_ling/jobs/patents/run_gurobi_%j.log

module load gurobi/9.5.2-gcc-13.2.0
BASE=/scratch/prj/proj_loukides/ling/DRS_ling
INPUT=$BASE/datasets/Patents/processed/patents_k4_knb_log-citations_ndrs_local.txt
OUT=$BASE/results/patents
mkdir -p $OUT

$BASE/build/bin/altGurobiNDRS.exe -i $INPUT -o $OUT/altGurobiNDRS.txt
$BASE/build/bin/altGurobiPDRS.exe -i $INPUT -o $OUT/altGurobiPDRS.txt
