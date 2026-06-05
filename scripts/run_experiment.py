#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import pathlib
import sys
from dataclasses import asdict
from datetime import datetime

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import sinter

from exp.final_sec_builders import build_final_sec_circuit
from exp.circuit_builders import NoiseModel, build_css_memory_circuit, build_surface_memory_circuit
from exp.code_definitions import get_code
from exp.faults import FaultSpec, TextInjectionRule
from exp.metrics import compute_direct_metrics, decoder_mismatch_penalty

#This is the main script that runs the experiments, run by using "python scripts/run_experiment.py -- config configs/config_of_your_choice"

def safe_metadata_value(v):
    if isinstance(v, (dict, list, tuple)):
        return json.dumps(v)
    return v


def add_experiment_metadata(row: dict, exp: dict, fault_dict: dict | None) -> dict:
    """Attach fault metadata to output rows.

    Handles:
    - normal CSS/template faults: exp["fault"]
    - broad surface text injection: exp["surface_text_injection"]
    - precise surface location faults: exp["surface_location_fault"]
    """

    row["label"] = exp.get("label")
    row["role"] = exp.get("role")
    row["sec_variant"] = exp.get("sec_variant", "starter")
    row["template_path"] = exp.get("template_path")

    # Default: no injected fault.
    row["fault_probability"] = 0.0

    if fault_dict:
        for k, v in fault_dict.items():
            row[f"fault_{k}"] = safe_metadata_value(v)

        if "probability" in fault_dict:
            row["fault_probability"] = float(fault_dict["probability"])

    if exp.get("surface_text_injection"):
        f = exp["surface_text_injection"]
        for k, v in f.items():
            row[f"surface_fault_{k}"] = safe_metadata_value(v)

        if "probability" in f:
            row["fault_probability"] = float(f["probability"])

    if exp.get("surface_location_fault"):
        f = exp["surface_location_fault"]
        for k, v in f.items():
            row[f"surface_location_fault_{k}"] = safe_metadata_value(v)

        if "probability" in f:
            row["surface_location_fault_probability"] = float(f["probability"])
            row["fault_probability"] = float(f["probability"])

    return row


def make_circuit(exp: dict, noise: NoiseModel, fault: FaultSpec | None = None):
    family = exp["family"].lower()
    basis = exp.get("basis", "z")
    rounds = int(exp["rounds"])
    sec_variant = exp.get("sec_variant", "starter").lower()

    # Final benchmark SECs:
    # - surface: Stim rotated memory
    # - shor/steane: paper-transcribed tagged .stim templates
    if sec_variant.startswith("final_"):
        return build_final_sec_circuit(
            exp=exp,
            noise=noise,
            fault_dict=exp.get("fault"),
        )

    # Starter surface-code circuit.
    if family == "surface":
        rule = None
        if exp.get("surface_text_injection"):
            r = exp["surface_text_injection"]
            rule = TextInjectionRule(
                mode=r["mode"],
                match_gates=tuple(r["match_gates"]),
                noise_gate=r["noise_gate"],
                probability=float(r["probability"]),
                target_qubit=r.get("target_qubit"),
            )
        return build_surface_memory_circuit(
            distance=int(exp["distance"]),
            rounds=rounds,
            basis=basis,
            noise=noise,
            text_injection_rule=rule,
        )

    # Starter Shor/Steane CSS circuit.
    code = get_code(family, distance=exp.get("distance"))
    return build_css_memory_circuit(
        code=code,
        rounds=rounds,
        basis=basis,
        noise=noise,
        fault=fault,
    )

def write_sinter_stats_to_csv(path: pathlib.Path, stats) -> None:
    with path.open("w") as f:
        print(sinter.CSV_HEADER, file=f)
        for stat in stats:
            print(stat.to_csv_line(), file=f)

def task_metadata(exp: dict, p: float, fault: dict | None, decoder_kind: str) -> dict:
    meta = {
        "family": exp["family"],
        "distance": exp.get("distance"),
        "rounds": exp["rounds"],
        "basis": exp.get("basis", "z"),
        "p": p,
        "decoder_kind": decoder_kind,
        "label": exp.get("label"),
        "role": exp.get("role"),
        "sec_variant": exp.get("sec_variant", "starter"),
        "template_path": exp.get("template_path"),
        "fault_probability": 0.0,
    }

    if fault:
        for k, v in fault.items():
            meta[f"fault_{k}"] = safe_metadata_value(v)

        if "probability" in fault:
            meta["fault_probability"] = float(fault["probability"])

    if exp.get("surface_text_injection"):
        f = exp["surface_text_injection"]
        for k, v in f.items():
            meta[f"surface_fault_{k}"] = safe_metadata_value(v)

        if "probability" in f:
            meta["fault_probability"] = float(f["probability"])

    if exp.get("surface_location_fault"):
        f = exp["surface_location_fault"]
        for k, v in f.items():
            meta[f"surface_location_fault_{k}"] = safe_metadata_value(v)

        if "probability" in f:
            meta["surface_location_fault_probability"] = float(f["probability"])
            meta["fault_probability"] = float(f["probability"])

    return meta


