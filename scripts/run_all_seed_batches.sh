#!/bin/bash

set -e

PROJECT_ROOT="$HOME/thesis-qec"

cd "$PROJECT_ROOT"
source .venv/bin/activate

mkdir -p logs

run_cfg () {
    local cfg="$1"

    echo ""
    echo "===================================================="
    echo "Running: $cfg"
    echo "===================================================="

    python scripts/run_experiment.py \
        --config "$cfg" \
        2>&1 | tee "logs/$(basename "$cfg" .json).log"
}

# ------------------------
# Seed 2234
# ------------------------

run_cfg configs/final_15_25_3seeds/shor_steane/seed2234_shor_steane_r15_r25_all_scans.json

run_cfg configs/final_15_25_3seeds/surface_broad/seed2234_surface_d3_r15_r25_all_role_scans.json

run_cfg configs/final_15_25_3seeds/surface_precise/seed2234_surface_d3_r15_r25_precise_all_scans.json


# ------------------------
# Seed 3234
# ------------------------

run_cfg configs/final_15_25_3seeds/shor_steane/seed3234_shor_steane_r15_r25_all_scans.json

run_cfg configs/final_15_25_3seeds/surface_broad/seed3234_surface_d3_r15_r25_all_role_scans.json

run_cfg configs/final_15_25_3seeds/surface_precise/seed3234_surface_d3_r15_r25_precise_all_scans.json


echo ""
echo "All runs complete."