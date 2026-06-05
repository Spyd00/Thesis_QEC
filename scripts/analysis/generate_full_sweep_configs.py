#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "configs" / "generated"
OUT.mkdir(parents=True, exist_ok=True)

BASELINE_PS = [0.0005, 0.001, 0.002, 0.005]
FAULT_STRENGTHS = [0.0, 0.0003, 0.001, 0.003, 0.01, 0.03]

MAIN_ROUNDS = 15
SANITY_ROUNDS = 5
SURFACE_DISTANCE = 3

DIRECT_SHOTS = 50_000
SINTER_MAX_SHOTS = 200_000
SINTER_MAX_ERRORS = 2_000


def common_config(experiments: list[dict]) -> dict:
    return {
        "seed": 1234,

        # Important: this tells run_experiment.py to use each experiment's p
        # value for the standard stochastic noise channels.
        "sweep_physical_error_rate": True,

        # Keep empty if sweep_physical_error_rate is true.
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

        "experiments": experiments,
    }


def write_config(name: str, experiments: list[dict]) -> None:
    path = OUT / name
    path.write_text(json.dumps(common_config(experiments), indent=2))
    print(f"Wrote {path}")


def baseline_exp(family: str, rounds: int, p_list=None, distance=None, basis="z") -> dict:
    exp = {
        "label": "baseline",
        "role": "none",
        "sec_variant": "starter_unflagged" if family in {"shor", "steane"} else "stim_rotated_memory",
        "family": family,
        "rounds": rounds,
        "basis": basis,
        "physical_error_rates": p_list or BASELINE_PS,
    }
    if distance is not None:
        exp["distance"] = distance
    return exp


def css_fault_exp(
    family: str,
    role: str,
    fault: dict,
    strength: float,
    rounds: int = MAIN_ROUNDS,
    basis: str = "z",
    physical_p: float = 0.001,
) -> dict:
    f = dict(fault)
    f["probability"] = strength
    f["rounds"] = "all"

    return {
        "label": "fault" if strength > 0 else "baseline_zero_fault_strength",
        "role": role,
        "sec_variant": "starter_unflagged",
        "family": family,
        "rounds": rounds,
        "basis": basis,
        "physical_error_rates": [physical_p],
        "fault": f,
    }


def surface_fault_exp(
    role: str,
    injection: dict,
    strength: float,
    rounds: int = MAIN_ROUNDS,
    distance: int = SURFACE_DISTANCE,
    basis: str = "x",
    physical_p: float = 0.001,
) -> dict:
    inj = dict(injection)
    inj["probability"] = strength

    return {
        "label": "fault" if strength > 0 else "baseline_zero_fault_strength",
        "role": role,
        "sec_variant": "stim_rotated_memory_text_injection",
        "family": "surface",
        "distance": distance,
        "rounds": rounds,
        "basis": basis,
        "physical_error_rates": [physical_p],
        "surface_text_injection": inj,
    }


