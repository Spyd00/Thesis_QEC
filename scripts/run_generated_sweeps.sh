#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

source .venv/bin/activate

mkdir -p logs

python scripts/generate_full_sweep_configs.py

for cfg in configs/generated/*.json; do
    name="$(basename "$cfg" .json)"
    stamp="$(date +%Y%m%d_%H%M%S)"
    log="logs/${name}_${stamp}.log"

    echo "============================================================"
    echo "Running $cfg"
    echo "Logging to $log"
    echo "============================================================"

    python scripts/run_experiment.py --config "$cfg" 2>&1 | tee "$log"
done