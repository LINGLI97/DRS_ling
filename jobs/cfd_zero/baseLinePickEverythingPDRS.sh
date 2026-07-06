#!/bin/bash
#SBATCH --job-name=cfd_zero_baseLinePickEverythingPDRS
#SBATCH --partition=interruptible_cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=300G
#SBATCH --time=1-00:00:00
#SBATCH --output=/scratch/prj/proj_loukides/ling/DRS_ling/jobs/cfd_zero/baseLinePickEverythingPDRS_%j.log

module load gurobi/9.5.2-gcc-13.2.0
mkdir -p /scratch/prj/proj_loukides/ling/DRS_ling/results/cfd_zero
/scratch/prj/proj_loukides/ling/DRS_ling/build/bin/baseLinePickEverythingPDRS.exe -i /scratch/prj/proj_loukides/ling/DRS_ling/datasets/CFD/cfd_three_layers_zero.txt -o /scratch/prj/proj_loukides/ling/DRS_ling/results/cfd_zero/baseLinePickEverythingPDRS.txt
