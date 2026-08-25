#!/bin/bash
set -euo pipefail

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
BASE=${PROJECT_BASE:-$(cd "$SCRIPT_DIR/../.." && pwd)}
DATA_ROOT=${DATA_ROOT:-$BASE/datasets/syn}
RESULT_ROOT=${RESULT_ROOT:-$BASE/results/syn_ndrs_scalability_all_methods}
ONLY_SWEEP=${ONLY_SWEEP:-}
STAMP=$(date +%Y%m%d_%H%M%S)
MANIFEST=$RESULT_ROOT/manifest_${STAMP}.txt

mkdir -p "$RESULT_ROOT"

if [[ -n "$ONLY_SWEEP" ]]; then
  find "$DATA_ROOT/$ONLY_SWEEP" -maxdepth 1 -type f -name '*.txt' | sort > "$MANIFEST"
else
  find "$DATA_ROOT/varyV" "$DATA_ROOT/varyE" "$DATA_ROOT/varyK" -maxdepth 1 -type f -name '*.txt' | sort > "$MANIFEST"
fi

N=$(sed '/^[[:space:]]*$/d' "$MANIFEST" | wc -l)
if [[ "$N" -eq 0 ]]; then
  echo "No graph files found under $DATA_ROOT"
  exit 1
fi

echo "manifest: $MANIFEST"
echo "graphs: $N"

sbatch \
  --array="1-$N" \
  --export=ALL,PROJECT_BASE="$BASE",DATA_ROOT="$DATA_ROOT",RESULT_ROOT="$RESULT_ROOT",MANIFEST="$MANIFEST" \
  "$SCRIPT_DIR/benchmark_ndrs_scalability_all_methods.sbatch"
