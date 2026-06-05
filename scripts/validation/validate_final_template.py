#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import stim


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("template", help="Path to .stim template")
    parser.add_argument("--shots", type=int, default=100)
    args = parser.parse_args()

    path = Path(args.template)

    if not path.exists():
        raise FileNotFoundError(path)

    print(f"Reading {path}")
    circuit = stim.Circuit(path.read_text())

    print("Qubits:", circuit.num_qubits)
    print("Measurements:", circuit.num_measurements)
    print("Detectors:", circuit.num_detectors)
    print("Observables:", circuit.num_observables)

    if circuit.num_detectors == 0:
        raise ValueError("Template has no DETECTOR annotations.")

    if circuit.num_observables == 0:
        raise ValueError("Template has no OBSERVABLE_INCLUDE annotations.")

    print("Building detector error model...")
    dem = circuit.detector_error_model(decompose_errors=True)

    print("DEM errors:", dem.num_errors)
    print("DEM detectors:", dem.num_detectors)
    print("DEM observables:", dem.num_observables)

    print("Sampling noiseless detector events...")
    sampler = circuit.compile_detector_sampler()
    dets, obs = sampler.sample(args.shots, separate_observables=True)

    det_count = int(np.sum(dets))
    obs_count = int(np.sum(obs))

    print("Noiseless detector clicks:", det_count)
    print("Noiseless observable flips:", obs_count)

    if det_count != 0:
        raise ValueError(
            "Noiseless circuit produced detector events. "
            "Your DETECTOR annotations or state preparation are probably wrong."
        )

    if obs_count != 0:
        raise ValueError(
            "Noiseless circuit produced observable flips. "
            "Your logical observable or preparation is probably wrong."
        )

    print(r"""
    |\---/|
    | ,_, |
        \_`_/-..----.
    ___/ `   ' ,""+ \  Yay!
    (__...'   __\    |`.___.';
    (_,...'(_,.`__)/'.....+
        """)
    print("Template validation passed Boss.")


if __name__ == "__main__":
    main()