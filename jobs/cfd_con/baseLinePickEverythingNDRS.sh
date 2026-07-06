#!/bin/bash
#SBATCH --job-name=cfd_con_baseLinePickEverythingNDRS
#SBATCH --partition=interruptible_cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=300G
#SBATCH --time=1-00:00:00
#SBATCH --output=/scratch/prj/proj_loukides/ling/DRS_ling/jobs/cfd_con/baseLinePickEverythingNDRS_%j.log

module load gurobi/9.5.2-gcc-13.2.0
mkdir -p /scratch/prj/proj_loukides/ling/DRS_ling/results/cfd_con
/scratch/prj/proj_loukides/ling/DRS_ling/build/bin/baseLinePickEverythingNDRS.exe -i /scratch/prj/proj_loukides/ling/DRS_ling/datasets/CFD/cfd_three_layers_con_local.txt -o /scratch/prj/proj_loukides/ling/DRS_ling/results/cfd_con/baseLinePickEverythingNDRS.txt
