#!/usr/bin/env python3
from __future__ import annotations

import argparse
import pathlib

import matplotlib.pyplot as plt
import pandas as pd


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("results_dir", help="A results/run_YYYYmmdd_HHMMSS directory.")
    args = parser.parse_args()

    results_dir = pathlib.Path(args.results_dir)
    metrics_path = results_dir / "direct_metrics.csv"
    if not metrics_path.exists():
        raise FileNotFoundError(metrics_path)

    df = pd.read_csv(metrics_path)
    print(df)

    # Logical error rate vs physical error rate.
    fig = plt.figure()
    ax = fig.add_subplot(111)
    for key, g in df.groupby(["family", "distance", "rounds", "decoder_kind"], dropna=False):
        label = "/".join(str(x) for x in key)
        gg = g.sort_values("p")
        ax.plot(gg["p"], gg["logical_error_rate"], marker="o", label=label)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("physical error rate p")
    ax.set_ylabel("logical error rate")
    ax.legend(fontsize="small")
    fig.tight_layout()
    out = results_dir / "logical_error_rate.png"
    fig.savefig(out, dpi=200)
    print("Wrote", out)

    # Detector event rate vs p.
    fig = plt.figure()
    ax = fig.add_subplot(111)
    for key, g in df.groupby(["family", "distance", "rounds", "decoder_kind"], dropna=False):
        label = "/".join(str(x) for x in key)
        gg = g.sort_values("p")
        ax.plot(gg["p"], gg["detector_event_rate_mean"], marker="o", label=label)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("physical error rate p")
    ax.set_ylabel("mean detector-event rate")
    ax.legend(fontsize="small")
    fig.tight_layout()
    out = results_dir / "detector_event_rate.png"
    fig.savefig(out, dpi=200)
    print("Wrote", out)


if __name__ == "__main__":
    main()
