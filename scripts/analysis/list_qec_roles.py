#!/usr/bin/env python3
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("template", help="Path to .stim template")
    parser.add_argument("--contains", default=None, help="Only show roles containing this text")
    args = parser.parse_args()

    path = Path(args.template)
    text = path.read_text()

    roles = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("# QEC_ROLE "):
            role = stripped.replace("# QEC_ROLE ", "").strip()
            if args.contains is None or args.contains in role:
                roles.append(role)

    print(f"Template: {path}")
    print(f"Total matching roles: {len(roles)}")
    print()

    for role in roles:
        print(role)

    print()
    print("Role-prefix counts:")
    counts = Counter(":".join(r.split(":")[:2]) for r in roles)
    for key, count in sorted(counts.items()):
        print(f"{key:40s} {count}")


if __name__ == "__main__":
    main()