from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np
import pymatching
import stim


@dataclass
class DirectMetrics:
    shots: int
    rounds: int
    physical_error_rate: float
    logical_error_rate: float
    logical_error_rate_per_cycle: float
    detector_event_rate_mean: float
    detector_event_rate_max: float
    detector_event_rate_vector: list[float]
    detector_autocorrelation: dict[str, float]
    silent_failure_rate: float
    conditional_silent_failure_rate: float
    mean_detector_weight: float
    decoder: str


def per_cycle_logical_error_rate(p_logical_total: float, rounds: int) -> float:
    """Approximate per-cycle logical error rate from total memory failure rate."""
    if rounds <= 0:
        raise ValueError("rounds must be positive")
    p = min(max(float(p_logical_total), 0.0), 1.0)
    return 1.0 - (1.0 - p) ** (1.0 / rounds)


def detector_autocorrelation(dets: np.ndarray, max_lag: int = 10) -> dict[str, float]:
    """Global detector-stream autocorrelation over flattened detector records.

    For a more spatially-resolved analysis, group detectors by coordinates from
    the detector error model and compute this within each group. This simple
    version is intentionally robust for first experiments.
    """
    x = dets.astype(np.float64).reshape(dets.shape[0], -1)
    ans: dict[str, float] = {}
    if x.shape[1] < 2:
        return {"lag_1": 0.0}
    for tau in range(1, min(max_lag, x.shape[1] - 1) + 1):
        a = x[:, :-tau]
        b = x[:, tau:]
        ans[f"lag_{tau}"] = float(np.mean(a * b) - np.mean(a) * np.mean(b))
    return ans


def decode_detector_samples(
    sample_circuit: stim.Circuit,
    decoder_circuit: Optional[stim.Circuit] = None,
    shots: int = 10_000,
    seed: Optional[int] = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Sample detector records and decode with PyMatching.

    sample_circuit is the circuit that generates the data. decoder_circuit is the
    circuit used to build the detector error model and decoder. Use the same
    circuit for a matched decoder and the baseline circuit for a mismatched
    decoder.
    """
    decoder_circuit = decoder_circuit or sample_circuit
    dem = decoder_circuit.detector_error_model(decompose_errors=True)
    matching = pymatching.Matching.from_detector_error_model(dem)
    sampler = sample_circuit.compile_detector_sampler(seed=seed)
    dets, obs = sampler.sample(shots, separate_observables=True)
    predictions = matching.decode_batch(dets)
    logical_failures = np.any(predictions != obs, axis=1)
    return dets, obs, logical_failures


def compute_direct_metrics(
    sample_circuit: stim.Circuit,
    rounds: int,
    physical_error_rate: float,
    shots: int,
    decoder_circuit: Optional[stim.Circuit] = None,
    silent_weight_cutoff: int = 0,
    max_autocorr_lag: int = 10,
    seed: Optional[int] = None,
    decoder_name: str = "pymatching",
) -> DirectMetrics:
    dets, _obs, failures = decode_detector_samples(
        sample_circuit=sample_circuit,
        decoder_circuit=decoder_circuit,
        shots=shots,
        seed=seed,
    )
    detector_weight = np.sum(dets, axis=1)
    p_logical = float(np.mean(failures))
    silent_mask = detector_weight <= silent_weight_cutoff
    silent_failure_rate = float(np.mean(failures & silent_mask))
    if np.any(silent_mask):
        conditional_silent = float(np.mean(failures[silent_mask]))
    else:
        conditional_silent = 0.0
    rates = np.mean(dets, axis=0) if dets.shape[1] else np.array([], dtype=float)
    return DirectMetrics(
        shots=shots,
        rounds=rounds,
        physical_error_rate=physical_error_rate,
        logical_error_rate=p_logical,
        logical_error_rate_per_cycle=per_cycle_logical_error_rate(p_logical, rounds),
        detector_event_rate_mean=float(np.mean(rates)) if len(rates) else 0.0,
        detector_event_rate_max=float(np.max(rates)) if len(rates) else 0.0,
        detector_event_rate_vector=[float(x) for x in rates],
        detector_autocorrelation=detector_autocorrelation(dets, max_lag=max_autocorr_lag),
        silent_failure_rate=silent_failure_rate,
        conditional_silent_failure_rate=conditional_silent,
        mean_detector_weight=float(np.mean(detector_weight)),
        decoder=decoder_name,
    )


def decoder_mismatch_penalty(p_wrong: float, p_matched: float) -> dict[str, float]:
    """Return both ratio and difference mismatch penalties."""
    ratio = float("inf") if p_matched == 0 and p_wrong > 0 else (float(p_wrong / p_matched) if p_matched else 1.0)
    return {
        "ratio": ratio,
        "difference": float(p_wrong - p_matched),
    }


def first_threshold_crossing(rows: list[dict], strength_key: str, logical_key: str, target: float):
    """Small helper for adversarial fault-threshold scans."""
    ordered = sorted(rows, key=lambda r: r[strength_key])
    for row in ordered:
        if row[logical_key] >= target:
            return row[strength_key], row
    return None, None
