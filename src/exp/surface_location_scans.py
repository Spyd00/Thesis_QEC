from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import stim

from .circuit_builders import NoiseModel, build_surface_memory_circuit


STRUCTURAL_GATES = {
    "R", "RX", "RY", "RZ",
    "M", "MX", "MY", "MZ",
    "MR", "MRX", "MRY", "MRZ",
    "CX", "CNOT", "CZ"
}

RESET_GATES = {"R", "RX", "RY", "RZ"}
MEASUREMENT_GATES = {"M", "MX", "MY", "MZ", "MR", "MRX", "MRY", "MRZ"}
TWO_QUBIT_GATES = {"CX", "CNOT", "CZ"}

NON_OPERATION_GATES = {
    "TICK",
    "QUBIT_COORDS",
    "DETECTOR",
    "OBSERVABLE_INCLUDE",
    "SHIFT_COORDS",
}


def flatten_circuit(circuit: stim.Circuit) -> stim.Circuit:
    """Return a circuit with REPEAT blocks expanded.

    Precise occurrence targeting only makes sense on a flattened circuit.
    """
    if not hasattr(circuit, "flattened"):
        raise RuntimeError(
            "Your installed Stim version does not expose circuit.flattened(). "
            "Upgrade Stim or use target_qubit/target_pair scans instead."
        )
    return circuit.flattened()


def gate_name_from_line(line: str) -> str | None:
    stripped = line.strip()
    if not stripped or stripped.startswith("#"):
        return None
    if stripped.endswith("{") or stripped == "}":
        return None

    first = stripped.split()[0]
    return first.split("(")[0]


def numeric_targets_from_line(line: str) -> list[int]:
    parts = line.strip().split()
    if len(parts) <= 1:
        return []

    out: list[int] = []
    for token in parts[1:]:
        if token.lstrip("-").isdigit():
            out.append(int(token))
    return out


def target_pairs(targets: list[int]) -> list[tuple[int, int]]:
    return [
        (targets[i], targets[i + 1])
        for i in range(0, len(targets) - 1, 2)
    ]


def role_for_gate(gate: str) -> str:
    if gate in MEASUREMENT_GATES:
        return "measurement"
    if gate in RESET_GATES:
        return "reset"
    if gate in TWO_QUBIT_GATES:
        return "coupling"
    return "other"


def circuit_lines(circuit: stim.Circuit) -> list[str]:
    return str(circuit).splitlines()


def enumerate_surface_locations(circuit: stim.Circuit) -> list[dict[str, Any]]:
    """Enumerate structural gate locations in a flattened surface-code circuit.

    Returns rows with stable occurrence indices among structural gates only.
    Noise instructions are ignored.
    """

    flat = flatten_circuit(circuit)
    rows: list[dict[str, Any]] = []

    tick = 0
    structural_occurrence = 0
    per_gate_occurrence: dict[str, int] = {}

    for line_index, line in enumerate(circuit_lines(flat)):
        gate = gate_name_from_line(line)

        if gate is None:
            continue

        if gate == "TICK":
            tick += 1
            continue

        if gate in NON_OPERATION_GATES:
            continue

        if gate not in STRUCTURAL_GATES:
            continue

        targets = numeric_targets_from_line(line)
        pairs = target_pairs(targets)

        gate_occ = per_gate_occurrence.get(gate, 0)
        per_gate_occurrence[gate] = gate_occ + 1

        rows.append(
            {
                "location_id": structural_occurrence,
                "line_index": line_index,
                "tick": tick,
                "gate": gate,
                "gate_occurrence": gate_occ,
                "role": role_for_gate(gate),
                "targets": " ".join(str(t) for t in targets),
                "pairs": " ".join(f"{a}-{b}" for a, b in pairs),
                "raw_line": line.strip(),
            }
        )

        structural_occurrence += 1

    return rows


def _fault_matches_location(
    *,
    fault: dict[str, Any],
    location_id: int,
    gate: str,
    targets: list[int],
    pairs: list[tuple[int, int]],
    tick: int,
    gate_occurrence: int,
) -> bool:
    match_gates = fault.get("match_gates")
    if match_gates is not None and gate not in set(match_gates):
        return False

    if "location_id" in fault and fault["location_id"] is not None:
        return location_id == int(fault["location_id"])

    if "gate_occurrence" in fault and fault["gate_occurrence"] is not None:
        if gate_occurrence != int(fault["gate_occurrence"]):
            return False

    if "tick" in fault and fault["tick"] is not None:
        if tick != int(fault["tick"]):
            return False

    if "target_qubit" in fault and fault["target_qubit"] is not None:
        if int(fault["target_qubit"]) not in targets:
            return False

    if "target_pair" in fault and fault["target_pair"] is not None:
        wanted = tuple(int(x) for x in fault["target_pair"])
        if wanted not in pairs:
            return False

    return True


