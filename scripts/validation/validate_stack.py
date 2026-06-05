#!/usr/bin/env python3
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import stim
import pymatching
import sinter

from exp.circuit_builders import NoiseModel, build_css_memory_circuit, build_surface_memory_circuit
from exp.code_definitions import get_code
from exp.metrics import compute_direct_metrics


def main() -> None:
    print("Stim:", stim.__version__)
    print("PyMatching:", pymatching.__version__)
    print("sinter:", sinter.__version__)

    noise = NoiseModel(
        after_clifford_depolarization=0.001,
        before_round_data_depolarization=0.001,
        before_measure_flip_probability=0.001,
        after_reset_flip_probability=0.001,
    )

    rep = get_code("repetition", distance=3)
    circuit = build_css_memory_circuit(rep, rounds=3, basis="z", noise=noise)
    print("repetition circuit qubits/dets/obs:", circuit.num_qubits, circuit.num_detectors, circuit.num_observables)
    _ = circuit.detector_error_model(decompose_errors=True)
    m = compute_direct_metrics(circuit, rounds=3, physical_error_rate=0.001, shots=1000, seed=1)
    print("repetition logical error rate:", m.logical_error_rate)

    surf = build_surface_memory_circuit(distance=3, rounds=3, basis="x", noise=noise)
    print("surface circuit qubits/dets/obs:", surf.num_qubits, surf.num_detectors, surf.num_observables)
    _ = surf.detector_error_model(decompose_errors=True)

    print(r"""
   |\---/|
   | ,_, |
    \_`_/-..----.
 ___/ `   ' ,""+ \  Yay!
(__...'   __\    |`.___.';
  (_,...'(_,.`__)/'.....+
    """)

    print("Validation complete Boss.")



if __name__ == "__main__":
    main()
