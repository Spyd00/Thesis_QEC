from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional

import stim

from .code_definitions import CssCode
from .faults import FaultSpec, TextInjectionRule, inject_text_rule_into_circuit_text

""" 
Builds Stim quantum error-correction memory circuits for repeated syndrome extraction, including generic CSS-code circuits and Stim-generated rotated surface-code circuits. 
Supports configurable circuit-level noise and targeted fault injection for testing logical memory behavior.
"""


@dataclass(frozen=True)
class NoiseModel:
    """Baseline stochastic circuit-level noise model."""

    after_clifford_depolarization: float = 0.0
    before_round_data_depolarization: float = 0.0
    before_measure_flip_probability: float = 0.0
    after_reset_flip_probability: float = 0.0

    @staticmethod
    def from_dict(d: Optional[dict]) -> "NoiseModel":
        d = d or {}
        return NoiseModel(
            after_clifford_depolarization=float(d.get("after_clifford_depolarization", 0.0)),
            before_round_data_depolarization=float(d.get("before_round_data_depolarization", 0.0)),
            before_measure_flip_probability=float(d.get("before_measure_flip_probability", 0.0)),
            after_reset_flip_probability=float(d.get("after_reset_flip_probability", 0.0)),
        )


class CircuitBuilder:
    """Small wrapper tracking measurement record indices while building Stim circuits."""

    def __init__(self):
        self.c = stim.Circuit()
        self.num_measurements = 0

    def append(self, name: str, targets: Iterable = (), arg=None) -> None:
        if arg is None:
            self.c.append(name, list(targets))
        else:
            self.c.append(name, list(targets), arg)

    def tick(self) -> None:
        self.c.append("TICK")

    def measure(self, targets: list[int]) -> list[int]:
        self.c.append("M", targets)
        indices = list(range(self.num_measurements, self.num_measurements + len(targets)))
        self.num_measurements += len(targets)
        return indices

    def detector_from_measurements(self, measurement_indices: Iterable[int], coords: Iterable[float] = ()) -> None:
        rec_targets = [stim.target_rec(i - self.num_measurements) for i in measurement_indices]
        self.c.append("DETECTOR", rec_targets, list(coords))

    def observable_from_measurements(self, measurement_indices: Iterable[int], observable_index: int = 0) -> None:
        rec_targets = [stim.target_rec(i - self.num_measurements) for i in measurement_indices]
        self.c.append("OBSERVABLE_INCLUDE", rec_targets, observable_index)


def _append_1q_pauli_error(cb: CircuitBuilder, pauli: str, p: float, q: int) -> None:
    pauli = pauli.upper()
    if p <= 0:
        return
    if pauli == "X":
        cb.append("X_ERROR", [q], p)
    elif pauli == "Y":
        cb.append("Y_ERROR", [q], p)
    elif pauli == "Z":
        cb.append("Z_ERROR", [q], p)
    elif pauli in {"DEPOL1", "DEPOLARIZE1"}:
        cb.append("DEPOLARIZE1", [q], p)
    else:
        raise ValueError(f"Unsupported one-qubit Pauli/noise: {pauli}")


def _pauli_target(pauli: str, q: int):
    p = pauli.upper()
    if p == "I":
        return None
    if p == "X":
        return stim.target_x(q)
    if p == "Y":
        return stim.target_y(q)
    if p == "Z":
        return stim.target_z(q)
    raise ValueError(f"Unsupported Pauli character {pauli!r}")


def _append_2q_pauli_error(cb: CircuitBuilder, pauli_pair: str, p: float, q1: int, q2: int) -> None:
    pp = pauli_pair.upper()
    if p <= 0:
        return
    if pp in {"DEPOL2", "DEPOLARIZE2"}:
        cb.append("DEPOLARIZE2", [q1, q2], p)
        return
    if len(pp) != 2:
        raise ValueError("Two-qubit CNOT fault pauli must be like IX, XI, XX, IZ, ZI, ZZ, or depol2.")
    targets = []
    t1 = _pauli_target(pp[0], q1)
    t2 = _pauli_target(pp[1], q2)
    if t1 is not None:
        targets.append(t1)
    if t2 is not None:
        targets.append(t2)
    if targets:
        cb.append("CORRELATED_ERROR", targets, p)


