#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "configs" / "final_15_25_3seeds" / "shor_steane"
OUT.mkdir(parents=True, exist_ok=True)

SEEDS = [1234, 2234, 3234]
ROUNDS_LIST = [15, 25]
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

DIRECT_SHOTS = 50000
SINTER_MAX_SHOTS = 200000
SINTER_MAX_ERRORS = 2000


FAULT_ROLES_BY_CODE = {
    "shor": {
        "ancilla_measurement_z12": {
            "role": "ancilla_measurement:z12",
            "fault": {
                "role": "ancilla_measurement:z12",
                "pauli": "X",
                "mode": "before",
                "require_match": True,
            },
        },
        "ancilla_reset_z12": {
            "role": "ancilla_reset:z12",
            "fault": {
                "role": "ancilla_reset:z12",
                "pauli": "X",
                "mode": "after",
                "require_match": True,
            },
        },
        "coupling_z12_step01": {
            "role": "data_ancilla_coupling:z12:step01",
            "fault": {
                "role": "data_ancilla_coupling:z12",
                "role_contains": "step01",
                "noise_gate": "DEPOLARIZE2",
                "mode": "after",
                "require_match": True,
            },
        },
    },
    "steane": {
        "ancilla_measurement_z4567": {
            "role": "ancilla_measurement:z4567",
            "fault": {
                "role": "ancilla_measurement:z4567",
                "pauli": "X",
                "mode": "before",
                "require_match": True,
            },
        },
        "ancilla_reset_z4567": {
            "role": "ancilla_reset:z4567",
            "fault": {
                "role": "ancilla_reset:z4567",
                "pauli": "X",
                "mode": "after",
                "require_match": True,
            },
        },
        "coupling_z4567_step02": {
            "role": "data_ancilla_coupling:z4567:step02",
            "fault": {
                "role": "data_ancilla_coupling:z4567",
                "role_contains": "step02",
                "noise_gate": "DEPOLARIZE2",
                "mode": "after",
                "require_match": True,
            },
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
            "shots": DIRECT_SHOTS,
            "silent_weight_cutoff": 0,
            "max_autocorr_lag": 20,
        },
        "sinter": {
            "enabled": True,
            "num_workers": 4,
            "decoders": ["pymatching"],
            "max_shots": SINTER_MAX_SHOTS,
            "max_errors": SINTER_MAX_ERRORS,
        },
    }


def code_spec(code_name: str, rounds: int) -> dict:
    if code_name == "shor":
        return {
            "family": "shor",
            "sec_variant": "final_shor_liou_lai_shared_flag",
            "template_path": f"circuits/final_sec_templates/shor_liou_lai_shared_flag_z_memory_r{rounds}.stim",
            "rounds": rounds,
            "basis": "z",
            "physical_error_rates": PHYSICAL_PS,
        }

    if code_name == "steane":
        return {
            "family": "steane",
            "sec_variant": "final_steane_reichardt_flagged",
            "template_path": f"circuits/final_sec_templates/steane_reichardt_flagged_z_memory_r{rounds}.stim",
            "rounds": rounds,
            "basis": "z",
            "physical_error_rates": PHYSICAL_PS,
        }

    raise ValueError(code_name)


def baseline_exp(code: dict) -> dict:
    exp = dict(code)
    exp["label"] = "baseline"
    exp["role"] = "none"
    return exp


def fault_exp(code: dict, role_spec: dict, strength: float) -> dict:
    exp = dict(code)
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
            round_all = []

            for code_name in ["shor", "steane"]:
                code = code_spec(code_name, rounds)
                base = baseline_exp(code)

                round_all.append(base)
                seed_all.append(base)

                for role_name, role_spec in FAULT_ROLES_BY_CODE[code_name].items():
                    role_exps = [baseline_exp(code)]

                    for strength in FAULT_STRENGTHS:
                        fe = fault_exp(code, role_spec, strength)
                        role_exps.append(fe)
                        round_all.append(fe)
                        seed_all.append(fe)

                    write_config(
                        OUT / f"seed{seed}_{code_name}_r{rounds}_{role_name}_scan.json",
                        seed,
                        role_exps,
                    )

            write_config(
                OUT / f"seed{seed}_shor_steane_r{rounds}_all_scans.json",
                seed,
                round_all,
            )

        write_config(
            OUT / f"seed{seed}_shor_steane_r15_r25_all_scans.json",
            seed,
            seed_all,
        )


if __name__ == "__main__":
    main()