#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

try:
    from exp.circuit_builders import NoiseModel, build_surface_memory_circuit
    from exp.surface_location_scans import enumerate_surface_locations
except ImportError:
    from qec_exp.circuit_builders import NoiseModel, build_surface_memory_circuit
    from qec_exp.surface_location_scans import enumerate_surface_locations


OUT = ROOT / "configs" / "final_15_25_3seeds" / "surface_precise"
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


def parse_ints(x) -> list[int]:
    if pd.isna(x):
        return []
    return [int(t) for t in str(x).split() if str(t).lstrip("-").isdigit()]


def parse_pairs(x) -> list[tuple[int, int]]:
    if pd.isna(x):
        return []

    out = []
    for item in str(x).split():
        if "-" in item:
            a, b = item.split("-")
            if a.lstrip("-").isdigit() and b.lstrip("-").isdigit():
                out.append((int(a), int(b)))
    return out


def get_locations_df(rounds: int) -> pd.DataFrame:
    noise = NoiseModel(
        after_clifford_depolarization=0.0,
        before_round_data_depolarization=0.0,
        before_measure_flip_probability=0.0,
        after_reset_flip_probability=0.0,
    )

    circuit = build_surface_memory_circuit(
        distance=DISTANCE,
        rounds=rounds,
        basis=BASIS,
        noise=noise,
        text_injection_rule=None,
    )

    rows = enumerate_surface_locations(circuit)
    df = pd.DataFrame(rows)

    location_out = ROOT / "circuits" / f"surface_d{DISTANCE}_r{rounds}_{BASIS}_locations.csv"
    location_out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(location_out, index=False)
    print(f"Wrote location map: {location_out}")

    return df


def choose_common_target(df: pd.DataFrame, gates: list[str]) -> int:
    rows = df[df["gate"].isin(gates)]
    counts = Counter()

    for x in rows["targets"]:
        counts.update(parse_ints(x))

    if not counts:
        raise ValueError(f"No targets found for gates {gates}")

    target, count = counts.most_common(1)[0]
    print(f"Selected target qubit {target} for gates {gates} with count {count}")
    return target


def choose_common_pair(df: pd.DataFrame, gates: list[str]) -> tuple[int, int]:
    rows = df[df["gate"].isin(gates)]
    counts = Counter()

    for x in rows["pairs"]:
        counts.update(parse_pairs(x))

    if not counts:
        raise ValueError(f"No pairs found for gates {gates}")

    pair, count = counts.most_common(1)[0]
    print(f"Selected target pair {pair} for gates {gates} with count {count}")
    return pair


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


def fault_exp(rounds: int, role: str, fault: dict, strength: float) -> dict:
    exp = surface_base(rounds)
    exp["label"] = "fault"
    exp["role"] = role

    f = dict(fault)
    f["probability"] = strength

    exp["surface_location_fault"] = f
    return exp


def precise_specs_for_rounds(rounds: int) -> dict:
    df = get_locations_df(rounds)

    measurement_target = choose_common_target(df, ["M", "MR"])
    reset_target = choose_common_target(df, ["R", "RX"])
    cx_pair = choose_common_pair(df, ["CX"])
    a, b = cx_pair

    return {
        f"measurement_q{measurement_target}": {
            "role": f"measurement_qubit_{measurement_target}_readout_bias",
            "fault": {
                "match_gates": ["M", "MR"],
                "target_qubit": measurement_target,
                "mode": "before",
                "noise_gate": "X_ERROR",
                "apply_to": "all_matches",
            },
        },
        f"reset_q{reset_target}": {
            "role": f"reset_qubit_{reset_target}_flip",
            "fault": {
                "match_gates": ["R", "RX"],
                "target_qubit": reset_target,
                "mode": "after",
                "noise_gate": "X_ERROR",
                "apply_to": "all_matches",
            },
        },
        f"cx_pair_{a}_{b}": {
            "role": f"cx_pair_{a}_{b}_depol2",
            "fault": {
                "match_gates": ["CX"],
                "target_pair": [a, b],
                "mode": "after",
                "noise_gate": "DEPOLARIZE2",
                "apply_to": "all_matches",
            },
        },
    }


def write_config(path: Path, seed: int, experiments: list[dict]) -> None:
    cfg = base_config(seed)
    cfg["experiments"] = experiments
    path.write_text(json.dumps(cfg, indent=2))
    print(f"Wrote {path}")


def main() -> None:
    specs_by_rounds = {
        rounds: precise_specs_for_rounds(rounds)
        for rounds in ROUNDS_LIST
    }

    for seed in SEEDS:
        seed_all = []

        for rounds in ROUNDS_LIST:
            round_all = [baseline_exp(rounds)]
            seed_all.append(baseline_exp(rounds))

            for name, spec in specs_by_rounds[rounds].items():
                role_exps = [baseline_exp(rounds)]

                for strength in FAULT_STRENGTHS:
                    fe = fault_exp(rounds, spec["role"], spec["fault"], strength)
                    role_exps.append(fe)
                    round_all.append(fe)
                    seed_all.append(fe)

                write_config(
                    OUT / f"seed{seed}_surface_d{DISTANCE}_r{rounds}_precise_{name}_scan.json",
                    seed,
                    role_exps,
                )

            write_config(
                OUT / f"seed{seed}_surface_d{DISTANCE}_r{rounds}_precise_all_scans.json",
                seed,
                round_all,
            )

        write_config(
            OUT / f"seed{seed}_surface_d{DISTANCE}_r15_r25_precise_all_scans.json",
            seed,
            seed_all,
        )


if __name__ == "__main__":
    main()