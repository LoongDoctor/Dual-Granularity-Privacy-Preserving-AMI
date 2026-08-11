#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
export PYTHONPATH="$ROOT/src${PYTHONPATH:+:$PYTHONPATH}"
export MPLCONFIGDIR="${MPLCONFIGDIR:-/tmp/tsg_ami_mplconfig}"
mkdir -p "$MPLCONFIGDIR" "$ROOT/outputs/quick_demo"
python scripts/check_environment.py
python -m pytest -q tests
python scripts/run_complete_issuance.py --quick --output outputs/quick_demo/complete_issuance
python scripts/compute_bootstrap_ci.py \
  --input outputs/quick_demo/complete_issuance/complete_issuance_raw.csv \
  --output outputs/quick_demo/complete_issuance/complete_issuance_bootstrap_ci.csv \
  --resamples 200
python scripts/generate_figures.py \
  --raw outputs/quick_demo/complete_issuance/complete_issuance_raw.csv \
  --summary outputs/quick_demo/complete_issuance/complete_issuance_summary.csv \
  --core-summary results/reference_run/online_latency_summary.csv \
  --output outputs/quick_demo/figures
echo "Quick demo complete: $ROOT/outputs/quick_demo"
