#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "configs" / "final_15_25_3seeds" / "surface_broad"
OUT.mkdir(parents=True, exist_ok=True)

SEEDS = [1234, 2234, 3234]
ROUNDS_LIST = [15, 25]
DISTANCE = 3
BASIS = "x"
PHYSICAL_PS = [0.001]

FAULT_STRENGTHS = [
    0.0001,
    0.0003,
    0.001,
    0.002,
    0.003,
    0.005,
    0.01,
    0.02,
    0.03,
    0.05,
]

SURFACE_ROLES = {
    "measurement_layer_readout_bias": {
        "role": "measurement_layer_readout_bias",
        "fault": {
            "mode": "before",
            "match_gates": ["M", "MR"],
            "noise_gate": "X_ERROR",
            "target_qubit": None,
        },
    },
    "reset_layer_flip": {
        "role": "reset_layer_flip",
        "fault": {
            "mode": "after",
            "match_gates": ["R", "RX"],
            "noise_gate": "X_ERROR",
            "target_qubit": None,
        },
    },
    "cnot_layer_depol2": {
        "role": "cnot_layer_depol2",
        "fault": {
            "mode": "after",
            "match_gates": ["CX"],
            "noise_gate": "DEPOLARIZE2",
            "target_qubit": None,
        },
    },
}


def base_config(seed: int) -> dict:
    return {
        "seed": seed,
        "sweep_physical_error_rate": True,
        "baseline_noise": {},
        "direct_metrics": {
            "enabled": True,
            "shots": 50000,
            "silent_weight_cutoff": 0,
            "max_autocorr_lag": 20,
        },
        "sinter": {
            "enabled": True,
            "num_workers": 4,
            "decoders": ["pymatching"],
            "max_shots": 200000,
            "max_errors": 2000,
        },
    }


def surface_base(rounds: int) -> dict:
    return {
        "sec_variant": "final_surface_stim_rotated",
        "family": "surface",
        "distance": DISTANCE,
        "rounds": rounds,
        "basis": BASIS,
        "physical_error_rates": PHYSICAL_PS,
    }


def baseline_exp(rounds: int) -> dict:
    exp = surface_base(rounds)
    exp["label"] = "baseline"
    exp["role"] = "none"
    return exp


def fault_exp(rounds: int, role_spec: dict, strength: float) -> dict:
    exp = surface_base(rounds)
    exp["label"] = "fault"
    exp["role"] = role_spec["role"]

    fault = dict(role_spec["fault"])
    fault["probability"] = strength
    exp["fault"] = fault
    return exp


def write_config(path: Path, seed: int, experiments: list[dict]) -> None:
    cfg = base_config(seed)
    cfg["experiments"] = experiments
    path.write_text(json.dumps(cfg, indent=2))
    print(f"Wrote {path}")


def main() -> None:
    for seed in SEEDS:
        seed_all = []

        for rounds in ROUNDS_LIST:
            round_all = [baseline_exp(rounds)]
            seed_all.append(baseline_exp(rounds))

            for role_name, role_spec in SURFACE_ROLES.items():
                role_exps = [baseline_exp(rounds)]

                for strength in FAULT_STRENGTHS:
                    fe = fault_exp(rounds, role_spec, strength)
                    role_exps.append(fe)
                    round_all.append(fe)
                    seed_all.append(fe)

                write_config(
                    OUT / f"seed{seed}_surface_d{DISTANCE}_r{rounds}_{role_name}_scan.json",
                    seed,
                    role_exps,
                )

            write_config(
                OUT / f"seed{seed}_surface_d{DISTANCE}_r{rounds}_all_role_scans.json",
                seed,
                round_all,
            )

        write_config(
            OUT / f"seed{seed}_surface_d{DISTANCE}_r15_r25_all_role_scans.json",
            seed,
            seed_all,
        )


if __name__ == "__main__":
    main()