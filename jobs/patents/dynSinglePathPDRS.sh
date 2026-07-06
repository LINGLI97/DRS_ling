#!/bin/bash
#SBATCH --job-name=patents_dynSinglePathPDRS
#SBATCH --partition=interruptible_cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=300G
#SBATCH --time=1-00:00:00
#SBATCH --output=/scratch/prj/proj_loukides/ling/DRS_ling/jobs/patents/dynSinglePathPDRS_%j.log

module load gurobi/9.5.2-gcc-13.2.0
mkdir -p /scratch/prj/proj_loukides/ling/DRS_ling/results/patents
/scratch/prj/proj_loukides/ling/DRS_ling/build/bin/dynSinglePathPDRS.exe -i /scratch/prj/proj_loukides/ling/DRS_ling/datasets/Patents/processed/patents_k4_knb_log-citations_ndrs_local.txt -o /scratch/prj/proj_loukides/ling/DRS_ling/results/patents/dynSinglePathPDRS.txt
