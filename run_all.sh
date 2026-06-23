#!/bin/bash

INPUT=./data/graphs/example/graph0000.txt
OUT=./data/reslts/example

mkdir -p "$OUT"

./build/bin/altGurobiNDRS.exe             -i $INPUT -o $OUT/altGurobiNDRS.txt
./build/bin/altGurobiPDRS.exe             -i $INPUT -o $OUT/altGurobiPDRS.txt
./build/bin/baseLinePickEverythingNDRS.exe -i $INPUT -o $OUT/baseLinePickEverythingNDRS.txt
./build/bin/baseLinePickEverythingPDRS.exe -i $INPUT -o $OUT/baseLinePickEverythingPDRS.txt
./build/bin/dynSinglePathNDRS.exe         -i $INPUT -o $OUT/dynSinglePathNDRS.txt
./build/bin/dynSinglePathPDRS.exe         -i $INPUT -o $OUT/dynSinglePathPDRS.txt
./build/bin/greedyPeelingNDRS.exe         -i $INPUT -o $OUT/greedyPeelingNDRS.txt
./build/bin/greedyPeelingPDRS.exe         -i $INPUT -o $OUT/greedyPeelingPDRS.txt
./build/bin/greedySinglePathsNDRS.exe     -i $INPUT -o $OUT/greedySinglePathsNDRS.txt
./build/bin/greedySinglePathsPDRS.exe     -i $INPUT -o $OUT/greedySinglePathsPDRS.txt
./build/bin/SLPNDRS.exe                   -i $INPUT -o $OUT/SLPNDRS.txt
./build/bin/SLPPDRS.exe                   -i $INPUT -o $OUT/SLPPDRS.txt
./build/bin/CGPPDRS.exe                   -i $INPUT -o $OUT/CGPPDRS.txt
./build/bin/CGPNDRS.exe                   -i $INPUT -o $OUT/CGPNDRS.txt
