"""L2a — dashboard DuckDB query latency."""

from __future__ import annotations

import csv
import os
import statistics
import sys
import time
from pathlib import Path
from typing import Any, Callable

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except AttributeError:
    pass

from benchmarks.config import PROJ_ROOT, TARGETS, WARMUP_SECS, percentile, pass_fail, SCENARIOS
from benchmarks.orchestrator import Orchestrator, create_run_dir

DASHBOARD_DIR = PROJ_ROOT / "dashboard"
if str(DASHBOARD_DIR) not in sys.path:
    sys.path.insert(0, str(DASHBOARD_DIR))

DEFAULT_RUNS = 10


def _bench_query(fn: Callable[[], Any], runs: int) -> tuple[float, float, float]:
    times: list[float] = []
    for _ in range(runs):
        t0 = time.perf_counter()
        fn()
        times.append((time.perf_counter() - t0) * 1000)
    return statistics.mean(times), percentile(times, 95), max(times)


def run_dashboard_queries(
    *,
    runs: int = DEFAULT_RUNS,
    run_dir: Path | None = None,
    verbose: bool = True,
) -> list[dict[str, Any]]:
    run_dir = run_dir or create_run_dir()
    orch = Orchestrator(run_dir)
    scenario = SCENARIOS["R1"]

    orch.start_processor(clean=True)
    orch.start_sim(scenario)
    time.sleep(WARMUP_SECS + 60)  # allow DB to fill

    import config as dash_config  # noqa: E402
    import queries  # noqa: E402

    dash_config.DB_PATH = str(orch.db_path)

    query_fns: list[tuple[str, Callable[[], Any]]] = [
        ("load_live_dashboard_bundle", lambda: queries.load_live_dashboard_bundle(30)),
        ("load_recent_alerts", lambda: queries.load_recent_alerts(limit=5)),
        ("load_violation_history", lambda: queries.load_violation_history(limit=75)),
        ("load_live_zone_events", lambda: queries.load_live_zone_events(limit=20, minutes=10)),
    ]

    results: list[dict[str, Any]] = []
    try:
        for name, fn in query_fns:
            mean_ms, p95_ms, max_ms = _bench_query(fn, runs)
            row = {
                "query": name,
                "runs": runs,
                "mean_ms": round(mean_ms, 2),
                "p95_ms": round(p95_ms, 2),
                "max_ms": round(max_ms, 2),
                "pass_p95": pass_fail(p95_ms, TARGETS["query_p95_ms"], higher_is_better=False),
            }
            results.append(row)
            if verbose:
                print(f"  {name}: p95={row['p95_ms']}ms ({row['pass_p95']})")
    finally:
        orch.stop_all()

    out = run_dir / "queries.csv"
    if results:
        with open(out, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=results[0].keys())
            w.writeheader()
            w.writerows(results)
        if verbose:
            print(f"Saved: {out}")

    orch.update_latest_link()
    return results


if __name__ == "__main__":
    print("=" * 60)
    print("BENCHMARK v2: DASHBOARD QUERIES")
    print("=" * 60)
    run_dashboard_queries(verbose=True)