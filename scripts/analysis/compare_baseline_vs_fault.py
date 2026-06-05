#!/usr/bin/env python3
from __future__ import annotations

import argparse
import math
from pathlib import Path

import pandas as pd


def safe_ratio(a: float, b: float) -> float:
    if b == 0 and a > 0:
        return float("inf")
    if b == 0 and a == 0:
        return 1.0
    return a / b


def logical_se(p: float, shots: int) -> float:
    p = min(max(float(p), 0.0), 1.0)
    shots = max(int(shots), 1)
    return math.sqrt(p * (1.0 - p) / shots)


def classify_effect(row: dict) -> str:
    delta_l = row["delta_logical_error_rate"]
    sigma = row["delta_logical_error_rate_se"]
    det_rel = abs(row["detector_event_rate_relative_change"])
    silent_delta = row["delta_silent_failure_rate"]

    logical_significant = delta_l > 2.0 * sigma

    if not logical_significant:
        return "no_clear_logical_effect"

    if det_rel < 0.10 and silent_delta > 0:
        return "hidden_candidate"

    if det_rel < 0.10:
        return "weak_or_hidden_candidate"

    return "visible_candidate"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("run_dir", help="Example: results/run_20260524_153200")
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    run_dir = Path(args.run_dir)
    path = run_dir / "direct_metrics.csv"

    if not path.exists():
        raise FileNotFoundError(path)

    df = pd.read_csv(path)

    if "decoder_kind" in df.columns:
        df = df[df["decoder_kind"] == "matched"].copy()

    for col in ["label", "role", "sec_variant", "distance"]:
        if col not in df.columns:
            df[col] = None

    probability_columns = [
    "fault_probability",
    "surface_location_fault_probability",
    "surface_fault_probability",
    ]

    prob = pd.Series([pd.NA] * len(df), index=df.index, dtype="object")

    for col in probability_columns:
        if col in df.columns:
            vals = pd.to_numeric(df[col], errors="coerce")
            prob = prob.fillna(vals)

    df["fault_probability"] = pd.to_numeric(prob, errors="coerce").fillna(0.0)

    df["label"] = df["label"].fillna("unknown")
    df["role"] = df["role"].fillna("none")
    df["sec_variant"] = df["sec_variant"].fillna("starter")
    df["distance"] = df["distance"].fillna("na").astype(str)

    baselines = df[
        (df["label"].eq("baseline"))
        | (df["fault_probability"].eq(0.0))
    ].copy()

    faults = df[
    (df["label"].fillna("").eq("fault"))
    & (df["fault_probability"] > 0.0)
    ].copy()

    key_cols = ["family", "sec_variant", "distance", "rounds", "basis", "p"]

    rows = []

    for _, fault in faults.iterrows():
        mask = pd.Series(True, index=baselines.index)
        for key in key_cols:
            mask &= baselines[key].astype(str).eq(str(fault[key]))

        candidates = baselines[mask]

        if candidates.empty:
            print("No baseline found for fault row:")
            print(fault[key_cols + ["role", "fault_probability"]])
            continue

        base = candidates.iloc[0]

        base_l = float(base["logical_error_rate"])
        fault_l = float(fault["logical_error_rate"])

        base_shots = int(base["shots"])
        fault_shots = int(fault["shots"])

        base_se = logical_se(base_l, base_shots)
        fault_se = logical_se(fault_l, fault_shots)
        delta_se = math.sqrt(base_se ** 2 + fault_se ** 2)

        base_det = float(base["detector_event_rate_mean"])
        fault_det = float(fault["detector_event_rate_mean"])

        row = {
            "family": fault["family"],
            "sec_variant": fault["sec_variant"],
            "distance": fault["distance"],
            "rounds": fault["rounds"],
            "basis": fault["basis"],
            "p": fault["p"],
            "role": fault["role"],
            "fault_probability": fault["fault_probability"],

            "baseline_logical_error_rate": base_l,
            "fault_logical_error_rate": fault_l,
            "delta_logical_error_rate": fault_l - base_l,
            "ratio_fault_over_baseline_logical": safe_ratio(fault_l, base_l),

            "baseline_logical_error_rate_per_cycle": float(base["logical_error_rate_per_cycle"]),
            "fault_logical_error_rate_per_cycle": float(fault["logical_error_rate_per_cycle"]),
            "delta_logical_error_rate_per_cycle": (
                float(fault["logical_error_rate_per_cycle"])
                - float(base["logical_error_rate_per_cycle"])
            ),

            "baseline_logical_error_rate_se": base_se,
            "fault_logical_error_rate_se": fault_se,
            "delta_logical_error_rate_se": delta_se,

            "baseline_detector_event_rate_mean": base_det,
            "fault_detector_event_rate_mean": fault_det,
            "delta_detector_event_rate_mean": fault_det - base_det,
            "detector_event_rate_relative_change": safe_ratio(fault_det - base_det, max(base_det, 1e-12)),

            "baseline_silent_failure_rate": float(base["silent_failure_rate"]),
            "fault_silent_failure_rate": float(fault["silent_failure_rate"]),
            "delta_silent_failure_rate": (
                float(fault["silent_failure_rate"])
                - float(base["silent_failure_rate"])
            ),

            "mismatch_ratio_wrong_over_matched": fault.get(
                "mismatch_ratio_wrong_over_matched",
                float("nan")
            ),
            "mismatch_difference_wrong_minus_matched": fault.get(
                "mismatch_difference_wrong_minus_matched",
                float("nan")
            ),
        }

        row["effect_classification"] = classify_effect(row)
        rows.append(row)

    out = pd.DataFrame(rows)

    out_path = Path(args.out) if args.out else run_dir / "baseline_vs_fault_summary.csv"
    out.to_csv(out_path, index=False)

    print(f"Wrote {out_path}")

    if not out.empty:
        cols = [
            "family",
            "sec_variant",
            "role",
            "fault_probability",
            "baseline_logical_error_rate",
            "fault_logical_error_rate",
            "delta_logical_error_rate",
            "ratio_fault_over_baseline_logical",
            "delta_detector_event_rate_mean",
            "effect_classification",
        ]
        print(out[cols].to_string(index=False))


if __name__ == "__main__":
    main()