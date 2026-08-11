#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DATASET="${1:-$ROOT/data/electricityloaddiagrams20112014.zip}"
OUTPUT="${2:-$ROOT/outputs/full_run}"
if [[ ! -f "$DATASET" ]]; then
  echo "Dataset not found: $DATASET" >&2
  echo "Place the UCI ZIP under data/ or pass its path as the first argument." >&2
  exit 2
fi
cd "$ROOT"
export PYTHONPATH="$ROOT/src${PYTHONPATH:+:$PYTHONPATH}"
export MPLCONFIGDIR="${MPLCONFIGDIR:-/tmp/tsg_ami_mplconfig}"
mkdir -p "$MPLCONFIGDIR" "$OUTPUT"
python scripts/run_ami_publication_batched.py \
  --dataset "$DATASET" \
  --output "$OUTPUT/base" \
  --start 2014-01-01 --end 2014-01-31 \
  --populations 50 100 500 1000 5000 10000 \
  --bits 2048 3072 \
  --batches 3 --repetitions-per-batch 10 --warmups 5
python scripts/generate_publication_analysis.py \
  --input "$OUTPUT/base" --output "$OUTPUT/base/analysis"
python scripts/run_complete_issuance.py \
  --output "$OUTPUT/complete_issuance" \
  --populations 50 100 500 1000 5000 10000 \
  --bits 2048 3072 --repetitions 30 --warmups 5
python scripts/compute_bootstrap_ci.py \
  --input "$OUTPUT/complete_issuance/complete_issuance_raw.csv" \
  --output "$OUTPUT/complete_issuance/complete_issuance_bootstrap_ci.csv"
python scripts/generate_figures.py \
  --raw "$OUTPUT/complete_issuance/complete_issuance_raw.csv" \
  --summary "$OUTPUT/complete_issuance/complete_issuance_summary.csv" \
  --core-summary "$OUTPUT/base/online_latency_summary.csv" \
  --output "$OUTPUT/complete_issuance/figures"
echo "Full experiment complete: $OUTPUT"
