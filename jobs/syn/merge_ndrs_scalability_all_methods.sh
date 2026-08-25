#!/bin/bash
set -euo pipefail

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
BASE=${PROJECT_BASE:-$(cd "$SCRIPT_DIR/../.." && pwd)}
RESULT_ROOT=${RESULT_ROOT:-$BASE/results/syn_ndrs_scalability_all_methods}
JOB_ID=${1:-}

if [[ -z "$JOB_ID" ]]; then
  echo "Usage: $0 <job_id>"
  echo "Example: $0 35999999"
  exit 1
fi

JOB_DIR=$RESULT_ROOT/job_$JOB_ID
OUT=$JOB_DIR/summary_all.csv

if [[ ! -d "$JOB_DIR" ]]; then
  echo "Missing job directory: $JOB_DIR"
  exit 1
fi

mapfile -t SUMMARIES < <(find "$JOB_DIR" -mindepth 3 -maxdepth 3 -type f -name summary.csv | sort)
if [[ ${#SUMMARIES[@]} -eq 0 ]]; then
  echo "No per-graph summary.csv files found under $JOB_DIR"
  exit 1
fi

head -n 1 "${SUMMARIES[0]}" > "$OUT"
for summary in "${SUMMARIES[@]}"; do
  tail -n +2 "$summary" >> "$OUT"
done

echo "merged: $OUT"
echo "rows: $(( $(wc -l < "$OUT") - 1 ))"
