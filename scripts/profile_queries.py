#!/usr/bin/env python3
"""Dashboard query latency profiler.

Usage:
    python scripts/profile_queries.py
    python scripts/profile_queries.py --runs 10
    python scripts/profile_queries.py --db data/db/ocean_guard.db

Exit codes:
    0 - profiling completed
    1 - DB not found
"""

from __future__ import annotations

import argparse
import os
import statistics
import sys
import time
from pathlib import Path
from typing import Callable, Any


ROOT = Path(__file__).resolve().parent.parent
DASHBOARD_DIR = ROOT / "dashboard"
if str(DASHBOARD_DIR) not in sys.path:
    sys.path.insert(0, str(DASHBOARD_DIR))


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Profile dashboard DuckDB query latency."
    )
    parser.add_argument(
        "--db",
        default=None,
        help="DuckDB path (default: dashboard/config.DB_PATH)",
    )
    parser.add_argument(
        "--runs",
        type=int,
        default=5,
        help="Runs per query (default 5)",
    )
    return parser.parse_args()


args = _parse_args()

import config as dash_config  # noqa: E402

if args.db:
    db_path = Path(args.db).expanduser()
    if not db_path.is_absolute():
        db_path = (ROOT / db_path).resolve()
    dash_config.DB_PATH = str(db_path)

import duckdb  # noqa: E402
import pandas as pd  # noqa: E402
import queries  # noqa: E402


QueryFn = Callable[[], Any]

QUERIES: list[tuple[str, QueryFn]] = [
    (
        "load_live_dashboard_bundle",
        lambda: queries.load_live_dashboard_bundle(30),
    ),
    ("load_recent_alerts", lambda: queries.load_recent_alerts(limit=5)),
    (
        "load_violation_history",
        lambda: queries.load_violation_history(limit=75),
    ),
    (
        "load_live_zone_events",
        lambda: queries.load_live_zone_events(limit=20, minutes=10),
    ),
]


def row_count(result: Any) -> int:
    if isinstance(result, dict):
        vessels = result.get("vessels")
        if hasattr(vessels, "__len__"):
            return len(vessels)
        return 0
    if hasattr(result, "__len__"):
        return len(result)
    return -1


def bench_query(fn: QueryFn, runs: int) -> tuple[float, float, int]:
    times: list[float] = []
    rows = 0
    for i in range(runs):
        t0 = time.perf_counter()
        result = fn()
        elapsed_ms = (time.perf_counter() - t0) * 1000
        times.append(elapsed_ms)
        if i == runs - 1:
            rows = row_count(result)
    return statistics.mean(times), max(times), rows


def raw_vms_count(db_path: str) -> int | None:
    try:
        conn = duckdb.connect(db_path, read_only=True)
        try:
            row = conn.execute("SELECT COUNT(*) FROM raw_vms").fetchone()
            return int(row[0] or 0) if row else 0
        finally:
            conn.close()
    except duckdb.Error:
        return None


def main() -> int:
    runs = max(1, int(args.runs))
    db_path = dash_config.DB_PATH

    if not os.path.exists(db_path):
        print(f"[ERROR] DB not found: {db_path}", file=sys.stderr)
        return 1

    raw_count = raw_vms_count(db_path)
    raw_note = (
        f"{raw_count:,} rows in raw_vms"
        if raw_count is not None
        else "raw_vms unavailable"
    )

    print("=== Dashboard Query Latency Profiler ===")
    print(f"DB: {db_path}  ({raw_note})")
    print(f"{runs} runs/query - all runs timed (including first/cold)")
    print()
    print(f"{'query':<32}  {'avg_ms':>8}  {'max_ms':>8}  {'rows':>6}")
    print("-" * 60)

    for name, fn in QUERIES:
        avg_ms, max_ms, rows = bench_query(fn, runs)
        print(f"{name:<32}  {avg_ms:>8.1f}  {max_ms:>8.1f}  {rows:>6}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
