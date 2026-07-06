#!/bin/bash
#SBATCH --job-name=dblp_sample_subgraph
#SBATCH --partition=interruptible_cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=32G
#SBATCH --time=02:00:00
#SBATCH --output=/scratch/prj/proj_loukides/ling/DRS_ling/jobs/dblp/sample_subgraph_%j.log

/scratch/prj/proj_loukides/ling/miniconda3/bin/python3 \
  /scratch/prj/proj_loukides/ling/DRS_ling/datasets/sample_subgraph.py \
  /scratch/prj/proj_loukides/ling/DRS_ling/datasets/dblp/processed/dblp_4layer_topic_knb_drs_local.txt \
  /scratch/prj/proj_loukides/ling/DRS_ling/datasets/dblp/dblp_sample \
  --V 1000 --n 500 --seed0 1
