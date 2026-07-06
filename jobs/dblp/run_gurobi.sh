#!/bin/bash
#SBATCH --job-name=dblp_gurobi
#SBATCH --partition=long_cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=128
#SBATCH --exclusive
#SBATCH --mem=900G
#SBATCH --time=3-00:00:00
#SBATCH --output=/scratch/prj/proj_loukides/ling/DRS_ling/jobs/dblp/run_gurobi_%j.log

module load gurobi/9.5.2-gcc-13.2.0
BASE=/scratch/prj/proj_loukides/ling/DRS_ling
INPUT=$BASE/datasets/dblp/processed/dblp_4layer_topic_knb_drs_local.txt
OUT=$BASE/results/dblp
mkdir -p $OUT

$BASE/build/bin/altGurobiNDRS.exe -i $INPUT -o $OUT/altGurobiNDRS.txt
$BASE/build/bin/altGurobiPDRS.exe -i $INPUT -o $OUT/altGurobiPDRS.txt
