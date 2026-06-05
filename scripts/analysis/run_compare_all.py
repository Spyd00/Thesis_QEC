#!/usr/bin/env python3
from __future__ import annotations

import argparse
import subprocess
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(
        description="Run compare_baseline_vs_fault.py on every run_* directory."
    )
    parser.add_argument(
        "results_dir",
        help="Example: results/1234/r25_1234",
    )

    args = parser.parse_args()

    root = Path(args.results_dir)

    if not root.exists():
        raise FileNotFoundError(root)

    run_dirs = sorted(
        p for p in root.iterdir()
        if p.is_dir() and p.name.startswith("run_")
    )

    if not run_dirs:
        print(f"No run_* directories found in {root}")
        return

    print(f"Found {len(run_dirs)} run directories.\n")

    for run_dir in run_dirs:
        print("=" * 80)
        print(f"Processing {run_dir}")
        print("=" * 80)

        cmd = [
            "python",
            "scripts/analysis/compare_baseline_vs_fault.py",
            str(run_dir),
        ]

        result = subprocess.run(cmd)

        if result.returncode != 0:
            print(f"FAILED: {run_dir}")
        else:
            print(f"SUCCESS: {run_dir}")

    print("\nFinished.")


if __name__ == "__main__":
    main()