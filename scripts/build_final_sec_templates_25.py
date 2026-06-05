#!/usr/bin/env python3
"""Generate 25-round final SEC Stim templates.

Drop this file into the same `scripts/` directory as `build_final_sec_templates.py`,
then run:

    python scripts/build_final_sec_templates_25.py

It imports the paper-based generator and writes the 25-round Shor and Steane
circuits into `circuits/final_sec_templates/`.
"""
from __future__ import annotations

from pathlib import Path
import sys

ROUNDS = 25


def _add_project_paths() -> None:
    script_dir = Path(__file__).resolve().parent
    repo_root = script_dir.parent

    # Sibling import: scripts/build_final_sec_templates.py
    if str(script_dir) not in sys.path:
        sys.path.insert(0, str(script_dir))

    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))


def main() -> None:
    _add_project_paths()

    from build_final_sec_templates import (  # noqa: WPS433 - intentional local import after path setup
        OUT,
        build_shor_liou_lai_shared_flag_z_memory,
        build_steane_reichardt_fig7_z_memory,
    )

    out_dir = Path(OUT)
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"Generating {ROUNDS}-round final SEC templates...")
    shor_path = build_shor_liou_lai_shared_flag_z_memory(rounds=ROUNDS, out_dir=out_dir)
    steane_path = build_steane_reichardt_fig7_z_memory(rounds=ROUNDS, out_dir=out_dir)

    print("\nDone.")
    print(f"Shor:   {shor_path}")
    print(f"Steane: {steane_path}")


if __name__ == "__main__":
    main()
