#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "configs" / "final_generated"
OUT.mkdir(parents=True, exist_ok=True)

FAULT_STRENGTHS = [0.0003, 0.001, 0.003, 0.01, 0.03]

BASE_CONFIG = {
    "seed": 1234,
    "sweep_physical_error_rate": True,
    "baseline_noise": {},
    "direct_metrics": {
        "enabled": True,
        "shots": 50000,
        "silent_weight_cutoff": 0,
        "max_autocorr_lag": 20
    },
    "sinter": {
        "enabled": True,
        "num_workers": 4,
        "decoders": ["pymatching"],
        "max_shots": 200000,
        "max_errors": 2000
    }
}


SURFACE_BASE = {
    "sec_variant": "final_surface_stim_rotated",
    "family": "surface",
    "distance": 3,
    "rounds": 15,
    "basis": "x",
    "physical_error_rates": [0.001]
}


SURFACE_ROLES = {
    "measurement_layer_readout_bias": {
        "role": "measurement_layer_readout_bias",
        "fault": {
            "mode": "before",
            "match_gates": ["M", "MR"],
            "noise_gate": "X_ERROR",
            "target_qubit": None
        }
    },
    "reset_layer_flip": {
        "role": "reset_layer_flip",
        "fault": {
            "mode": "after",
            "match_gates": ["R", "RX"],
            "noise_gate": "X_ERROR",
            "target_qubit": None
        }
    },
    "cnot_layer_depol2": {
        "role": "cnot_layer_depol2",
        "fault": {
            "mode": "after",
            "match_gates": ["CX"],
            "noise_gate": "DEPOLARIZE2",
            "target_qubit": None
        }
    }
}


def baseline_experiment() -> dict:
    exp = dict(SURFACE_BASE)
    exp["label"] = "baseline"
    exp["role"] = "none"
    return exp


def fault_experiment(role_spec: dict, probability: float) -> dict:
    exp = dict(SURFACE_BASE)
    exp["label"] = "fault"
    exp["role"] = role_spec["role"]

    fault = dict(role_spec["fault"])
    fault["probability"] = probability
    exp["fault"] = fault

    return exp


def write_config(path: Path, experiments: list[dict]) -> None:
    cfg = dict(BASE_CONFIG)
    cfg["experiments"] = experiments
    path.write_text(json.dumps(cfg, indent=2))
    print(f"Wrote {path}")


def main() -> None:
    # Individual baseline config.
    baseline = [baseline_experiment()]
    write_config(OUT / "surface_baseline.json", baseline)

    # Individual role configs.
    all_role_experiments = [baseline_experiment()]

    for role_name, role_spec in SURFACE_ROLES.items():
        experiments = [baseline_experiment()]

        for p_fault in FAULT_STRENGTHS:
            fault_exp = fault_experiment(
                role_spec=role_spec,
                probability=p_fault,
            )
            experiments.append(fault_exp)
            all_role_experiments.append(fault_exp)

        write_config(OUT / f"surface_{role_name}_scan.json", experiments)

    # Combined all-role config with only one baseline.
    write_config(OUT / "surface_all_role_scans.json", all_role_experiments)


if __name__ == "__main__":
    main()