#!/usr/bin/env python3
"""Seed file integrity check for Ocean Guard.

Checks restricted_zones_h3.json (H3 res-9), vietnam_water_h3_res9.json
(non-empty), vietnam_vessels.csv (mmsi + flag columns), and two parquet
files (readable, non-empty).

Exit codes:
    0 - all checks passed
    1 - one or more checks failed
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any

import h3
import polars as pl


ROOT = Path(__file__).resolve().parent.parent
SEEDS = ROOT / "data" / "seeds"
EXPECTED_RESOLUTION = 9

failures: list[str] = []
checks_run = 0


def ok(label: str, detail: str = "") -> None:
    suffix = f" - {detail}" if detail else ""
    print(f"[PASS] {label}{suffix}")


def fail(label: str, detail: str = "") -> None:
    failures.append(label)
    suffix = f" - {detail}" if detail else ""
    print(f"[FAIL] {label}{suffix}")


def _read_json(path: Path) -> dict[str, Any] | None:
    try:
        with path.open(encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        return None
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(str(exc)) from exc
    if not isinstance(data, dict):
        raise ValueError("JSON root is not an object")
    return data


def check_h3_json(filename: str, sample_cells: int = 10) -> None:
    """Validate JSON has all_cells, resolution==9, and valid sampled H3 cells."""
    global checks_run
    checks_run += 1
    label = filename
    path = SEEDS / filename

    try:
        data = _read_json(path)
    except ValueError as exc:
        fail(label, f"invalid JSON ({exc})")
        return
    if data is None:
        fail(label, "not found")
        return

    cells = data.get("all_cells")
    if not isinstance(cells, list) or not cells:
        fail(label, "all_cells missing or empty")
        return
    resolution = data.get("resolution")
    if resolution != EXPECTED_RESOLUTION:
        fail(label, f"resolution != {EXPECTED_RESOLUTION} (found: {resolution})")
        return

    sample = cells[:sample_cells]
    for cell in sample:
        if not isinstance(cell, str) or not h3.is_valid_cell(cell):
            fail(label, f"invalid H3 cell in sample: {cell!r}")
            return
        if h3.get_resolution(cell) != EXPECTED_RESOLUTION:
            fail(label, f"H3 cell not res-{EXPECTED_RESOLUTION}: {cell}")
            return

    ok(
        label,
        f"{len(cells):,} cells, res-{resolution}, H3 valid (sampled {len(sample)})",
    )


def check_water_json(filename: str) -> None:
    """Validate JSON has non-empty all_cells and resolution==9."""
    global checks_run
    checks_run += 1
    label = filename
    path = SEEDS / filename

    try:
        data = _read_json(path)
    except ValueError as exc:
        fail(label, f"invalid JSON ({exc})")
        return
    if data is None:
        fail(label, "not found")
        return

    cells = data.get("all_cells")
    if not isinstance(cells, list) or not cells:
        fail(label, "all_cells missing or empty")
        return
    resolution = data.get("resolution")
    if resolution != EXPECTED_RESOLUTION:
        fail(label, f"resolution != {EXPECTED_RESOLUTION} (found: {resolution})")
        return

    ok(label, f"{len(cells):,} cells, res-{resolution}")


def check_vessels_csv(filename: str) -> None:
    """Validate CSV is readable and has mmsi + flag columns after stripping headers."""
    global checks_run
    checks_run += 1
    label = filename
    path = SEEDS / filename

    try:
        with path.open(newline="", encoding="utf-8") as handle:
            reader = csv.reader(handle)
            raw_cols = next(reader)
            stripped_cols = [col.strip() for col in raw_cols]
            row_count = sum(1 for _ in reader)
    except FileNotFoundError:
        fail(label, "not found")
        return
    except (OSError, csv.Error, StopIteration) as exc:
        fail(label, f"could not read CSV ({exc})")
        return

    if "mmsi" not in stripped_cols:
        fail(label, f"'mmsi' column not found (headers: {raw_cols})")
        return
    if not ({"flag_ais", "flag_gfw"} & set(stripped_cols)):
        fail(label, "no flag_ais or flag_gfw column found")
        return
    if row_count <= 0:
        fail(label, "no data rows")
        return

    ok(label, f"{row_count:,} rows, mmsi + flag columns present")


def check_parquet(filename: str) -> None:
    """Validate parquet file is readable and non-empty."""
    global checks_run
    checks_run += 1
    label = filename
    path = SEEDS / filename

    if not path.exists():
        fail(label, "not found")
        return
    try:
        df = pl.read_parquet(path)
    except Exception as exc:
        fail(label, f"could not read parquet ({exc})")
        return
    if df.is_empty():
        fail(label, "no rows")
        return

    ok(label, f"{df.height:,} rows, {df.width} cols readable")


def main() -> int:
    print("=== Ocean Guard - Seed File Integrity Check ===")
    print()

    check_h3_json("restricted_zones_h3.json", sample_cells=10)
    check_water_json("vietnam_water_h3_res9.json")
    check_vessels_csv("vietnam_vessels.csv")
    check_parquet("Data_AIS_VN_2024_Filtered.parquet")
    check_parquet("Data_Vessels_VN_Filtered.parquet")

    print()
    print("==============================================")
    if failures:
        print(f"FAIL - {len(failures)}/{checks_run} check(s) failed.")
        return 1

    print(f"PASS - {checks_run}/{checks_run} checks passed. Seeds OK.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
