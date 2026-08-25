#!/bin/bash
#SBATCH --job-name=ndrs_global_density
#SBATCH --partition=interruptible_cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=32
#SBATCH --mem=64G
#SBATCH --time=12:00:00
#SBATCH --output=/scratch/prj/proj_loukides/ling/DRS_ling/jobs/syn/benchmark_global_density_ndrs_snp_dpa_%j.log

exec bash /scratch/prj/proj_loukides/ling/DRS_ling/jobs/syn/benchmark_global_density_ndrs_snp_dpa.sh
