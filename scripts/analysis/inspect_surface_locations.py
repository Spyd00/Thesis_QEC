#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from qec_exp.circuit_builders import NoiseModel, build_surface_memory_circuit
from qec_exp.surface_location_scans import enumerate_surface_locations


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--distance", type=int, default=3)
    parser.add_argument("--rounds", type=int, default=15)
    parser.add_argument("--basis", choices=["x", "z"], default="x")
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]

    # Use zero noise for inspection so the CSV lists only structural locations.
    noise = NoiseModel(
        after_clifford_depolarization=0.0,
        before_round_data_depolarization=0.0,
        before_measure_flip_probability=0.0,
        after_reset_flip_probability=0.0,
    )

    circuit = build_surface_memory_circuit(
        distance=args.distance,
        rounds=args.rounds,
        basis=args.basis,
        noise=noise,
        text_injection_rule=None,
    )

    rows = enumerate_surface_locations(circuit)
    df = pd.DataFrame(rows)

    if args.out is None:
        out = root / "circuits" / f"surface_d{args.distance}_r{args.rounds}_{args.basis}_locations.csv"
    else:
        out = Path(args.out)

    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False)

    print(f"Wrote {out}")
    print()
    print("Counts by role:")
    print(df["role"].value_counts())
    print()
    print("First 30 locations:")
    print(df.head(30).to_string(index=False))


if __name__ == "__main__":
    main()