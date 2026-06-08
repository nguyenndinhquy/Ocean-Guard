#!/usr/bin/env python3
"""VmsTransformer throughput benchmark.

Usage:
    python scripts/benchmark_ingest.py
    python scripts/benchmark_ingest.py --runs 5

Exit codes:
    0 - benchmark completed
"""

from __future__ import annotations

import argparse
import statistics
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
PROCESSOR_DIR = ROOT / "processor-py"
if str(PROCESSOR_DIR) not in sys.path:
    sys.path.insert(0, str(PROCESSOR_DIR))

from transformer import VmsTransformer  # noqa: E402


BATCH_SIZES = [100, 500, 1_000, 5_000]
DEFAULT_RUNS = 3


def make_records(n: int) -> list[dict]:
    """Generate valid synthetic AIS position reports for VmsTransformer."""
    n_vessels = max(1, n // 5)
    base_ts = datetime(2026, 1, 1, 0, 0, 0)
    records: list[dict] = []

    for i in range(n):
        mmsi = 500_000_000 + (i % n_vessels)
        ts = (base_ts + timedelta(seconds=i * 30)).strftime("%Y-%m-%dT%H:%M:%SZ")
        records.append(
            {
                "msg_type": 1,
                "mmsi": mmsi,
                "timestamp": ts,
                "lat": 8.0 + (i % 900) * 0.01,
                "lon": 103.0 + (i % 1100) * 0.01,
                "speed": 5.0 + (i % 10),
                "course": float(i % 360),
                "heading": i % 360,
                "nav_status": 0,
            }
        )

    return records


def bench(batch_size: int, runs: int) -> tuple[float, float, float]:
    """Return (avg_ms, min_ms, max_ms) for VmsTransformer.process()."""
    records = make_records(batch_size)
    times: list[float] = []

    for _ in range(runs):
        transformer = VmsTransformer(restricted_zones=set(), water_cells=set())
        t0 = time.perf_counter()
        df = transformer.process(records)
        elapsed_ms = (time.perf_counter() - t0) * 1000
        if df is None or len(df) != batch_size:
            raise RuntimeError(
                f"benchmark batch produced {0 if df is None else len(df)} "
                f"rows for {batch_size} input records"
            )
        times.append(elapsed_ms)

    return statistics.mean(times), min(times), max(times)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Benchmark VmsTransformer.process() throughput."
    )
    parser.add_argument(
        "--runs",
        type=int,
        default=DEFAULT_RUNS,
        help=f"Number of runs per batch size (default {DEFAULT_RUNS})",
    )
    args = parser.parse_args()

    if args.runs <= 0:
        parser.error("--runs must be a positive integer")

    print("=== VmsTransformer Throughput Benchmark ===")
    print(f"restricted_zones=0 cells  |  water_cells=0 cells  |  {args.runs} runs/size")
    print()
    print(
        f"{'batch_size':>12}  {'avg_ms':>8}  {'min_ms':>8}  "
        f"{'max_ms':>8}  {'rec/s':>10}"
    )
    print("-" * 54)

    for size in BATCH_SIZES:
        avg_ms, min_ms, max_ms = bench(size, args.runs)
        records_per_second = size / (avg_ms / 1000)
        print(
            f"{size:>12,}  {avg_ms:>8.1f}  {min_ms:>8.1f}  "
            f"{max_ms:>8.1f}  {records_per_second:>10,.0f}"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
