from __future__ import annotations

from pathlib import Path
from typing import Optional

import stim

from .circuit_builders import NoiseModel, build_surface_memory_circuit
from .faults import TextInjectionRule
from .surface_location_scans import build_surface_memory_circuit_with_location_fault

#Uses .stim from build_final_sec_templates to make a circuit, this is used in run_experiments.py


ROOT = Path(__file__).resolve().parents[2]


ONE_QUBIT_CLIFFORDS = {
    "H", "S", "SQRT_X", "SQRT_X_DAG", "SQRT_Y", "SQRT_Y_DAG",
    "X", "Y", "Z",
}

TWO_QUBIT_GATES = {
    "CX", "CNOT", "CZ", "YCX", "CY", "XCZ",
}

RESET_GATES = {
    "R", "RZ", "RX", "RY",
}

MEASUREMENT_GATES = {
    "M", "MZ", "MX", "MY",
}

MEASURE_RESET_GATES = {
    "MR", "MRZ", "MRX", "MRY",
}


def _gate_and_targets(line: str) -> tuple[str, list[str]] | None:
    stripped = line.strip()
    if not stripped or stripped.startswith("#"):
        return None
    if stripped.endswith("{") or stripped == "}":
        return None

    parts = stripped.split()
    if not parts:
        return None

    gate = parts[0].split("(")[0]
    targets = parts[1:]
    return gate, targets


def _numeric_targets(targets: list[str]) -> list[str]:
    return [t for t in targets if t.lstrip("-").isdigit()]


def _paired_targets(targets: list[str]) -> list[str]:
    clean = _numeric_targets(targets)
    return clean[:len(clean) - (len(clean) % 2)]


def _measurement_flip_gate(gate: str) -> str:
    # A bit flip before a Z-basis measurement is represented by X_ERROR.
    # A bit flip before an X-basis measurement is represented by Z_ERROR.
    # For Y-basis, choose X_ERROR as a simple anticommute error.
    if gate in {"MX", "MRX"}:
        return "Z_ERROR"
    return "X_ERROR"


def add_baseline_noise_to_template(circuit_text: str, noise: NoiseModel) -> str:
    """Insert a simple circuit-level stochastic noise model into a noiseless template.

    Intended for final Shor/Steane .stim templates.

    Assumptions:
    - The template is structurally correct and contains DETECTOR and OBSERVABLE_INCLUDE.
    - The template uses ordinary Stim gates such as R, H, CX, M.
    - The template itself is noiseless.
    """

    out: list[str] = []

    for line in circuit_text.splitlines():
        parsed = _gate_and_targets(line)
        if parsed is None:
            out.append(line)
            continue

        gate, targets = parsed
        clean = _numeric_targets(targets)
        pairs = _paired_targets(targets)
        indent = line[:len(line) - len(line.lstrip())]

        # Measurement readout noise goes immediately before measurement.
        if gate in MEASUREMENT_GATES | MEASURE_RESET_GATES:
            p = noise.before_measure_flip_probability
            if p > 0 and clean:
                flip_gate = _measurement_flip_gate(gate)
                out.append(f"{indent}{flip_gate}({p}) {' '.join(clean)}")

        out.append(line)

        # Reset/prep noise goes immediately after reset.
        if gate in RESET_GATES | MEASURE_RESET_GATES:
            p = noise.after_reset_flip_probability
            if p > 0 and clean:
                # This is a bit-flip after reset. For RX/RY, refine later if needed.
                out.append(f"{indent}X_ERROR({p}) {' '.join(clean)}")

        # Clifford gate noise.
        if gate in ONE_QUBIT_CLIFFORDS:
            p = noise.after_clifford_depolarization
            if p > 0 and clean:
                out.append(f"{indent}DEPOLARIZE1({p}) {' '.join(clean)}")

        if gate in TWO_QUBIT_GATES:
            p = noise.after_clifford_depolarization
            if p > 0 and pairs:
                out.append(f"{indent}DEPOLARIZE2({p}) {' '.join(pairs)}")

    return "\n".join(out) + "\n"


