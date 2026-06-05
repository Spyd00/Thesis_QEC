#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

import pandas as pd


def safe_value(v):
    if isinstance(v, (dict, list, tuple)):
        return json.dumps(v)
    return v


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("run_dir", help="Example: results/run_20260604_120000")
    args = parser.parse_args()

    run_dir = Path(args.run_dir)
    direct_path = run_dir / "direct_metrics.csv"
    config_path = run_dir / "config_used.json"

    if not direct_path.exists():
        raise FileNotFoundError(direct_path)

    if not config_path.exists():
        raise FileNotFoundError(
            f"{config_path} not found. Use the inference repair only if config_used.json is missing."
        )

    df = pd.read_csv(direct_path)

    with config_path.open() as f:
        cfg = json.load(f)

    experiments = cfg["experiments"]

    backup_path = run_dir / "direct_metrics.before_metadata_repair.csv"
    shutil.copy2(direct_path, backup_path)
    print(f"Backed up original CSV to {backup_path}")

    df["fault_probability"] = 0.0

    for idx, row in df.iterrows():
        exp_i = int(row["experiment_index"])
        exp = experiments[exp_i]

        for key in ["label", "role", "sec_variant", "template_path"]:
            if key in exp:
                df.loc[idx, key] = safe_value(exp[key])

        if exp.get("fault"):
            f = exp["fault"]
            for k, v in f.items():
                df.loc[idx, f"fault_{k}"] = safe_value(v)
            if "probability" in f:
                df.loc[idx, "fault_probability"] = float(f["probability"])

        if exp.get("surface_text_injection"):
            f = exp["surface_text_injection"]
            for k, v in f.items():
                df.loc[idx, f"surface_fault_{k}"] = safe_value(v)
            if "probability" in f:
                df.loc[idx, "fault_probability"] = float(f["probability"])

        if exp.get("surface_location_fault"):
            f = exp["surface_location_fault"]
            for k, v in f.items():
                df.loc[idx, f"surface_location_fault_{k}"] = safe_value(v)
            if "probability" in f:
                df.loc[idx, "surface_location_fault_probability"] = float(f["probability"])
                df.loc[idx, "fault_probability"] = float(f["probability"])

    df["fault_probability"] = pd.to_numeric(df["fault_probability"], errors="coerce").fillna(0.0)

    df.to_csv(direct_path, index=False)
    print(f"Repaired {direct_path}")

    show_cols = [
        "experiment_index",
        "decoder_kind",
        "label",
        "role",
        "fault_probability",
        "logical_error_rate",
        "detector_event_rate_mean",
    ]
    show_cols = [c for c in show_cols if c in df.columns]

    print(df[show_cols].head(40).to_string(index=False))


if __name__ == "__main__":
    main()