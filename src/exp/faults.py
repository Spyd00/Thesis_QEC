from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional


@dataclass(frozen=True)
class FaultSpec:
    """A localized systematic fault for custom CSS circuits.

    Fields
    ------
    kind:
        One of: data_after_round, check_measurement, check_reset, check_cnot,
        final_data_measurement.
    probability:
        Fault probability/strength.
    pauli:
        X, Y, Z for one-qubit errors, or IX/XI/XX/IZ/ZI/ZZ/etc for two-qubit
        CNOT faults. Use depol2 for two-qubit depolarization.
    check_type:
        'x' or 'z' for check-specific faults.
    check_index:
        0-based stabilizer index within the selected x_checks or z_checks list.
    cnot_index:
        0-based CNOT position within the selected check.
    data_qubit:
        0-based data qubit index for data faults.
    rounds:
        'all' or a list of 0-based round indices.
    """

    kind: str
    probability: float
    pauli: str = "X"
    check_type: Optional[str] = None
    check_index: Optional[int] = None
    cnot_index: Optional[int] = None
    data_qubit: Optional[int] = None
    rounds: str | list[int] = "all"

    def active_on_round(self, r: int) -> bool:
        if self.rounds == "all":
            return True
        return r in set(self.rounds)

    @staticmethod
    def from_dict(d: Optional[dict]) -> Optional["FaultSpec"]:
        if not d:
            return None
        return FaultSpec(
            kind=d["kind"],
            probability=float(d["probability"]),
            pauli=d.get("pauli", "X"),
            check_type=d.get("check_type"),
            check_index=d.get("check_index"),
            cnot_index=d.get("cnot_index"),
            data_qubit=d.get("data_qubit"),
            rounds=d.get("rounds", "all"),
        )


@dataclass(frozen=True)
class TextInjectionRule:
    """Simple text-based local noise insertion for Stim-generated circuits.

    This is useful for early surface-code experiments when using
    stim.Circuit.generated(). It matches textual instruction lines, optionally
    filters target qubits, and inserts a one- or two-qubit error instruction.
    """

    mode: str                 # 'before' or 'after'
    match_gates: tuple[str, ...]
    noise_gate: str           # X_ERROR, Z_ERROR, Y_ERROR, DEPOLARIZE1, DEPOLARIZE2
    probability: float
    target_qubit: Optional[int] = None


def _line_gate_and_targets(stripped_line: str) -> tuple[str, list[str]] | None:
    if not stripped_line or stripped_line.startswith("#"):
        return None
    if stripped_line.endswith("{") or stripped_line == "}":
        return None
    parts = stripped_line.split()
    if not parts:
        return None
    gate = parts[0].split("(")[0]
    targets = parts[1:]
    return gate, targets


def _filter_single_targets(targets: Iterable[str], target_qubit: Optional[int]) -> list[str]:
    clean = [t for t in targets if t.lstrip("-").isdigit()]
    if target_qubit is None:
        return clean
    return [t for t in clean if int(t) == target_qubit]


def _filter_pair_targets(targets: list[str], target_qubit: Optional[int]) -> list[str]:
    clean = [t for t in targets if t.lstrip("-").isdigit()]
    pairs = [clean[i:i + 2] for i in range(0, len(clean) - 1, 2)]
    kept: list[str] = []
    for pair in pairs:
        if target_qubit is None or str(target_qubit) in pair:
            kept.extend(pair)
    return kept


def inject_text_rule_into_circuit_text(circuit_text: str, rule: TextInjectionRule) -> str:
    """Insert noise instructions into a Stim circuit represented as text.

    This deliberately handles REPEAT blocks as plain text. If a matched line is
    inside a REPEAT block, the inserted fault is also inside the block, which is
    exactly what you want for a systematic recurring location fault.
    """
    out: list[str] = []
    for line in circuit_text.splitlines():
        stripped = line.strip()
        parsed = _line_gate_and_targets(stripped)
        insertion_lines: list[str] = []
        if parsed is not None:
            gate, targets = parsed
            if gate in rule.match_gates:
                if rule.noise_gate.endswith("2"):
                    noise_targets = _filter_pair_targets(targets, rule.target_qubit)
                else:
                    noise_targets = _filter_single_targets(targets, rule.target_qubit)
                if noise_targets:
                    indent = line[:len(line) - len(line.lstrip())]
                    joined = " ".join(noise_targets)
                    insertion_lines.append(f"{indent}{rule.noise_gate}({rule.probability}) {joined}")
        if rule.mode == "before":
            out.extend(insertion_lines)
            out.append(line)
        elif rule.mode == "after":
            out.append(line)
            out.extend(insertion_lines)
        else:
            raise ValueError("TextInjectionRule.mode must be 'before' or 'after'.")
    return "\n".join(out) + "\n"
