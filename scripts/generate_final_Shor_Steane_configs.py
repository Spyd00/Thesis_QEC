#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "configs" / "final_generated"
OUT.mkdir(parents=True, exist_ok=True)

FAULT_STRENGTHS = [0.0003, 0.001, 0.003, 0.01, 0.03]

# Optional high-strength debug configs.
SMOKE_FAULT_STRENGTHS = [0.5]

BASE = {
    "seed": 1234,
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


SMOKE_BASE = {
    "seed": 1234,
    "sweep_physical_error_rate": True,
    "baseline_noise": {},
    "direct_metrics": {
        "enabled": True,
        "shots": 5000,
        "silent_weight_cutoff": 0,
        "max_autocorr_lag": 10,
    },
    "sinter": {
        "enabled": False,
        "num_workers": 2,
        "decoders": ["pymatching"],
        "max_shots": 10000,
        "max_errors": 200,
    },
}


FINAL_CODES = {
    "shor": {
        "family": "shor",
        "sec_variant": "final_shor_liou_lai_shared_flag",
        "template_path": "circuits/final_sec_templates/shor_liou_lai_shared_flag_z_memory_r15.stim",
        "rounds": 15,
        "basis": "z",
    },
    "steane": {
        "family": "steane",
        "sec_variant": "final_steane_reichardt_flagged",
        "template_path": "circuits/final_sec_templates/steane_reichardt_flagged_z_memory_r15.stim",
        "rounds": 15,
        "basis": "z",
    },
}


# These roles must match the QEC_ROLE anchors in your final .stim templates.
#
# Important:
# The actual template tags include round information, e.g.
#
#   ancilla_measurement:z12:r0:Z_basis
#   ancilla_measurement:z12:r1:Z_basis
#
# Your final_sec_builders.py now supports prefix matching, so the config role
#
#   ancilla_measurement:z12
#
# matches all rounds.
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

        # Optional extra Shor checks, useful later for location comparison.
        "ancilla_measurement_z23": {
            "role": "ancilla_measurement:z23",
            "fault": {
                "role": "ancilla_measurement:z23",
                "pauli": "X",
                "mode": "before",
                "require_match": True,
            },
        },
        "ancilla_measurement_x123456": {
            "role": "ancilla_measurement:x123456",
            "fault": {
                # X-basis measurement is MX. A Z error before MX flips the outcome.
                "role": "ancilla_measurement:x123456",
                "pauli": "Z",
                "mode": "before",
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

        # Optional extra Steane checks, useful later for location comparison.
        "ancilla_measurement_z2367": {
            "role": "ancilla_measurement:z2367",
            "fault": {
                "role": "ancilla_measurement:z2367",
                "pauli": "X",
                "mode": "before",
                "require_match": True,
            },
        },
        "ancilla_measurement_z1357": {
            "role": "ancilla_measurement:z1357",
            "fault": {
                "role": "ancilla_measurement:z1357",
                "pauli": "X",
                "mode": "before",
                "require_match": True,
            },
        },
        "ancilla_measurement_x1357": {
            "role": "ancilla_measurement:x1357",
            "fault": {
                # X-basis measurement is MX. A Z error before MX flips the outcome.
                "role": "ancilla_measurement:x1357",
                "pauli": "Z",
                "mode": "before",
                "require_match": True,
            },
        },
    },
}


def baseline_experiment(code: dict, physical_p: float = 0.001) -> dict:
    return {
        "label": "baseline",
        "role": "none",
        "sec_variant": code["sec_variant"],
        "family": code["family"],
        "rounds": code["rounds"],
        "basis": code["basis"],
        "template_path": code["template_path"],
        "physical_error_rates": [physical_p],
    }


def fault_experiment(
    code: dict,
    role_spec: dict,
    probability: float,
    physical_p: float = 0.001,
) -> dict:
    fault = dict(role_spec["fault"])
    fault["probability"] = probability

    return {
        "label": "fault",
        "role": role_spec["role"],
        "sec_variant": code["sec_variant"],
        "family": code["family"],
        "rounds": code["rounds"],
        "basis": code["basis"],
        "template_path": code["template_path"],
        "physical_error_rates": [physical_p],
        "fault": fault,
    }


def write_config(path: Path, experiments: list[dict], base: dict = BASE) -> None:
    cfg = dict(base)
    cfg["experiments"] = experiments
    path.write_text(json.dumps(cfg, indent=2))
    print(f"Wrote {path}")


def write_baseline_configs() -> list[dict]:
    all_baselines = []

    for code_name, code in FINAL_CODES.items():
        experiments = [baseline_experiment(code)]
        write_config(OUT / f"{code_name}_baseline.json", experiments)
        all_baselines.extend(experiments)

    write_config(OUT / "shor_steane_baselines.json", all_baselines)
    return all_baselines


def write_smoke_configs() -> None:
    for code_name, code in FINAL_CODES.items():
        role_items = list(FAULT_ROLES_BY_CODE[code_name].items())

        # Use the first role as the smoke-test role.
        role_name, role_spec = role_items[0]

        experiments = [baseline_experiment(code)]

        for p_fault in SMOKE_FAULT_STRENGTHS:
            experiments.append(
                fault_experiment(
                    code=code,
                    role_spec=role_spec,
                    probability=p_fault,
                )
            )

        write_config(
            OUT / f"{code_name}_smoke_{role_name}.json",
            experiments,
            base=SMOKE_BASE,
        )


def write_individual_role_scans() -> list[dict]:
    all_experiments = []

    for code_name, code in FINAL_CODES.items():
        # One baseline per code in combined all-role config.
        all_experiments.append(baseline_experiment(code))

        for role_name, role_spec in FAULT_ROLES_BY_CODE[code_name].items():
            experiments = [baseline_experiment(code)]

            for p_fault in FAULT_STRENGTHS:
                fault_exp = fault_experiment(
                    code=code,
                    role_spec=role_spec,
                    probability=p_fault,
                )
                experiments.append(fault_exp)
                all_experiments.append(fault_exp)

            write_config(
                OUT / f"{code_name}_{role_name}_scan.json",
                experiments,
            )

    return all_experiments


def main() -> None:
    write_baseline_configs()
    write_smoke_configs()

    all_experiments = write_individual_role_scans()

    # Combined all-role config with one baseline per code.
    write_config(
        OUT / "all_final_shor_steane_scans.json",
        all_experiments,
    )


if __name__ == "__main__":
    main()