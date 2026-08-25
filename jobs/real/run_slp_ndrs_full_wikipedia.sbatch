#!/bin/bash
#SBATCH --job-name=slp_ndrs_wiki
#SBATCH --partition=interruptible_cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=64G
#SBATCH --time=1-00:00:00
#SBATCH --output=/scratch/prj/proj_loukides/ling/DRS_ling/jobs/real/run_slp_ndrs_full_wikipedia_%j.log

export DATASET_KEY=wikipedia
exec /scratch/prj/proj_loukides/ling/DRS_ling/jobs/real/run_slp_ndrs_full_runner.sh
