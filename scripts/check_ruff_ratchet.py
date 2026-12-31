#!/usr/bin/env python3
"""Fail only when repository-wide Ruff debt grows beyond the reviewed baseline."""

from __future__ import annotations

import json
import subprocess
import sys
from collections import Counter

RUFF_BASELINE = {
    "E501": 269,
    "E701": 4,
    "E702": 21,
    "E712": 23,
    "E741": 2,
    "E402": 19,
    "F401": 1,
    "F841": 9,
    "I001": 1,
    "N812": 1,
    "N999": 14,
    "W291": 18,
    "W293": 9,
}


def regressions(
    current: Counter[str], baseline: dict[str, int]
) -> dict[str, tuple[int, int]]:
    return {
        code: (baseline.get(code, 0), count)
        for code, count in sorted(current.items())
        if count > baseline.get(code, 0)
    }


def main() -> int:
    result = subprocess.run(
        [sys.executable, "-m", "ruff", "check", ".", "--output-format", "json"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode not in (0, 1):
        print(result.stderr or f"Ruff exited with {result.returncode}", file=sys.stderr)
        return result.returncode or 2

    try:
        diagnostics = json.loads(result.stdout or "[]")
    except json.JSONDecodeError as exc:
        print(f"Could not read Ruff JSON output: {exc}", file=sys.stderr)
        return 2

    counts = Counter(item["code"] for item in diagnostics)
    added = regressions(counts, RUFF_BASELINE)
    total = sum(counts.values())
    if added:
        print(f"Ruff ratchet failed: {total} findings exceed the reviewed baseline.")
        for code, (allowed, actual) in added.items():
            difference = actual - allowed
            print(f"  {code}: baseline {allowed}, current {actual} (+{difference})")
        return 1

    print(f"Ruff ratchet passed: {total} findings; no rule count exceeds baseline.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
