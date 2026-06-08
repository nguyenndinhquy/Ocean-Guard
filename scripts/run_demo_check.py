#!/usr/bin/env python3
"""Combined demo readiness check for Ocean Guard.

Usage:
    python scripts/run_demo_check.py

Exit codes:
    0 - all checks passed
    1 - one or more warnings, no critical failures
    2 - one or more critical failures
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import duckdb


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "data" / "db" / "ocean_guard.db"


def _run_script(script_path: Path) -> tuple[int, str]:
    result = subprocess.run(
        [sys.executable, str(script_path)],
        capture_output=True,
        text=True,
    )
    lines = [line for line in result.stdout.strip().splitlines() if line.strip()]
    note = lines[-1] if lines else f"(no output, exit {result.returncode})"
    return result.returncode, note


def _check_subprocess_script(script_path: Path) -> tuple[int, str]:
    code, note = _run_script(script_path)
    if code == 0:
        return 0, note
    return 2, note


def _check_prerequisites() -> tuple[int, str]:
    return _check_subprocess_script(ROOT / "scripts" / "check_prerequisites.py")


def _check_seeds() -> tuple[int, str]:
    return _check_subprocess_script(ROOT / "scripts" / "validate_seeds.py")


def _check_db() -> tuple[int, str]:
    if not DEFAULT_DB.exists():
        return 2, f"DB not found: {DEFAULT_DB} - run processor first"

    try:
        conn = duckdb.connect(str(DEFAULT_DB), read_only=True)
        try:
            row = conn.execute(
                """
                SELECT
                    COUNT(*),
                    COUNT(*) FILTER (WHERE is_violation = TRUE)
                FROM raw_vms
                """
            ).fetchone()
        finally:
            conn.close()
    except duckdb.CatalogException:
        return 1, "DB exists but raw_vms table missing - run processor first"
    except duckdb.Error as exc:
        return 2, f"DuckDB error: {exc}"

    if row is None or row[0] == 0:
        return 1, "DB exists but raw_vms is empty - run processor first"

    total, violations = int(row[0]), int(row[1] or 0)
    return 0, f"{total:,} rows, {violations:,} violations"


def _print_step(n: int, total: int, label: str, code: int, note: str) -> None:
    status = "PASS" if code == 0 else ("WARN" if code == 1 else "FAIL")
    print(f"[{n}/{total}] {label:<22} {status:<6} {note}")


CHECKS = [
    ("Prerequisites", _check_prerequisites),
    ("Seed files", _check_seeds),
    ("Database", _check_db),
]


def main() -> int:
    print("=== Ocean Guard - Demo Readiness Check ===")
    print()

    results: list[int] = []
    for i, (label, fn) in enumerate(CHECKS, start=1):
        code, note = fn()
        _print_step(i, len(CHECKS), label, code, note)
        results.append(code)

    print()
    print("=" * 43)

    fails = sum(1 for code in results if code == 2)
    warns = sum(1 for code in results if code == 1)

    if fails == 0 and warns == 0:
        print(f"READY - all {len(CHECKS)} checks passed")
        return 0
    if fails == 0:
        print(f"NOT READY - {warns} warning(s)")
        return 1

    parts: list[str] = []
    if fails:
        parts.append(f"{fails} critical")
    if warns:
        parts.append(f"{warns} warning(s)")
    print(f"NOT READY - {', '.join(parts)}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
