#!/bin/bash
#SBATCH --job-name=wiki_baseLinePickEverythingPDRS
#SBATCH --partition=interruptible_cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=300G
#SBATCH --time=1-00:00:00
#SBATCH --output=/scratch/prj/proj_loukides/ling/DRS_ling/jobs/wikipedia/baseLinePickEverythingPDRS_%j.log

module load gurobi/9.5.2-gcc-13.2.0
mkdir -p /scratch/prj/proj_loukides/ling/DRS_ling/results/wikipedia
/scratch/prj/proj_loukides/ling/DRS_ling/build/bin/baseLinePickEverythingPDRS.exe -i /scratch/prj/proj_loukides/ling/DRS_ling/datasets/Wikipedia_Clickstream/processed/clickstream_k5_knb_clicks_ndrs_local.txt -o /scratch/prj/proj_loukides/ling/DRS_ling/results/wikipedia/baseLinePickEverythingPDRS.txt
