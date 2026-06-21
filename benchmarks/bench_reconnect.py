"""Reconnect time via real processor on :5000."""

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

from benchmarks.config import TARGETS, WARMUP_SECS, percentile, pass_fail
from benchmarks.config import SCENARIOS
from benchmarks.orchestrator import Orchestrator, create_run_dir, wait_for_port, PROC_HOST, PROC_PORT

RECONNECT_SCENARIO = SCENARIOS["R2"]
DEFAULT_TRIALS = 10
STABILIZE_SECS = 35.0
TRIAL_TIMEOUT = 60.0


def _max_ingest_utc(db_path: Path) -> datetime | None:
    conn = duckdb.connect(str(db_path), read_only=True)
    try:
        row = conn.execute(
            "SELECT MAX(ingest_time_utc) FROM raw_vms WHERE ingest_time_utc IS NOT NULL"
        ).fetchone()
        if not row or row[0] is None:
            return None
        return row[0]
    finally:
        conn.close()


def _wait_new_row(db_path: Path, after: datetime | None, timeout: float) -> float | None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        current = _max_ingest_utc(db_path)
        if current is not None and (after is None or current > after):
            return None  # caller measures elapsed externally
        time.sleep(0.5)
    return None


def run_reconnect(
    *,
    n_trials: int = DEFAULT_TRIALS,
    run_dir: Path | None = None,
    verbose: bool = True,
) -> dict[str, Any]:
    run_dir = run_dir or create_run_dir()
    orch = Orchestrator(run_dir)
    times: list[float] = []

    orch.start_processor(clean=True)
    orch.start_sim(RECONNECT_SCENARIO)
    time.sleep(WARMUP_SECS)

    try:
        for i in range(n_trials):
            baseline = _max_ingest_utc(orch.db_path)
            orch.stop_processor()
            if not wait_for_port(PROC_HOST, PROC_PORT, timeout=5.0):
                pass  # port should be closed

            t0 = time.monotonic()
            orch.start_processor(clean=False)

            recovered: float | None = None
            deadline = time.monotonic() + TRIAL_TIMEOUT
            while time.monotonic() < deadline:
                current = _max_ingest_utc(orch.db_path)
                if current is not None and (baseline is None or current > baseline):
                    recovered = time.monotonic() - t0
                    break
                time.sleep(0.5)

            if recovered is not None:
                times.append(recovered)
                if verbose:
                    print(f"  trial {i + 1}: {recovered:.3f}s")
            else:
                if verbose:
                    print(f"  trial {i + 1}: TIMEOUT")

            if i < n_trials - 1:
                time.sleep(STABILIZE_SECS)
    finally:
        orch.stop_all()

    if not times:
        return {}

    p50 = percentile(times, 50)
    p95 = percentile(times, 95)
    result = {
        "n_trials": n_trials,
        "successful_trials": len(times),
        "p50_reconnect_s": round(p50, 3),
        "p95_reconnect_s": round(p95, 3),
        "max_reconnect_s": round(max(times), 3),
        "pass_p95": pass_fail(p95, TARGETS["reconnect_p95_s"], higher_is_better=False),
    }

    out = run_dir / "reconnect.csv"
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["trial", "reconnect_s"])
        for idx, t in enumerate(times, 1):
            w.writerow([idx, round(t, 3)])

    if verbose:
        print(f"  p50={result['p50_reconnect_s']}s  p95={result['p95_reconnect_s']}s")
        print(f"Saved: {out}")

    orch.update_latest_link()
    return result


if __name__ == "__main__":
    print("=" * 60)
    print("BENCHMARK v2: RECONNECT")
    print("=" * 60)
    run_reconnect(verbose=True)