#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import pathlib


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--family", required=True, choices=["repetition", "shor", "steane"])
    p.add_argument("--distance", type=int, default=None)
    p.add_argument("--rounds", type=int, required=True)
    p.add_argument("--basis", default="z", choices=["x", "z"])
    p.add_argument("--physical-p", type=float, default=0.001)
    p.add_argument("--fault-kind", required=True, choices=["data_after_round", "check_measurement", "check_reset", "check_cnot", "final_data_measurement"])
    p.add_argument("--check-type", choices=["x", "z"], default=None)
    p.add_argument("--check-index", type=int, default=None)
    p.add_argument("--cnot-index", type=int, default=None)
    p.add_argument("--data-qubit", type=int, default=None)
    p.add_argument("--pauli", default="X")
    p.add_argument("--strengths", nargs="+", type=float, default=[0.0003, 0.001, 0.003, 0.01, 0.03])
    p.add_argument("--shots", type=int, default=20000)
    p.add_argument("--out", required=True)
    args = p.parse_args()

    experiments = []
    for s in args.strengths:
        fault = {
            "kind": args.fault_kind,
            "probability": s,
            "rounds": "all",
        }
        if args.check_type is not None:
            fault["check_type"] = args.check_type
        if args.check_index is not None:
            fault["check_index"] = args.check_index
        if args.cnot_index is not None:
            fault["cnot_index"] = args.cnot_index
        if args.data_qubit is not None:
            fault["data_qubit"] = args.data_qubit
        if args.pauli:
            fault["pauli"] = args.pauli
        exp = {
            "family": args.family,
            "rounds": args.rounds,
            "basis": args.basis,
            "physical_error_rates": [args.physical_p],
            "fault": fault,
        }
        if args.distance is not None:
            exp["distance"] = args.distance
        experiments.append(exp)

    cfg = {
        "seed": 1234,
        "baseline_noise": {
            "after_clifford_depolarization": args.physical_p,
            "before_round_data_depolarization": args.physical_p,
            "before_measure_flip_probability": args.physical_p,
            "after_reset_flip_probability": args.physical_p,
        },
        "direct_metrics": {
            "enabled": True,
            "shots": args.shots,
            "silent_weight_cutoff": 0,
            "max_autocorr_lag": 20,
        },
        "sinter": {
            "enabled": True,
            "num_workers": 4,
            "decoders": ["pymatching"],
            "max_shots": 100000,
            "max_errors": 1000,
        },
        "experiments": experiments,
    }
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(cfg, indent=2))
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