def _maybe_depolarize1(cb: CircuitBuilder, p: float, targets: list[int]) -> None:
    if p > 0 and targets:
        cb.append("DEPOLARIZE1", targets, p)


def _maybe_depolarize2(cb: CircuitBuilder, p: float, q1: int, q2: int) -> None:
    if p > 0:
        cb.append("DEPOLARIZE2", [q1, q2], p)


def _round_is_active(fault: Optional[FaultSpec], r: int) -> bool:
    return fault is not None and fault.active_on_round(r)


def _matches_check_fault(fault: Optional[FaultSpec], kind: str, check_type: str, check_index: int, r: int) -> bool:
    return (
        _round_is_active(fault, r)
        and fault.kind == kind
        and fault.check_type == check_type
        and fault.check_index == check_index
    )


def build_css_memory_circuit(
    code: CssCode,
    rounds: int,
    basis: str = "z",
    noise: Optional[NoiseModel] = None,
    fault: Optional[FaultSpec] = None,
) -> stim.Circuit:
    """Build an explicit repeated-syndrome-extraction CSS memory circuit.

    basis='z': prepare data in |0>, track logical-Z memory, close Z-checks at
    the final data measurement.

    basis='x': prepare data in |+>, track logical-X memory, close X-checks at
    the final data measurement.

    The first syndrome round has no detector because its raw result can depend
    on the initial encoded/gauge state. Later detectors compare repeated check
    outcomes across time. This is a standard way of turning repeated syndrome
    measurements into detection events.
    """
    if rounds < 1:
        raise ValueError("rounds must be >= 1")
    if basis not in {"x", "z"}:
        raise ValueError("basis must be 'x' or 'z'")

    noise = noise or NoiseModel()
    cb = CircuitBuilder()

    data = list(range(code.n_data))
    n_checks = len(code.x_checks) + len(code.z_checks)
    ancilla_start = code.n_data
    x_ancillas = list(range(ancilla_start, ancilla_start + len(code.x_checks)))
    z_ancillas = list(range(ancilla_start + len(code.x_checks), ancilla_start + n_checks))

    # Initial logical state.
    cb.append("R", data)
    if noise.after_reset_flip_probability > 0:
        cb.append("X_ERROR", data, noise.after_reset_flip_probability)
    if basis == "x":
        cb.append("H", data)
        _maybe_depolarize1(cb, noise.after_clifford_depolarization, data)
    cb.tick()

    previous_x_measurements: list[int | None] = [None] * len(code.x_checks)
    previous_z_measurements: list[int | None] = [None] * len(code.z_checks)

    for r in range(rounds):
        if noise.before_round_data_depolarization > 0:
            cb.append("DEPOLARIZE1", data, noise.before_round_data_depolarization)

        # X stabilizers: prepare ancilla |+>, CNOT ancilla -> data, measure ancilla in X basis.
        for ci, support in enumerate(code.x_checks):
            a = x_ancillas[ci]
            cb.append("R", [a])
            if noise.after_reset_flip_probability > 0:
                cb.append("X_ERROR", [a], noise.after_reset_flip_probability)
            if _matches_check_fault(fault, "check_reset", "x", ci, r):
                _append_1q_pauli_error(cb, fault.pauli, fault.probability, a)
            cb.append("H", [a])
            _maybe_depolarize1(cb, noise.after_clifford_depolarization, [a])
            for cj, d in enumerate(support):
                cb.append("CX", [a, d])
                _maybe_depolarize2(cb, noise.after_clifford_depolarization, a, d)
                if _matches_check_fault(fault, "check_cnot", "x", ci, r) and fault.cnot_index == cj:
                    _append_2q_pauli_error(cb, fault.pauli, fault.probability, a, d)
            cb.append("H", [a])
            _maybe_depolarize1(cb, noise.after_clifford_depolarization, [a])
            if noise.before_measure_flip_probability > 0:
                cb.append("X_ERROR", [a], noise.before_measure_flip_probability)
            if _matches_check_fault(fault, "check_measurement", "x", ci, r):
                cb.append("X_ERROR", [a], fault.probability)
            m = cb.measure([a])[0]
            if previous_x_measurements[ci] is not None:
                cb.detector_from_measurements([previous_x_measurements[ci], m], coords=[ci, 0, r])
            previous_x_measurements[ci] = m
            cb.tick()

        # Z stabilizers: prepare ancilla |0>, CNOT data -> ancilla, measure ancilla in Z basis.
        for ci, support in enumerate(code.z_checks):
            a = z_ancillas[ci]
            cb.append("R", [a])
            if noise.after_reset_flip_probability > 0:
                cb.append("X_ERROR", [a], noise.after_reset_flip_probability)
            if _matches_check_fault(fault, "check_reset", "z", ci, r):
                _append_1q_pauli_error(cb, fault.pauli, fault.probability, a)
            for cj, d in enumerate(support):
                cb.append("CX", [d, a])
                _maybe_depolarize2(cb, noise.after_clifford_depolarization, d, a)
                if _matches_check_fault(fault, "check_cnot", "z", ci, r) and fault.cnot_index == cj:
                    _append_2q_pauli_error(cb, fault.pauli, fault.probability, d, a)
            if noise.before_measure_flip_probability > 0:
                cb.append("X_ERROR", [a], noise.before_measure_flip_probability)
            if _matches_check_fault(fault, "check_measurement", "z", ci, r):
                cb.append("X_ERROR", [a], fault.probability)
            m = cb.measure([a])[0]
            if previous_z_measurements[ci] is not None:
                cb.detector_from_measurements([previous_z_measurements[ci], m], coords=[ci, 1, r])
            previous_z_measurements[ci] = m
            cb.tick()

        if _round_is_active(fault, r) and fault.kind == "data_after_round":
            if fault.data_qubit is None:
                raise ValueError("data_after_round fault requires data_qubit")
            _append_1q_pauli_error(cb, fault.pauli, fault.probability, fault.data_qubit)
            cb.tick()

    # Final data measurement closes the chosen basis and defines the logical observable.
    if basis == "x":
        cb.append("H", data)
        _maybe_depolarize1(cb, noise.after_clifford_depolarization, data)

    if noise.before_measure_flip_probability > 0:
        cb.append("X_ERROR", data, noise.before_measure_flip_probability)
    if fault is not None and fault.kind == "final_data_measurement":
        if fault.data_qubit is None:
            raise ValueError("final_data_measurement fault requires data_qubit")
        cb.append("X_ERROR", [fault.data_qubit], fault.probability)

    final_m = cb.measure(data)

    if basis == "z":
        for ci, support in enumerate(code.z_checks):
            ms = [final_m[q] for q in support]
            if previous_z_measurements[ci] is not None:
                cb.detector_from_measurements(ms + [previous_z_measurements[ci]], coords=[ci, 1, rounds])
        cb.observable_from_measurements([final_m[q] for q in code.logical_z], observable_index=0)
    else:
        for ci, support in enumerate(code.x_checks):
            ms = [final_m[q] for q in support]
            if previous_x_measurements[ci] is not None:
                cb.detector_from_measurements(ms + [previous_x_measurements[ci]], coords=[ci, 0, rounds])
        cb.observable_from_measurements([final_m[q] for q in code.logical_x], observable_index=0)

    return cb.c


def build_surface_memory_circuit(
    distance: int,
    rounds: int,
    basis: str = "x",
    noise: Optional[NoiseModel] = None,
    text_injection_rule: Optional[TextInjectionRule] = None,
) -> stim.Circuit:
    """Build a Stim-generated rotated surface-code memory circuit.

    For the surface code, prefer Stim's generated circuit as the initial trusted
    baseline. Local systematic insertions can be added with TextInjectionRule.
    """
    noise = noise or NoiseModel()
    task = f"surface_code:rotated_memory_{basis.lower()}"
    circuit = stim.Circuit.generated(
        task,
        distance=distance,
        rounds=rounds,
        after_clifford_depolarization=noise.after_clifford_depolarization,
        before_round_data_depolarization=noise.before_round_data_depolarization,
        before_measure_flip_probability=noise.before_measure_flip_probability,
        after_reset_flip_probability=noise.after_reset_flip_probability,
    )
    if text_injection_rule is not None:
        circuit = stim.Circuit(inject_text_rule_into_circuit_text(str(circuit), text_injection_rule))
    return circuit