def _fault_instruction_for_line(
    gate: str,
    targets: list[str],
    fault: dict,
    indent: str,
) -> list[str]:
    p = float(fault["probability"])
    if p <= 0:
        return []

    clean = _numeric_targets(targets)
    pairs = _paired_targets(targets)

    target_qubit = fault.get("target_qubit")
    if target_qubit is not None:
        clean = [t for t in clean if int(t) == int(target_qubit)]
        pairs = [
            x
            for i in range(0, len(_paired_targets(targets)), 2)
            for x in _paired_targets(targets)[i:i + 2]
            if str(target_qubit) in _paired_targets(targets)[i:i + 2]
        ]

    noise_gate = fault.get("noise_gate")
    pauli = str(fault.get("pauli", "X")).upper()

    if noise_gate:
        if noise_gate.endswith("2"):
            if not pairs:
                return []
            return [f"{indent}{noise_gate}({p}) {' '.join(pairs)}"]
        if not clean:
            return []
        return [f"{indent}{noise_gate}({p}) {' '.join(clean)}"]

    # No explicit noise_gate was given, so infer from pauli/kind.
    if len(pauli) == 1:
        if not clean:
            return []
        if pauli not in {"X", "Y", "Z"}:
            raise ValueError(f"Unsupported one-qubit fault pauli: {pauli}")
        return [f"{indent}{pauli}_ERROR({p}) {' '.join(clean)}"]

    if len(pauli) == 2:
        if not pairs:
            return []
        q0, q1 = pairs[0], pairs[1]
        targets_out = []
        if pauli[0] != "I":
            targets_out.append(f"{pauli[0]}{q0}")
        if pauli[1] != "I":
            targets_out.append(f"{pauli[1]}{q1}")
        if not targets_out:
            return []
        return [f"{indent}CORRELATED_ERROR({p}) {' '.join(targets_out)}"]

    if pauli in {"DEPOL2", "DEPOLARIZE2"}:
        if not pairs:
            return []
        return [f"{indent}DEPOLARIZE2({p}) {' '.join(pairs)}"]

    raise ValueError(f"Unsupported fault specification: {fault}")


def _as_list(x):
    if x is None:
        return []
    if isinstance(x, str):
        return [x]
    return list(x)


def _role_matches(template_role: str, fault: dict) -> bool:
    """Match a fault specification against a QEC_ROLE tag.

    Supports:
    - exact matching:
        {"role": "ancilla_measurement:z12:r0:Z_basis", "exact_role_match": true}

    - prefix matching, default:
        {"role": "ancilla_measurement:z12"}

      This matches:
        ancilla_measurement:z12:r0:Z_basis
        ancilla_measurement:z12:r1:Z_basis
        ...

    - explicit prefix matching:
        {"role_prefix": "data_ancilla_coupling:z12"}

    - contains filtering:
        {"role": "data_ancilla_coupling:z12", "role_contains": "step01"}

      This matches only role tags containing "step01".
    """

    role = fault.get("role")
    role_prefix = fault.get("role_prefix")
    role_contains = _as_list(fault.get("role_contains"))
    exact_role_match = bool(fault.get("exact_role_match", False))

    if role_prefix is not None:
        ok = template_role.startswith(role_prefix)
    elif role is not None:
        if exact_role_match:
            ok = template_role == role
        else:
            ok = template_role == role or template_role.startswith(role + ":")
    else:
        ok = True

    if role_contains:
        ok = ok and all(token in template_role for token in role_contains)

    return ok


