#!/bin/bash
#SBATCH --job-name=wiki_all_pp
#SBATCH --partition=cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=128
#SBATCH --exclusive
#SBATCH --mem=900G
#SBATCH --time=2-00:00:00
#SBATCH --output=/scratch/prj/proj_loukides/ling/DRS_ling/jobs/wikipedia/run_all_pp_%j.log

module load gurobi/9.5.2-gcc-13.2.0
BASE=/scratch/prj/proj_loukides/ling/DRS_ling
INPUT=$BASE/datasets/Wikipedia_Clickstream/processed/clickstream_k5_knb_clicks_ndrs_local.txt
OUT=$BASE/results_pp/wikipedia
mkdir -p $OUT

$BASE/build/bin_pp/baseLinePickEverythingNDRS.exe -i $INPUT -o $OUT/baseLinePickEverythingNDRS.txt
$BASE/build/bin_pp/baseLinePickEverythingPDRS.exe -i $INPUT -o $OUT/baseLinePickEverythingPDRS.txt
$BASE/build/bin_pp/CGPNDRS.exe                    -i $INPUT -o $OUT/CGPNDRS.txt
$BASE/build/bin_pp/CGPPDRS.exe                    -i $INPUT -o $OUT/CGPPDRS.txt
$BASE/build/bin_pp/dynSinglePathNDRS.exe          -i $INPUT -o $OUT/dynSinglePathNDRS.txt
$BASE/build/bin_pp/dynSinglePathPDRS.exe          -i $INPUT -o $OUT/dynSinglePathPDRS.txt
$BASE/build/bin_pp/greedyPeelingNDRS.exe          -i $INPUT -o $OUT/greedyPeelingNDRS.txt
$BASE/build/bin_pp/greedyPeelingPDRS.exe          -i $INPUT -o $OUT/greedyPeelingPDRS.txt
$BASE/build/bin_pp/greedySinglePathsNDRS.exe      -i $INPUT -o $OUT/greedySinglePathsNDRS.txt
$BASE/build/bin_pp/greedySinglePathsPDRS.exe      -i $INPUT -o $OUT/greedySinglePathsPDRS.txt
$BASE/build/bin_pp/SLPNDRS.exe                    -i $INPUT -o $OUT/SLPNDRS.txt
$BASE/build/bin_pp/SLPPDRS.exe                    -i $INPUT -o $OUT/SLPPDRS.txt