def _targets_for_fault(
    *,
    fault: dict[str, Any],
    gate: str,
    targets: list[int],
    pairs: list[tuple[int, int]],
) -> list[int]:
    if "target_pair" in fault and fault["target_pair"] is not None:
        a, b = [int(x) for x in fault["target_pair"]]
        return [a, b]

    if "target_qubit" in fault and fault["target_qubit"] is not None:
        return [int(fault["target_qubit"])]

    if gate in TWO_QUBIT_GATES:
        if not pairs:
            return []
        out: list[int] = []
        for a, b in pairs:
            out.extend([a, b])
        return out

    return targets


def _noise_instruction(fault: dict[str, Any], gate: str, targets: list[int]) -> str | None:
    probability = float(fault["probability"])
    if probability <= 0:
        return None

    noise_gate = fault.get("noise_gate")
    pauli = str(fault.get("pauli", "")).upper()

    if not targets:
        return None

    target_text = " ".join(str(t) for t in targets)

    if noise_gate:
        return f"{noise_gate}({probability}) {target_text}"

    if len(pauli) == 1:
        if pauli not in {"X", "Y", "Z"}:
            raise ValueError(f"Unsupported one-qubit Pauli fault: {pauli}")
        return f"{pauli}_ERROR({probability}) {target_text}"

    if len(pauli) == 2:
        if len(targets) < 2:
            raise ValueError("Two-qubit Pauli fault requires two targets.")

        q0, q1 = targets[0], targets[1]
        corr_targets = []

        if pauli[0] != "I":
            corr_targets.append(f"{pauli[0]}{q0}")
        if pauli[1] != "I":
            corr_targets.append(f"{pauli[1]}{q1}")

        if not corr_targets:
            return None

        return f"CORRELATED_ERROR({probability}) {' '.join(corr_targets)}"

    raise ValueError(
        "Surface location fault must specify either noise_gate or pauli."
    )


def inject_surface_location_fault(
    circuit: stim.Circuit,
    fault: dict[str, Any] | None,
) -> stim.Circuit:
    """Inject a localized fault into a flattened surface-code circuit.

    Supported examples:

    1. One measured qubit, every matching measurement:
        {
          "match_gates": ["M", "MR"],
          "target_qubit": 5,
          "mode": "before",
          "noise_gate": "X_ERROR",
          "probability": 0.01
        }

    2. One exact structural location:
        {
          "location_id": 123,
          "mode": "after",
          "pauli": "X",
          "probability": 0.01
        }

    3. One exact CX pair, all matching appearances:
        {
          "match_gates": ["CX"],
          "target_pair": [4, 9],
          "mode": "after",
          "noise_gate": "DEPOLARIZE2",
          "probability": 0.01
        }
    """

    if not fault or float(fault.get("probability", 0.0)) <= 0:
        return circuit

    mode = fault.get("mode", "after")
    if mode not in {"before", "after"}:
        raise ValueError("surface_location_fault.mode must be 'before' or 'after'.")

    apply_to = fault.get("apply_to", "all_matches")
    if apply_to not in {"all_matches", "first_match"}:
        raise ValueError("surface_location_fault.apply_to must be 'all_matches' or 'first_match'.")

    flat = flatten_circuit(circuit)

    out: list[str] = []
    tick = 0
    location_id = 0
    per_gate_occurrence: dict[str, int] = {}
    injected_count = 0

    for line in circuit_lines(flat):
        gate = gate_name_from_line(line)

        if gate is None:
            out.append(line)
            continue

        if gate == "TICK":
            out.append(line)
            tick += 1
            continue

        if gate in NON_OPERATION_GATES:
            out.append(line)
            continue

        if gate not in STRUCTURAL_GATES:
            out.append(line)
            continue

        targets = numeric_targets_from_line(line)
        pairs = target_pairs(targets)

        gate_occ = per_gate_occurrence.get(gate, 0)
        per_gate_occurrence[gate] = gate_occ + 1

        matches = _fault_matches_location(
            fault=fault,
            location_id=location_id,
            gate=gate,
            targets=targets,
            pairs=pairs,
            tick=tick,
            gate_occurrence=gate_occ,
        )

        should_inject = matches and (
            apply_to == "all_matches" or injected_count == 0
        )

        noise = None
        if should_inject:
            selected_targets = _targets_for_fault(
                fault=fault,
                gate=gate,
                targets=targets,
                pairs=pairs,
            )
            noise = _noise_instruction(fault, gate, selected_targets)

        if should_inject and noise and mode == "before":
            out.append(noise)
            injected_count += 1

        out.append(line)

        if should_inject and noise and mode == "after":
            out.append(noise)
            injected_count += 1

        location_id += 1

    if injected_count == 0:
        raise ValueError(
            f"surface_location_fault matched no locations. Fault was: {fault}"
        )

    return stim.Circuit("\n".join(out) + "\n")


def build_surface_memory_circuit_with_location_fault(
    *,
    distance: int,
    rounds: int,
    basis: str,
    noise: NoiseModel,
    surface_location_fault: dict[str, Any] | None,
) -> stim.Circuit:
    base = build_surface_memory_circuit(
        distance=distance,
        rounds=rounds,
        basis=basis,
        noise=noise,
        text_injection_rule=None,
    )

    return inject_surface_location_fault(
        circuit=base,
        fault=surface_location_fault,
    )