def write_circuit(out_dir: pathlib.Path, name: str, circuit) -> pathlib.Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{name}.stim"
    path.write_text(str(circuit))
    return path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True, help="Path to JSON experiment config.")
    args = parser.parse_args()

    config_path = pathlib.Path(args.config)
    cfg = json.loads(config_path.read_text())

    stamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    results_dir = ROOT / "results" / f"run_{stamp}"
    circuits_dir = ROOT / "circuits" / f"run_{stamp}"
    results_dir.mkdir(parents=True, exist_ok=True)
    circuits_dir.mkdir(parents=True, exist_ok=True)
    (results_dir / "config_used.json").write_text(json.dumps(cfg, indent=2))

    sinter_tasks = []
    direct_rows = []

    for exp_i, exp in enumerate(cfg["experiments"]):
        
        fault_dict = exp.get("fault")

        if fault_dict and "kind" in fault_dict:
            fault = FaultSpec.from_dict(fault_dict)
        else:
            fault = None
        
        for p in exp.get("physical_error_rates", [0.001]):
            NOISE_KEYS = [
                "after_clifford_depolarization",
                "before_round_data_depolarization",
                "before_measure_flip_probability",
                "after_reset_flip_probability",
            ]

            noise_dict = dict(cfg.get("baseline_noise", {}))

            if cfg.get("sweep_physical_error_rate", True):
                # Use p for all standard stochastic noise channels.
                for key in NOISE_KEYS:
                    noise_dict[key] = p
            else:
                # Use explicitly provided baseline_noise values, filling missing keys with p.
                for key in NOISE_KEYS:
                    noise_dict.setdefault(key, p)

            noise = NoiseModel.from_dict(noise_dict)

            baseline_exp = dict(exp)
            baseline_exp.pop("fault", None)
            baseline_exp.pop("surface_text_injection", None)
            baseline_exp.pop("surface_location_fault", None) #this was added
            baseline_circuit = make_circuit(baseline_exp, noise=noise, fault=None)
            sample_circuit = make_circuit(exp, noise=noise, fault=fault)

            name_base = f"exp{exp_i}_{exp['family']}_d{exp.get('distance','na')}_r{exp['rounds']}_p{p:g}"
            write_circuit(circuits_dir, name_base + "_baseline", baseline_circuit)
            write_circuit(circuits_dir, name_base + "_sample", sample_circuit)

            sinter_tasks.append(sinter.Task(
                circuit=sample_circuit,
                json_metadata=task_metadata(exp, p, fault_dict, decoder_kind="matched"),
            ))

            if cfg.get("direct_metrics", {}).get("enabled", True):
                shots = int(cfg.get("direct_metrics", {}).get("shots", 10_000))
                silent_k = int(cfg.get("direct_metrics", {}).get("silent_weight_cutoff", 0))
                max_lag = int(cfg.get("direct_metrics", {}).get("max_autocorr_lag", 10))

                matched = compute_direct_metrics(
                    sample_circuit=sample_circuit,
                    decoder_circuit=sample_circuit,
                    rounds=int(exp["rounds"]),
                    physical_error_rate=float(p),
                    shots=shots,
                    silent_weight_cutoff=silent_k,
                    max_autocorr_lag=max_lag,
                    seed=cfg.get("seed"),
                    decoder_name="matched",
                )
                wrong = compute_direct_metrics(
                    sample_circuit=sample_circuit,
                    decoder_circuit=baseline_circuit,
                    rounds=int(exp["rounds"]),
                    physical_error_rate=float(p),
                    shots=shots,
                    silent_weight_cutoff=silent_k,
                    max_autocorr_lag=max_lag,
                    seed=cfg.get("seed"),
                    decoder_name="baseline_wrong",
                )
                penalty = decoder_mismatch_penalty(wrong.logical_error_rate, matched.logical_error_rate)

                for label, metrics in [("matched", matched), ("baseline_wrong", wrong)]:
                    row = {
                        "experiment_index": exp_i,
                        "family": exp["family"],
                        "distance": exp.get("distance"),
                        "rounds": exp["rounds"],
                        "basis": exp.get("basis", "z"),
                        "p": p,
                        "decoder_kind": label,
                        "mismatch_ratio_wrong_over_matched": penalty["ratio"],
                        "mismatch_difference_wrong_minus_matched": penalty["difference"],
                    }
                    
                    row = add_experiment_metadata(row, exp, fault_dict)
                    
                    md = asdict(metrics)
                    # Keep the vector/autocorr in JSON files; CSV gets scalar summary.
                    md.pop("detector_event_rate_vector", None)
                    md.pop("detector_autocorrelation", None)
                    row.update(md)
                    direct_rows.append(row)

    if cfg.get("sinter", {}).get("enabled", True) and sinter_tasks:
        stats = sinter.collect(
            num_workers=int(cfg.get("sinter", {}).get("num_workers", 2)),
            tasks=sinter_tasks,
            decoders=cfg.get("sinter", {}).get("decoders", ["pymatching"]),
            max_shots=int(cfg.get("sinter", {}).get("max_shots", 100_000)),
            max_errors=int(cfg.get("sinter", {}).get("max_errors", 1_000)),
            print_progress=True,
        )
        write_sinter_stats_to_csv(results_dir / "sinter_stats.csv", stats)

    if direct_rows:
        direct_path = results_dir / "direct_metrics.csv"
        with direct_path.open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=sorted({k for row in direct_rows for k in row.keys()}))
            writer.writeheader()
            writer.writerows(direct_rows)

    print(f"Wrote results to: {results_dir}")
    print(f"Wrote circuits to: {circuits_dir}")


if __name__ == "__main__":
    main()
