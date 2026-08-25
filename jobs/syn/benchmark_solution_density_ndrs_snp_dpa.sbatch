#!/bin/bash
#SBATCH --job-name=ndrs_density_snp_dpa
#SBATCH --partition=interruptible_cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=32
#SBATCH --mem=32G
#SBATCH --time=02:00:00
#SBATCH --output=/scratch/prj/proj_loukides/ling/DRS_ling/jobs/syn/benchmark_solution_density_ndrs_snp_dpa_%j.log

exec /scratch/prj/proj_loukides/ling/DRS_ling/jobs/syn/benchmark_solution_density_ndrs_snp_dpa.sh
