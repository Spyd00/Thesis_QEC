#!/usr/bin/env python3
"""Generate paper-based Stim SEC templates for Shor [[9,1,3]] and Steane [[7,1,3]].

The generated circuits are intended as clean syndrome-extraction templates for
fault-injection experiments.  They deliberately contain no stochastic noise.  The
`# QEC_ROLE ...` comments mark the reset, coupling, measurement, and flag
locations where a separate injector can insert systematic faults.

Implemented templates
---------------------
1. Liou--Lai Fig. 4 Shor [[9,1,3]] parallel shared-flag SEC:
   - Part A: six parallel weight-2 Z-pair checks.
   - Part B: two weight-6 X-block checks sharing one flag qubit.

2. Reichardt Fig. 7 Steane [[7,1,3]] three-syndrome parallel SEC:
   - Half A: X_1357, Z_4567, Z_2367.
   - Half B: Z_1357, X_4567, X_2367, obtained by the CSS-dual symmetry
     mentioned in the paper.

The circuits are Z-memory style templates: data starts in |0...0>, stabilizer
measurements are repeated, adjacent-round syndrome detectors are added, final Z
basis data measurements close the Z-check boundaries, and OBSERVABLE_INCLUDE(0)
tracks a logical Z representative.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Mapping, Sequence

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "circuits" / "final_sec_templates"


Qubits = Sequence[int]


@dataclass(frozen=True)
class Check:
    name: str
    basis: str  # "X" or "Z"
    support_1based: tuple[int, ...]
    ancilla: int
    label_prefix: str

    @property
    def support_0based(self) -> tuple[int, ...]:
        return tuple(q - 1 for q in self.support_1based)


class StimTemplateWriter:
    """Small helper for writing Stim with measurement-label bookkeeping."""

    def __init__(self) -> None:
        self.lines: list[str] = []
        self.measurement_count = 0
        self.measurement_labels: dict[str, int] = {}

    def comment(self, text: str = "") -> None:
        self.lines.append(f"# {text}" if text else "")

    def tick(self) -> None:
        self.lines.append("TICK")

    def coords(self, q: int, *coords: float | int) -> None:
        coord_text = ", ".join(str(c) for c in coords)
        self.lines.append(f"QUBIT_COORDS({coord_text}) {q}")

    def gate(self, gate: str, targets: Iterable[int | str]) -> None:
        target_text = " ".join(str(q) for q in targets)
        self.lines.append(f"{gate} {target_text}".rstrip())

    def role(self, role: str) -> None:
        self.lines.append(f"# QEC_ROLE {role}")

    def role_gate(self, role: str, gate: str, targets: Iterable[int | str]) -> None:
        self.role(role)
        self.gate(gate, targets)

    def cnot(self, control: int, target: int, *, role: str) -> None:
        self.role_gate(role, "CX", [control, target])

    def measure(self, gate: str, targets: Iterable[int], labels: Iterable[str] | None = None) -> None:
        target_list = list(targets)
        label_list = list(labels) if labels is not None else [None] * len(target_list)
        if len(label_list) != len(target_list):
            raise ValueError("Number of labels must equal number of measured targets.")

        self.gate(gate, target_list)
        for label in label_list:
            if label is not None:
                if label in self.measurement_labels:
                    raise ValueError(f"Duplicate measurement label: {label}")
                self.measurement_labels[label] = self.measurement_count
            self.measurement_count += 1

    def role_measure(self, role: str, gate: str, targets: Iterable[int], labels: Iterable[str]) -> None:
        self.role(role)
        self.measure(gate, targets, labels)

    def rec(self, label: str) -> str:
        try:
            measurement_index = self.measurement_labels[label]
        except KeyError as exc:
            raise KeyError(f"Unknown measurement label: {label}") from exc
        offset = measurement_index - self.measurement_count
        if offset >= 0:
            raise ValueError(f"Invalid non-negative rec offset for {label}: {offset}")
        return f"rec[{offset}]"

    def detector(self, labels: Iterable[str], coords: tuple[int | float, ...] | None = None) -> None:
        recs = " ".join(self.rec(label) for label in labels)
        if coords is None:
            self.lines.append(f"DETECTOR {recs}")
        else:
            coord_text = ",".join(str(c) for c in coords)
            self.lines.append(f"DETECTOR({coord_text}) {recs}")

    def observable(self, labels: Iterable[str], obs_index: int = 0) -> None:
        recs = " ".join(self.rec(label) for label in labels)
        self.lines.append(f"OBSERVABLE_INCLUDE({obs_index}) {recs}")

    def text(self) -> str:
        return "\n".join(self.lines) + "\n"

    def write(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.text())
        print(f"Wrote {path}")


def reset_for_basis(w: StimTemplateWriter, check: Check, *, round_index: int) -> None:
    if check.basis == "Z":
        w.role_gate(f"ancilla_reset:{check.name}:r{round_index}:Z_basis", "R", [check.ancilla])
    elif check.basis == "X":
        w.role_gate(f"ancilla_reset:{check.name}:r{round_index}:X_basis", "RX", [check.ancilla])
    else:
        raise ValueError(f"Unsupported check basis {check.basis!r}")


def measure_for_basis(w: StimTemplateWriter, check: Check, *, round_index: int) -> None:
    label = f"s_{check.name}_r{round_index}"
    if check.basis == "Z":
        w.role_measure(f"ancilla_measurement:{check.name}:r{round_index}:Z_basis", "M", [check.ancilla], [label])
    elif check.basis == "X":
        w.role_measure(f"ancilla_measurement:{check.name}:r{round_index}:X_basis", "MX", [check.ancilla], [label])
    else:
        raise ValueError(f"Unsupported check basis {check.basis!r}")


def stabilizer_cnot(w: StimTemplateWriter, check: Check, data_1based: int, *, round_index: int, step: int, part: str) -> None:
    data = data_1based - 1
    if check.basis == "Z":
        # Z-parity extraction: data qubit controls a |0> ancilla.
        control, target = data, check.ancilla
    elif check.basis == "X":
        # X-parity extraction: |+> ancilla controls the data qubit.
        control, target = check.ancilla, data
    else:
        raise ValueError(f"Unsupported check basis {check.basis!r}")
    w.cnot(control, target, role=f"data_ancilla_coupling:{check.name}:r{round_index}:{part}:step{step:02d}:q{data_1based}")


# ---------------------------------------------------------------------------
# Liou--Lai Shor [[9,1,3]] Fig. 4
# ---------------------------------------------------------------------------


def add_qubit_coords_shor_liou_lai(w: StimTemplateWriter) -> None:
    # Paper data qubits 1..9 mapped to Stim qubits 0..8 in a 3x3 Shor layout.
    for q in range(9):
        w.coords(q, q % 3, q // 3)

    # Part A Z-pair ancillas m1..m6: qubits 9..14.
    for i, q in enumerate(range(9, 15), start=1):
        w.coords(q, 3.5, i - 1)

    # Part B X-block syndrome ancillas m7, m8 and shared flag f1.
    w.coords(15, 5, 0)  # m7
    w.coords(16, 5, 1)  # m8
    w.coords(17, 5, 2)  # f1


def add_shor_liou_lai_part_a(w: StimTemplateWriter, *, round_index: int) -> list[str]:
    """Liou--Lai Fig. 4 Part A: Z12, Z23, Z45, Z56, Z78, Z89."""
    checks = [
        Check("z12", "Z", (1, 2), 9, "m1"),
        Check("z23", "Z", (2, 3), 10, "m2"),
        Check("z45", "Z", (4, 5), 11, "m3"),
        Check("z56", "Z", (5, 6), 12, "m4"),
        Check("z78", "Z", (7, 8), 13, "m5"),
        Check("z89", "Z", (8, 9), 14, "m6"),
    ]
    w.comment("Liou--Lai Fig. 4 Part A: six weight-2 Z-pair checks")
    for check in checks:
        reset_for_basis(w, check, round_index=round_index)
    w.tick()

    # Left-to-right order from Fig. 4 Part A.  These checks are independent and
    # can be grouped into parallel layers later if your hardware schedule allows.
    schedule = [
        ("z12", 1), ("z23", 2), ("z45", 4), ("z56", 5), ("z78", 7), ("z89", 8),
        ("z12", 2), ("z23", 3), ("z45", 5), ("z56", 6), ("z78", 8), ("z89", 9),
    ]
    by_name = {c.name: c for c in checks}
    for step, (check_name, data) in enumerate(schedule, start=1):
        stabilizer_cnot(w, by_name[check_name], data, round_index=round_index, step=step, part="liou_lai_fig4A")
        w.tick()

    for check in checks:
        measure_for_basis(w, check, round_index=round_index)
    w.tick()
    return [c.name for c in checks]


def add_shor_liou_lai_part_b(w: StimTemplateWriter, *, round_index: int) -> tuple[list[str], str]:
    """Liou--Lai Fig. 4 Part B: X123456 and X456789 with one shared flag."""
    x_left = Check("x123456", "X", (1, 2, 3, 4, 5, 6), 15, "m7")
    x_right = Check("x456789", "X", (4, 5, 6, 7, 8, 9), 16, "m8")
    flag = 17

    w.comment("Liou--Lai Fig. 4 Part B: two weight-6 X-block checks sharing flag f1")
    reset_for_basis(w, x_left, round_index=round_index)
    reset_for_basis(w, x_right, round_index=round_index)
    w.role_gate(f"flag_reset:f1:r{round_index}:Z_basis", "R", [flag])
    w.tick()

    # Exact left-to-right order read from Fig. 4 Part B.
    # Data numbers are paper labels 1..9; Stim uses data qubits 0..8.
    schedule: list[tuple[str, str | int]] = [
        ("x123456", 1),
        ("flag_from_x123456", "f1"),
        ("x456789", 7),
        ("x123456", 3),
        ("flag_from_x456789", "f1"),
        ("x456789", 9),
        ("x123456", 5),
        ("x456789", 5),
        ("x123456", 4),
        ("x456789", 8),
        ("x123456", 2),
        ("flag_from_x123456", "f1"),
        ("x456789", 4),
        ("flag_from_x456789", "f1"),
        ("x123456", 6),
        ("x456789", 6),
    ]
    by_name = {x_left.name: x_left, x_right.name: x_right}
    for step, (name, target) in enumerate(schedule, start=1):
        if name in by_name:
            stabilizer_cnot(w, by_name[name], int(target), round_index=round_index, step=step, part="liou_lai_fig4B")
        elif name == "flag_from_x123456":
            w.cnot(x_left.ancilla, flag, role=f"flag_coupling:x123456_to_f1:r{round_index}:liou_lai_fig4B:step{step:02d}")
        elif name == "flag_from_x456789":
            w.cnot(x_right.ancilla, flag, role=f"flag_coupling:x456789_to_f1:r{round_index}:liou_lai_fig4B:step{step:02d}")
        else:
            raise AssertionError(name)
        w.tick()

    measure_for_basis(w, x_left, round_index=round_index)
    measure_for_basis(w, x_right, round_index=round_index)
    w.role_measure(f"flag_measurement:f1:r{round_index}:Z_basis", "M", [flag], [f"flag_f1_r{round_index}"])
    w.tick()
    return [x_left.name, x_right.name], "flag_f1"


def add_adjacent_round_detectors(w: StimTemplateWriter, check_names: Sequence[str], *, round_index: int, x_offset: int = 0) -> None:
    if round_index == 0:
        return
    for i, check_name in enumerate(check_names):
        w.detector([f"s_{check_name}_r{round_index - 1}", f"s_{check_name}_r{round_index}"], coords=(x_offset + i, round_index))


def build_shor_liou_lai_shared_flag_z_memory(rounds: int = 15, out_dir: Path = OUT) -> Path:
    if rounds < 2:
        raise ValueError("Use at least two rounds so adjacent-round detectors are meaningful.")
    w = StimTemplateWriter()
    w.comment("Shor [[9,1,3]] Z-memory SEC template")
    w.comment("Paper source: Liou and Lai, Phys. Rev. A 107, 022614 (2023), Fig. 4")
    w.comment("Paper qubits 1..9 are Stim qubits 0..8; ancillas m1..m8,f1 are Stim qubits 9..17.")
    w.comment("No noise is included; use QEC_ROLE comments as fault-injection anchors.")
    w.comment()
    add_qubit_coords_shor_liou_lai(w)
    w.comment()

    data = list(range(9))
    w.comment("Initial data preparation for Z-memory experiment")
    w.role_gate("data_reset:all:Z_memory", "R", data)
    w.tick()

    all_check_names: list[str] = []
    for r in range(rounds):
        w.comment(f"Round {r}")
        z_checks = add_shor_liou_lai_part_a(w, round_index=r)
        x_checks, flag_name = add_shor_liou_lai_part_b(w, round_index=r)
        all_check_names = z_checks + x_checks
        add_adjacent_round_detectors(w, all_check_names, round_index=r)
        # The flag is expected to be 0 in an ideal circuit, so record it every round.
        w.detector([f"{flag_name}_r{r}"], coords=(len(all_check_names), r, 1))
        w.comment()

    w.comment("Final Z-basis data measurement")
    final_labels = [f"final_d{q + 1}" for q in data]
    w.role_measure("final_data_measurement:Z_basis", "M", data, final_labels)

    last = rounds - 1
    z_checks_supports: Mapping[str, tuple[int, ...]] = {
        "z12": (1, 2),
        "z23": (2, 3),
        "z45": (4, 5),
        "z56": (5, 6),
        "z78": (7, 8),
        "z89": (8, 9),
    }
    for i, (check_name, support) in enumerate(z_checks_supports.items()):
        labels = [f"final_d{q}" for q in support] + [f"s_{check_name}_r{last}"]
        w.detector(labels, coords=(i, rounds))

    # Standard Shor logical-Z representative: one Z from each repetition block.
    w.observable(["final_d1", "final_d4", "final_d7"], obs_index=0)
    
    path = out_dir / f"shor_liou_lai_shared_flag_z_memory_r{rounds}.stim"
    w.write(path)
    return path


# ---------------------------------------------------------------------------
# Reichardt Steane [[7,1,3]] Fig. 7
# ---------------------------------------------------------------------------


def add_qubit_coords_steane_reichardt(w: StimTemplateWriter) -> None:
    # Approximate triangular color-code layout.  Coordinates are only for plots.
    data_coords = {
        0: (0, 2),  # paper 1
        1: (2, 2),  # paper 2
        2: (1, 1),  # paper 3
        3: (4, 2),  # paper 4
        4: (3, 1),  # paper 5
        5: (3, 3),  # paper 6
        6: (2, 0),  # paper 7
    }
    for q, (x, y) in data_coords.items():
        w.coords(q, x, y)
    # The three one-per-plaquette ancillas used in Reichardt Fig. 7.
    w.coords(7, 1, 3.5)  # green ancilla
    w.coords(8, 3, 3.5)  # blue ancilla
    w.coords(9, 2, 4.5)  # red ancilla


def reichardt_fig7_checks(*, dual: bool) -> tuple[Check, Check, Check]:
    """Return green, blue, red checks for one half of Reichardt Fig. 7.

    dual=False implements Fig. 7 as drawn: X_1357, Z_4567, Z_2367.
    dual=True implements the CSS-dual half: Z_1357, X_4567, X_2367.
    """
    if not dual:
        return (
            Check("x1357", "X", (1, 3, 5, 7), 7, "green"),
            Check("z4567", "Z", (4, 5, 6, 7), 8, "blue"),
            Check("z2367", "Z", (2, 3, 6, 7), 9, "red"),
        )
    return (
        Check("z1357", "Z", (1, 3, 5, 7), 7, "green"),
        Check("x4567", "X", (4, 5, 6, 7), 8, "blue"),
        Check("x2367", "X", (2, 3, 6, 7), 9, "red"),
    )


def add_steane_reichardt_fig7_half(
    w: StimTemplateWriter,
    *,
    round_index: int,
    dual: bool,
) -> list[str]:
    """Reichardt Fig. 7 three-syndrome schedule, plus the CSS-dual half.

    Fig. 7 has 12 colored data-ancilla CNOTs plus two black ancilla-ancilla
    CNOTs. The original generator omitted the two black CNOTs, making the
    syndrome measurements non-deterministic.

    Drawn half:
        green = X1357, blue = Z4567, red = Z2367
        black gates: CX green->red, CX green->blue

    CSS-dual half:
        green = Z1357, blue = X4567, red = X2367
        CNOT directions are dualized, including the black gates.
    """
    green, blue, red = reichardt_fig7_checks(dual=dual)
    half_name = "dual_half" if dual else "drawn_half"

    w.comment(
        "Reichardt Fig. 7 "
        + (
            "CSS-dual half: Z1357, X4567, X2367"
            if dual
            else "drawn half: X1357, Z4567, Z2367"
        )
    )

    for check in (green, blue, red):
        reset_for_basis(w, check, round_index=round_index)
    w.tick()

    # Six CNOT layers from Fig. 7.
    # Data numbers are paper labels 1..7.
    layers: list[list[tuple[str, Check, int | Check]]] = [
        [("data", green, 5), ("data", blue, 7), ("data", red, 6)],
        [("black", green, red), ("data", blue, 5)],
        [("data", green, 1), ("data", red, 2), ("data", blue, 4)],
        [("data", green, 3), ("data", red, 7)],
        [("black", green, blue), ("data", red, 3)],
        [("data", green, 7), ("data", blue, 6)],
    ]

    step = 0
    for layer_index, layer in enumerate(layers, start=1):
        for kind, first, second in layer:
            step += 1

            if kind == "data":
                check = first
                data_1based = int(second)

                stabilizer_cnot(
                    w,
                    check,
                    data_1based,
                    round_index=round_index,
                    step=step,
                    part=f"reichardt_fig7:{half_name}:layer{layer_index:02d}",
                )

            elif kind == "black":
                source = first
                target_check = second

                if not isinstance(target_check, Check):
                    raise TypeError("Black CNOT target must be a Check.")

                # Drawn half: green controls blue/red.
                # CSS-dual half: reverse the black CNOT direction.
                if dual:
                    control = target_check.ancilla
                    target = source.ancilla
                else:
                    control = source.ancilla
                    target = target_check.ancilla

                w.cnot(
                    control,
                    target,
                    role=(
                        f"ancilla_ancilla_coupling:"
                        f"{source.name}_to_{target_check.name}:"
                        f"r{round_index}:reichardt_fig7:{half_name}:"
                        f"layer{layer_index:02d}:step{step:02d}"
                    ),
                )

            else:
                raise AssertionError(kind)

        w.tick()

    for check in (green, blue, red):
        measure_for_basis(w, check, round_index=round_index)
    w.tick()

    return [green.name, blue.name, red.name]


def build_steane_reichardt_fig7_z_memory(rounds: int = 15, out_dir: Path = OUT) -> Path:
    if rounds < 2:
        raise ValueError("Use at least two rounds so adjacent-round detectors are meaningful.")
    w = StimTemplateWriter()
    w.comment("Steane [[7,1,3]] Z-memory SEC template")
    w.comment("Paper source: Reichardt, Quantum Sci. Technol. 6, 015007 (2020), Fig. 7")
    w.comment("Paper qubits 1..7 are Stim qubits 0..6; the three syndrome ancillas are Stim qubits 7..9.")
    w.comment("No noise is included; use QEC_ROLE comments as fault-injection anchors.")
    w.comment()
    add_qubit_coords_steane_reichardt(w)
    w.comment()

    data = list(range(7))
    w.comment("Initial data preparation for Z-memory experiment")
    w.role_gate("data_reset:all:Z_memory", "R", data)
    w.tick()

    all_check_names: list[str] = []
    for r in range(rounds):
        w.comment(f"Round {r}")
        half_a = add_steane_reichardt_fig7_half(w, round_index=r, dual=False)
        half_b = add_steane_reichardt_fig7_half(w, round_index=r, dual=True)
        all_check_names = half_a + half_b
        add_adjacent_round_detectors(w, all_check_names, round_index=r)
        w.comment()

    w.comment("Final Z-basis data measurement")
    final_labels = [f"final_d{q + 1}" for q in data]
    w.role_measure("final_data_measurement:Z_basis", "M", data, final_labels)

    last = rounds - 1
    z_checks_supports: Mapping[str, tuple[int, ...]] = {
        "z4567": (4, 5, 6, 7),
        "z2367": (2, 3, 6, 7),
        "z1357": (1, 3, 5, 7),
    }
    for i, (check_name, support) in enumerate(z_checks_supports.items()):
        labels = [f"final_d{q}" for q in support] + [f"s_{check_name}_r{last}"]
        w.detector(labels, coords=(i, rounds))

    # Transversal logical Z representative for the Steane code.
    w.observable([f"final_d{q}" for q in range(1, 8)], obs_index=0)

    path = out_dir / f"steane_reichardt_flagged_z_memory_r{rounds}.stim"
    w.write(path)
    return path


def main() -> None:
    build_shor_liou_lai_shared_flag_z_memory(rounds=15)
    build_steane_reichardt_fig7_z_memory(rounds=15)


if __name__ == "__main__":
    main()
