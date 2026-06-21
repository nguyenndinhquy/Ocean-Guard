"""L1 pipeline latency — sent_at_utc → ingest_time_utc."""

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

from benchmarks.config import (
    MEASURE_SECS,
    TARGETS,
    WARMUP_SECS,
    Scenario,
    percentile,
    pass_fail,
)
from benchmarks.config import OPERATIONAL_SCENARIOS
from benchmarks.orchestrator import Orchestrator, create_run_dir

_LATENCY_QUERY = """
SELECT datediff('millisecond', sent_at_utc, ingest_time_utc) AS latency_ms
FROM raw_vms
WHERE sent_at_utc IS NOT NULL
  AND ingest_time_utc IS NOT NULL
  AND ingest_time_utc >= ?
  AND datediff('millisecond', sent_at_utc, ingest_time_utc) BETWEEN 0 AND 120000
ORDER BY ingest_time_utc DESC
LIMIT ?
"""


def _fetch_samples(db_path: Path, since_utc: datetime, limit: int) -> list[int]:
    conn = duckdb.connect(str(db_path), read_only=True)
    try:
        rows = conn.execute(_LATENCY_QUERY, [since_utc, limit]).fetchall()
        return [int(r[0]) for r in rows if r[0] is not None]
    finally:
        conn.close()


def run_latency(
    scenario: Scenario | None = None,
    *,
    n_samples: int = 1000,
    timeout: float = 180.0,
    run_dir: Path | None = None,
    verbose: bool = True,
) -> dict[str, Any]:
    scenario = scenario or OPERATIONAL_SCENARIOS[0]
    run_dir = run_dir or create_run_dir()
    orch = Orchestrator(run_dir)

    orch.start_processor(clean=True)
    orch.start_sim(scenario)
    since_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    deadline = time.monotonic() + WARMUP_SECS + timeout

    samples: list[int] = []
    try:
        time.sleep(WARMUP_SECS)
        if verbose:
            print(f"Collecting ≥ {n_samples} latency samples (scenario {scenario.id}) ...")

        while time.monotonic() < deadline:
            batch = _fetch_samples(orch.db_path, since_utc, n_samples * 2)
            if len(batch) >= n_samples:
                samples = batch[:n_samples]
                break
            if len(batch) > len(samples):
                samples = batch
                if verbose:
                    print(f"  ... {len(samples)}/{n_samples}")
            time.sleep(5.0)
    finally:
        orch.stop_all()

    if not samples:
        if verbose:
            print("[ERROR] No valid latency samples. Ensure BENCH_MODE=1 and sent_at_utc populated.")
        return {}

    p50 = percentile(samples, 50)
    p95 = percentile(samples, 95)
    p99 = percentile(samples, 99)
    result = {
        "scenario": scenario.id,
        "n_samples": len(samples),
        "mean_ms": round(sum(samples) / len(samples), 1),
        "p50_ms": round(p50, 1),
        "p95_ms": round(p95, 1),
        "p99_ms": round(p99, 1),
        "max_ms": max(samples),
        "pass_p50": pass_fail(p50, TARGETS["latency_p50_ms"], higher_is_better=False),
        "pass_p95": pass_fail(p95, TARGETS["latency_p95_ms"], higher_is_better=False),
        "pass_p99": pass_fail(p99, TARGETS["latency_p99_ms"], higher_is_better=False),
    }

    raw_path = run_dir / "latency_raw.csv"
    with open(raw_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["latency_ms"])
        for v in samples:
            w.writerow([v])

    summary_path = run_dir / "latency_summary.csv"
    with open(summary_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=result.keys())
        w.writeheader()
        w.writerow(result)

    if verbose:
        print(
            f"  p50={result['p50_ms']}ms  p95={result['p95_ms']}ms  "
            f"p99={result['p99_ms']}ms  n={result['n_samples']}"
        )
        print(f"Saved: {raw_path}\nSaved: {summary_path}")

    orch.update_latest_link()
    return result


if __name__ == "__main__":
    print("=" * 60)
    print("BENCHMARK v2: PIPELINE LATENCY")
    print("=" * 60)
    run_latency(verbose=True)