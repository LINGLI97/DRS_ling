#!/bin/bash
#SBATCH --job-name=ndrs_struct_pref
#SBATCH --partition=interruptible_cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=60
#SBATCH --mem=200G
#SBATCH --time=08:00:00
#SBATCH --output=jobs/syn/benchmark_structural_preference_ndrs_snp_dpa_%j.log

exec bash /cephfs/volumes/hpc_data_prj/proj_loukides/bde7318a-93a3-4cd6-90a4-9007857ac4ea/ling/DRS_ling/jobs/syn/benchmark_structural_preference_ndrs_snp_dpa.sh
