# QEC Thesis Experiment Scaffold

This repository is a starting point for simulating repeated syndrome extraction with Stim, PyMatching, and sinter.

It supports:

- repetition-code sanity checks, distance 3 and 5;
- generic CSS-style syndrome-extraction circuits for Shor [[9,1,3]] and Steane [[7,1,3]];
- Stim-generated rotated surface-code memory circuits;
- baseline random circuit-level noise;
- localized systematic fault injection for the custom CSS circuits;
- simple text-based injection helpers for generated surface-code circuits;
- sinter logical-error-rate sweeps;
- direct detector-stream metrics: detector rates, autocorrelation, silent failure rate, and decoder mismatch penalty.

## Install

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip setuptools wheel
pip install -r requirements.txt
```

## Quick validation

```bash
python scripts/validate_stack.py
```

## Run a small sweep

```bash
python scripts/run_experiment.py --config configs/quick_start.json
```

Outputs are written into `results/` and circuits into `circuits/`.
