#!/bin/bash
#SBATCH --job-name=xblock_greedySinglePathsNDRS
#SBATCH --partition=cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=120G
#SBATCH --time=2-00:00:00
#SBATCH --output=/scratch/prj/proj_loukides/ling/DRS_ling/jobs/xblock/greedySinglePathsNDRS_%j.log

module load gurobi/9.5.2-gcc-13.2.0
mkdir -p /scratch/prj/proj_loukides/ling/DRS_ling/results/xblock
/scratch/prj/proj_loukides/ling/DRS_ling/build/bin/greedySinglePathsNDRS.exe -i /scratch/prj/proj_loukides/ling/DRS_ling/datasets/XBlock-ETH/processed/xblock_eth_k4_knb_amount_ndrs_local.txt -o /scratch/prj/proj_loukides/ling/DRS_ling/results/xblock/greedySinglePathsNDRS.txt
