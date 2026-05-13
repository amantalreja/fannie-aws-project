#!/usr/bin/env python3

from __future__ import annotations

import sys
from pathlib import Path


FORBIDDEN_PATTERNS = [
    "aws_ground_truth",
    "baseline_truth.expected",
    "threshold_edges.expected",
    "missing_columns.expected",
    "tests/aws_ground_truth/fixtures",
]


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    generated_dir = root / "tests" / "generated_bdd"

    if not generated_dir.exists():
        print("Ground Truth isolation check: no tests/generated_bdd directory found, skipping.")
        return 0

    offenders: list[tuple[Path, str]] = []
    for path in generated_dir.rglob("*"):
        if not path.is_file():
            continue
        if path.name.lower() == "readme.md":
            continue
        if path.suffix not in {".py", ".feature", ".txt", ".json", ".yaml", ".yml"}:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for pattern in FORBIDDEN_PATTERNS:
            if pattern in text:
                offenders.append((path.relative_to(root), pattern))

    if offenders:
        print("Ground Truth isolation check failed.")
        print("Generated tests must not import or reference Ground Truth files before final evaluation.")
        for path, pattern in offenders:
            print(f"  - {path}: found forbidden pattern '{pattern}'")
        return 1

    print("Ground Truth isolation check passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
