#!/bin/bash
#SBATCH --job-name=ndrs_struct_pref_v2
#SBATCH --partition=interruptible_cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=60
#SBATCH --mem=200G
#SBATCH --time=12:00:00
#SBATCH --output=jobs/syn/benchmark_structural_preference_ndrs_snp_dpa_v2_%j.log

export DATA_DIR=/cephfs/volumes/hpc_data_prj/proj_loukides/bde7318a-93a3-4cd6-90a4-9007857ac4ea/ling/DRS_ling/datasets/syn/structuralPreference_v2
export OUT_DIR=/cephfs/volumes/hpc_data_prj/proj_loukides/bde7318a-93a3-4cd6-90a4-9007857ac4ea/ling/DRS_ling/results/syn_structural_preference_ndrs_snp_dpa_v2
export PER_EXE_TIMEOUT=7200

exec bash /cephfs/volumes/hpc_data_prj/proj_loukides/bde7318a-93a3-4cd6-90a4-9007857ac4ea/ling/DRS_ling/jobs/syn/benchmark_structural_preference_ndrs_snp_dpa.sh