def main() -> None:
    all_experiments: list[dict] = []

    # ------------------------------------------------------------
    # 000: main no-fault baselines
    # ------------------------------------------------------------
    baseline_experiments = [
        baseline_exp("shor", rounds=SANITY_ROUNDS, basis="z"),
        baseline_exp("shor", rounds=MAIN_ROUNDS, basis="z"),

        baseline_exp("steane", rounds=SANITY_ROUNDS, basis="z"),
        baseline_exp("steane", rounds=MAIN_ROUNDS, basis="z"),

        baseline_exp("surface", rounds=SANITY_ROUNDS, distance=SURFACE_DISTANCE, basis="x"),
        baseline_exp("surface", rounds=MAIN_ROUNDS, distance=SURFACE_DISTANCE, basis="x"),
    ]

    write_config("000_baseline_main.json", baseline_experiments)
    all_experiments.extend(baseline_experiments)

    # ------------------------------------------------------------
    # Role 1: ancilla measurement/readout fault
    # CSS: one selected Z-check measurement is biased.
    # Surface: measurement layer is biased. For final work, restrict
    # this to a chosen target_qubit after inspecting the .stim circuit.
    # ------------------------------------------------------------
    exps = []
    for s in FAULT_STRENGTHS:
        exps.append(css_fault_exp(
            family="shor",
            role="ancilla_measurement_z_check0",
            strength=s,
            fault={
                "kind": "check_measurement",
                "check_type": "z",
                "check_index": 0,
                "pauli": "X",
            },
        ))
        exps.append(css_fault_exp(
            family="steane",
            role="ancilla_measurement_z_check0",
            strength=s,
            fault={
                "kind": "check_measurement",
                "check_type": "z",
                "check_index": 0,
                "pauli": "X",
            },
        ))
        exps.append(surface_fault_exp(
            role="measurement_layer_readout_bias",
            strength=s,
            injection={
                "mode": "before",
                "match_gates": ["M", "MR"],
                "noise_gate": "X_ERROR",
                "target_qubit": None
            },
        ))

    write_config("010_fault_ancilla_measurement.json", exps)
    all_experiments.extend(exps)

    # ------------------------------------------------------------
    # Role 2: ancilla reset/preparation fault
    # CSS: selected check ancilla reset has an X fault.
    # Surface: reset layer has an X fault.
    # ------------------------------------------------------------
    exps = []
    for s in FAULT_STRENGTHS:
        exps.append(css_fault_exp(
            family="shor",
            role="ancilla_reset_z_check0",
            strength=s,
            fault={
                "kind": "check_reset",
                "check_type": "z",
                "check_index": 0,
                "pauli": "X",
            },
        ))
        exps.append(css_fault_exp(
            family="steane",
            role="ancilla_reset_z_check0",
            strength=s,
            fault={
                "kind": "check_reset",
                "check_type": "z",
                "check_index": 0,
                "pauli": "X",
            },
        ))
        exps.append(surface_fault_exp(
            role="reset_layer_flip",
            strength=s,
            injection={
                "mode": "after",
                "match_gates": ["R", "RX"],
                "noise_gate": "X_ERROR",
                "target_qubit": None
            },
        ))

    write_config("020_fault_ancilla_reset.json", exps)
    all_experiments.extend(exps)

    # ------------------------------------------------------------
    # Role 3: data-ancilla coupling/CNOT fault
    # CSS: selected check CNOT receives a two-qubit Pauli/depolarizing fault.
    # Surface: CNOT layer receives a two-qubit depolarizing fault.
    # ------------------------------------------------------------
    exps = []
    for s in FAULT_STRENGTHS:
        exps.append(css_fault_exp(
            family="shor",
            role="data_ancilla_coupling_z_check0_cnot0",
            strength=s,
            fault={
                "kind": "check_cnot",
                "check_type": "z",
                "check_index": 0,
                "cnot_index": 0,
                "pauli": "XI"
            },
        ))
        exps.append(css_fault_exp(
            family="steane",
            role="data_ancilla_coupling_z_check0_cnot0",
            strength=s,
            fault={
                "kind": "check_cnot",
                "check_type": "z",
                "check_index": 0,
                "cnot_index": 0,
                "pauli": "XI"
            },
        ))
        exps.append(surface_fault_exp(
            role="cnot_layer_depol2",
            strength=s,
            injection={
                "mode": "after",
                "match_gates": ["CX"],
                "noise_gate": "DEPOLARIZE2",
                "target_qubit": None
            },
        ))

    write_config("030_fault_data_ancilla_coupling.json", exps)
    all_experiments.extend(exps)

    # ------------------------------------------------------------
    # Role 4: CSS-only local data fault after each round.
    # Current scaffold supports this cleanly for Shor/Steane.
    # For the surface code, implement a more precise surface-code injector
    # before treating this as final.
    #probably will delete this later
    # ------------------------------------------------------------
    exps = []
    for s in FAULT_STRENGTHS:
        exps.append(css_fault_exp(
            family="shor",
            role="data_after_round_q0_X",
            strength=s,
            fault={
                "kind": "data_after_round",
                "data_qubit": 0,
                "pauli": "X",
            },
        ))
        exps.append(css_fault_exp(
            family="steane",
            role="data_after_round_q0_X",
            strength=s,
            fault={
                "kind": "data_after_round",
                "data_qubit": 0,
                "pauli": "X",
            },
        ))

    write_config("040_fault_data_after_round_css_only.json", exps)
    all_experiments.extend(exps)

    # Optional one-shot combined config.
    write_config("999_all_main_sweeps.json", all_experiments)


if __name__ == "__main__":
    main()