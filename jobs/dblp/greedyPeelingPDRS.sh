#!/bin/bash
#SBATCH --job-name=dblp_greedyPeelingPDRS
#SBATCH --partition=interruptible_cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=1000G
#SBATCH --time=1-00:00:00
#SBATCH --output=/scratch/prj/proj_loukides/ling/DRS_ling/jobs/dblp/greedyPeelingPDRS_%j.log

module load gurobi/9.5.2-gcc-13.2.0
mkdir -p /scratch/prj/proj_loukides/ling/DRS_ling/results/dblp
/scratch/prj/proj_loukides/ling/DRS_ling/build/bin/greedyPeelingPDRS.exe -i /scratch/prj/proj_loukides/ling/DRS_ling/datasets/dblp/processed/dblp_4layer_topic_knb_drs_local.txt -o /scratch/prj/proj_loukides/ling/DRS_ling/results/dblp/greedyPeelingPDRS.txt
