from __future__ import annotations

from dataclasses import dataclass
from typing import List


@dataclass(frozen=True)
class CssCode:
    """Minimal CSS-code definition for repeated syndrome-extraction experiments.

    Qubit indexing is 0-based internally. The user-facing code names use the
    conventional 1-based code labels, e.g. Shor q1-q9.
    """

    name: str
    n_data: int
    x_checks: List[List[int]]
    z_checks: List[List[int]]
    logical_x: List[int]
    logical_z: List[int]


def repetition_code(distance: int) -> CssCode:
    """Distance-d bit-flip repetition-code testbed.

    This is a QEC-inspired syndrome-extraction sanity model, not a full quantum
    code against arbitrary X/Y/Z noise.
    """
    if distance < 3 or distance % 2 == 0:
        raise ValueError("Use an odd repetition-code distance >= 3.")
    return CssCode(
        name=f"repetition_d{distance}",
        n_data=distance,
        x_checks=[],
        z_checks=[[i, i + 1] for i in range(distance - 1)],
        logical_x=list(range(distance)),
        logical_z=[0],
    )


def shor_9() -> CssCode:
    """Standard Shor [[9,1,3]] stabilizer layout.

    Stabilizers:
    - Z-pair checks inside each three-qubit repetition block.
    - X-block checks comparing neighboring blocks.
    """
    return CssCode(
        name="shor_9",
        n_data=9,
        z_checks=[
            [0, 1], [1, 2],
            [3, 4], [4, 5],
            [6, 7], [7, 8],
        ],
        x_checks=[
            [0, 1, 2, 3, 4, 5],
            [3, 4, 5, 6, 7, 8],
        ],
        logical_x=[0, 1, 2],
        logical_z=[0, 3, 6],
    )


def steane_7() -> CssCode:
    """Steane [[7,1,3]] CSS code using a Hamming parity-check matrix."""
    h = [
        [0, 1, 2, 4],
        [0, 1, 3, 5],
        [0, 2, 3, 6],
    ]
    return CssCode(
        name="steane_7",
        n_data=7,
        x_checks=[row[:] for row in h],
        z_checks=[row[:] for row in h],
        logical_x=list(range(7)),
        logical_z=list(range(7)),
    )


def get_code(name: str, distance: int | None = None) -> CssCode:
    key = name.lower().replace("-", "_")
    if key in {"rep", "repetition", "repetition_code"}:
        if distance is None:
            raise ValueError("Repetition code requires --distance or config distance.")
        return repetition_code(distance)
    if key in {"shor", "shor_9", "shor9"}:
        return shor_9()
    if key in {"steane", "steane_7", "steane7"}:
        return steane_7()
    raise ValueError(f"Unknown code name: {name!r}")