def inject_role_fault_into_template(circuit_text: str, fault: Optional[dict]) -> str:
    """Inject a fault at tagged QEC_ROLE locations in a final SEC template.

    The important change:
    - role matching now supports prefix matching across rounds.
    - if zero locations match, this raises an error instead of silently doing nothing.
    """

    if not fault or float(fault.get("probability", 0.0)) <= 0:
        return circuit_text

    mode = fault.get("mode", "after")
    if mode not in {"before", "after"}:
        raise ValueError("fault.mode must be 'before' or 'after'")

    require_match = fault.get("require_match", True)

    out: list[str] = []
    pending_role: Optional[str] = None
    all_roles: list[str] = []
    matched_roles: list[str] = []
    inserted_instructions = 0

    for line in circuit_text.splitlines():
        stripped = line.strip()

        if stripped.startswith("# QEC_ROLE "):
            pending_role = stripped.replace("# QEC_ROLE ", "").strip()
            all_roles.append(pending_role)
            out.append(line)
            continue

        parsed = _gate_and_targets(line)

        if parsed is not None and pending_role is not None and _role_matches(pending_role, fault):
            gate, targets = parsed
            indent = line[:len(line) - len(line.lstrip())]

            insertion = _fault_instruction_for_line(
                gate=gate,
                targets=targets,
                fault=fault,
                indent=indent,
            )

            matched_roles.append(pending_role)
            inserted_instructions += len(insertion)

            if mode == "before":
                out.extend(insertion)
                out.append(line)
            else:
                out.append(line)
                out.extend(insertion)

            pending_role = None
            continue

        out.append(line)

        if parsed is not None:
            pending_role = None

    if require_match and inserted_instructions == 0:
        requested = fault.get("role_prefix") or fault.get("role") or "<no role specified>"
        unique_roles = sorted(set(all_roles))

        suggestions = [
            r for r in unique_roles
            if str(requested).split(":")[0] in r
        ][:30]

        suggestion_text = "\n".join(f"  - {r}" for r in suggestions)

        raise ValueError(
            "Fault injection matched zero QEC_ROLE locations.\n"
            f"Requested role/prefix: {requested}\n"
            f"Fault dict: {fault}\n\n"
            "This usually means the config role does not match the .stim template anchors.\n"
            "Example available roles:\n"
            f"{suggestion_text}"
        )

    print(
        f"[fault injection] inserted {inserted_instructions} instruction(s) "
        f"at {len(matched_roles)} QEC_ROLE location(s)."
    )

    return "\n".join(out) + "\n"


def _surface_text_rule_from_fault(fault: Optional[dict]) -> Optional[TextInjectionRule]:
    if not fault:
        return None

    if "match_gates" not in fault:
        return None

    return TextInjectionRule(
        mode=fault.get("mode", "after"),
        match_gates=tuple(fault["match_gates"]),
        noise_gate=fault["noise_gate"],
        probability=float(fault["probability"]),
        target_qubit=fault.get("target_qubit"),
    )


def build_final_sec_circuit(
    exp: dict,
    noise: NoiseModel,
    fault_dict: Optional[dict] = None,
) -> stim.Circuit:
    """Build a final benchmark SEC circuit.

    Surface code:
        Generated directly by Stim.

    Shor / Steane:
        Loaded from a validated .stim template transcribed from the final paper.
    """

    family = exp["family"].lower()
    basis = exp.get("basis", "z")
    rounds = int(exp["rounds"])

    if family == "surface":
        if exp.get("surface_location_fault"):
            return build_surface_memory_circuit_with_location_fault(
                distance=int(exp["distance"]),
                rounds=rounds,
                basis=basis,
                noise=noise,
                surface_location_fault=exp["surface_location_fault"],
            )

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
        else:
            rule = _surface_text_rule_from_fault(fault_dict)

        return build_surface_memory_circuit(
            distance=int(exp["distance"]),
            rounds=rounds,
            basis=basis,
            noise=noise,
            text_injection_rule=rule,
        )

    template_path = exp.get("template_path")
    if not template_path:
        raise ValueError(
            "Final Shor/Steane SEC experiments require exp['template_path'] "
            "pointing to a validated .stim circuit template."
        )

    path = ROOT / template_path
    if not path.exists():
        raise FileNotFoundError(f"Final SEC template not found: {path}")

    text = path.read_text()

    text = inject_role_fault_into_template(text, fault_dict)
    text = add_baseline_noise_to_template(text, noise)

    circuit = stim.Circuit(text)

    if circuit.num_detectors == 0:
        raise ValueError(f"Template {path} has no DETECTOR annotations.")
    if circuit.num_observables == 0:
        raise ValueError(f"Template {path} has no OBSERVABLE_INCLUDE annotation.")

    return circuit