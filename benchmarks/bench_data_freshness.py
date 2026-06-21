"""L2b — data freshness (max ingest_time_utc age)."""

from __future__ import annotations

import csv
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except AttributeError:
    pass

try:
    import duckdb
except ImportError:
    print("[ERROR] pip install duckdb")
    sys.exit(1)

from benchmarks.config import MEASURE_SECS, TARGETS, WARMUP_SECS, percentile, pass_fail, SCENARIOS
from benchmarks.orchestrator import Orchestrator, create_run_dir

POLL_SECS = 5.0


def _max_age_ms(db_path: Path) -> float | None:
    conn = duckdb.connect(str(db_path), read_only=True)
    try:
        row = conn.execute(
            """
            SELECT datediff(
                'millisecond',
                MAX(ingest_time_utc),
                timezone('UTC', now())
            )
            FROM raw_vms
            WHERE ingest_time_utc IS NOT NULL
            """
        ).fetchone()
        if not row or row[0] is None:
            return None
        return float(row[0])
    finally:
        conn.close()


def run_data_freshness(
    *,
    duration: float = MEASURE_SECS,
    run_dir: Path | None = None,
    verbose: bool = True,
) -> dict[str, Any]:
    run_dir = run_dir or create_run_dir()
    orch = Orchestrator(run_dir)
    scenario = SCENARIOS["R1"]

    orch.start_processor(clean=True)
    orch.start_sim(scenario)
    time.sleep(WARMUP_SECS)

    samples: list[float] = []
    timeseries: list[dict[str, float]] = []
    t0 = time.monotonic()

    try:
        while (time.monotonic() - t0) < duration:
            age = _max_age_ms(orch.db_path)
            if age is not None and age >= 0:
                samples.append(age)
                timeseries.append({"elapsed_s": round(time.monotonic() - t0, 1), "age_ms": age})
            time.sleep(POLL_SECS)
    finally:
        orch.stop_all()

    if not samples:
        return {}

    p95 = percentile(samples, 95)
    result = {
        "n_samples": len(samples),
        "p50_age_ms": round(percentile(samples, 50), 1),
        "p95_age_ms": round(p95, 1),
        "max_age_ms": round(max(samples), 1),
        "pass_p95": pass_fail(p95, TARGETS["freshness_p95_ms"], higher_is_better=False),
    }

    ts_path = run_dir / "freshness_timeseries.csv"
    with open(ts_path, "w", newline="", encoding="utf-8") as f:
        if timeseries:
            w = csv.DictWriter(f, fieldnames=timeseries[0].keys())
            w.writeheader()
            w.writerows(timeseries)

    summary_path = run_dir / "freshness_summary.csv"
    with open(summary_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=result.keys())
        w.writeheader()
        w.writerow(result)

    if verbose:
        print(f"  p95 age={result['p95_age_ms']}ms ({result['pass_p95']})")
        print(f"Saved: {ts_path}")

    orch.update_latest_link()
    return result


if __name__ == "__main__":
    print("=" * 60)
    print("BENCHMARK v2: DATA FRESHNESS")
    print("=" * 60)
    run_data_freshness(verbose=True)