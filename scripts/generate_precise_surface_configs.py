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


OUT = ROOT / "configs" / "final_precise_surface"
OUT.mkdir(parents=True, exist_ok=True)

LOCATION_OUT = ROOT / "circuits" / "surface_d3_r15_x_locations.csv"

FAULT_STRENGTHS = [0.0003, 0.001, 0.003, 0.01, 0.03]

DISTANCE = 3
ROUNDS = 15
BASIS = "x"
PHYSICAL_P = 0.001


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
    "distance": DISTANCE,
    "rounds": ROUNDS,
    "basis": BASIS,
    "physical_error_rates": [PHYSICAL_P]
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


def get_locations_df() -> pd.DataFrame:
    noise = NoiseModel(
        after_clifford_depolarization=0.0,
        before_round_data_depolarization=0.0,
        before_measure_flip_probability=0.0,
        after_reset_flip_probability=0.0,
    )

    circuit = build_surface_memory_circuit(
        distance=DISTANCE,
        rounds=ROUNDS,
        basis=BASIS,
        noise=noise,
        text_injection_rule=None,
    )

    rows = enumerate_surface_locations(circuit)
    df = pd.DataFrame(rows)

    LOCATION_OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(LOCATION_OUT, index=False)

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


def baseline_experiment() -> dict:
    exp = dict(SURFACE_BASE)
    exp["label"] = "baseline"
    exp["role"] = "none"
    return exp


def fault_experiment(role: str, fault: dict, p_fault: float) -> dict:
    exp = dict(SURFACE_BASE)
    exp["label"] = "fault"
    exp["role"] = role

    f = dict(fault)
    f["probability"] = p_fault

    exp["surface_location_fault"] = f
    return exp


def write_config(path: Path, experiments: list[dict]) -> None:
    cfg = dict(BASE_CONFIG)
    cfg["experiments"] = experiments
    path.write_text(json.dumps(cfg, indent=2))
    print(f"Wrote {path}")


def main() -> None:
    df = get_locations_df()

    print(f"Wrote location map: {LOCATION_OUT}")
    print("Gate counts:")
    print(df["gate"].value_counts())

    # These are actual valid targets from the generated circuit.
    measurement_target = choose_common_target(df, ["M", "MR"])
    reset_target = choose_common_target(df, ["R", "RX"])
    cx_pair = choose_common_pair(df, ["CX"])

    a, b = cx_pair

    precise_locations = {
        f"measurement_q{measurement_target}": {
            "role": f"measurement_qubit_{measurement_target}_readout_bias",
            "fault": {
                "match_gates": ["M", "MR"],
                "target_qubit": measurement_target,
                "mode": "before",
                "noise_gate": "X_ERROR",
                "apply_to": "all_matches"
            }
        },
        f"reset_q{reset_target}": {
            "role": f"reset_qubit_{reset_target}_flip",
            "fault": {
                "match_gates": ["R", "RX"],
                "target_qubit": reset_target,
                "mode": "after",
                "noise_gate": "X_ERROR",
                "apply_to": "all_matches"
            }
        },
        f"cx_pair_{a}_{b}": {
            "role": f"cx_pair_{a}_{b}_depol2",
            "fault": {
                "match_gates": ["CX"],
                "target_pair": [a, b],
                "mode": "after",
                "noise_gate": "DEPOLARIZE2",
                "apply_to": "all_matches"
            }
        }
    }

    all_experiments = [baseline_experiment()]

    for name, spec in precise_locations.items():
        experiments = [baseline_experiment()]

        for p_fault in FAULT_STRENGTHS:
            exp = fault_experiment(
                role=spec["role"],
                fault=spec["fault"],
                p_fault=p_fault,
            )
            experiments.append(exp)
            all_experiments.append(exp)

        write_config(OUT / f"surface_precise_{name}_scan.json", experiments)

    write_config(OUT / "surface_precise_all_scans.json", all_experiments)


if __name__ == "__main__":
    main()