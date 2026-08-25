#!/bin/bash
#SBATCH --job-name=slp_ndrs_dblp
#SBATCH --partition=interruptible_cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=900G
#SBATCH --time=1-00:00:00
#SBATCH --output=/scratch/prj/proj_loukides/ling/DRS_ling/jobs/real/run_slp_ndrs_full_dblp_%j.log

export DATASET_KEY=dblp
exec /scratch/prj/proj_loukides/ling/DRS_ling/jobs/real/run_slp_ndrs_full_runner.sh
