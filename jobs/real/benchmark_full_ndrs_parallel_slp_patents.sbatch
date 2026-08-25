#!/bin/bash
#SBATCH --job-name=drs_full_ndrs_pat
#SBATCH --partition=interruptible_cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=32
#SBATCH --mem=200G
#SBATCH --time=1-00:00:00
#SBATCH --output=/scratch/prj/proj_loukides/ling/DRS_ling/jobs/real/benchmark_full_ndrs_parallel_slp_patents_%j.log

export DATASET_KEY=patents
exec /scratch/prj/proj_loukides/ling/DRS_ling/jobs/real/benchmark_full_ndrs_parallel_slp_runner.sh
