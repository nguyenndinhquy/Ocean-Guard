"""L1 throughput — full pipeline (sim → processor → DuckDB)."""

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
    DEFAULT_DB_PATH,
    MEASURE_SECS,
    TARGETS,
    WARMUP_SECS,
    Scenario,
    median,
    pass_fail,
)
from benchmarks.orchestrator import Orchestrator, create_run_dir


def _count_persisted(db_path: Path, since_utc: datetime) -> int:
    conn = duckdb.connect(str(db_path), read_only=True)
    try:
        row = conn.execute(
            """
            SELECT COUNT(*) FROM raw_vms
            WHERE ingest_time_utc >= ?
              AND COALESCE(is_seeded, FALSE) = FALSE
            """,
            [since_utc],
        ).fetchone()
        return int(row[0] or 0) if row else 0
    finally:
        conn.close()


def _metric_rate(before: int, after: int, window_s: float) -> float:
    if window_s <= 0:
        return 0.0
    return max(0, after - before) / window_s


def run_scenario_once(
    orch: Orchestrator,
    scenario: Scenario,
    *,
    clean: bool,
) -> dict[str, Any]:
    orch.stop_all()
    orch.start_processor(clean=clean)
    orch.start_sim(scenario)
    try:
        time.sleep(WARMUP_SECS)
        t0 = time.monotonic()
        since_utc = datetime.now(timezone.utc).replace(tzinfo=None)

        sim_before = int(orch.read_json_metrics(orch.sim_metrics_path).get("sent_total", 0))
        proc_before = int(orch.read_json_metrics(orch.processor_metrics_path).get("pos_written", 0))
        db_before = _count_persisted(orch.db_path, since_utc)

        time.sleep(MEASURE_SECS)
        window_s = time.monotonic() - t0

        sim_after = int(orch.read_json_metrics(orch.sim_metrics_path).get("sent_total", 0))
        proc_after = int(orch.read_json_metrics(orch.processor_metrics_path).get("pos_written", 0))
        db_after = _count_persisted(orch.db_path, since_utc)

        sent_msg_s = _metric_rate(sim_before, sim_after, window_s)
        rx_msg_s = _metric_rate(proc_before, proc_after, window_s)
        persisted_msg_s = _metric_rate(db_before, db_after, window_s)
        sent_delta = max(0, sim_after - sim_before)
        persisted_delta = max(0, db_after - db_before)
        loss_pct = 0.0
        if sent_delta > 0:
            loss_pct = max(0.0, (sent_delta - persisted_delta) / sent_delta * 100.0)

        return {
            "scenario": scenario.id,
            "name": scenario.name,
            "vessel_count": scenario.vessel_count,
            "tick_scale": scenario.tick_scale,
            "expected_msg_s": round(scenario.expected_msg_s, 2),
            "window_secs": round(window_s, 1),
            "sent_msg_s": round(sent_msg_s, 2),
            "rx_msg_s": round(rx_msg_s, 2),
            "persisted_msg_s": round(persisted_msg_s, 2),
            "loss_pct": round(loss_pct, 2),
            "sent_delta": sent_delta,
            "persisted_delta": persisted_delta,
        }
    finally:
        orch.stop_all()


def run_throughput(
    scenarios: list[Scenario],
    *,
    runs: int = 1,
    run_dir: Path | None = None,
    verbose: bool = True,
) -> list[dict[str, Any]]:
    run_dir = run_dir or create_run_dir()
    orch = Orchestrator(run_dir)
    all_rows: list[dict[str, Any]] = []

    for sc in scenarios:
        run_rates: list[dict[str, float]] = []
        for i in range(runs):
            if verbose:
                print(f"\n[{sc.id}] run {i + 1}/{runs} — {sc.description}")
            clean = i == 0
            row = run_scenario_once(orch, sc, clean=clean)
            run_rates.append(row)
            if verbose:
                print(
                    f"  persisted={row['persisted_msg_s']:.2f} msg/s  "
                    f"sent={row['sent_msg_s']:.2f}  loss={row['loss_pct']:.1f}%"
                )

        summary = {
            **run_rates[-1],
            "runs": runs,
            "persisted_msg_s_median": round(
                median([r["persisted_msg_s"] for r in run_rates]), 2
            ),
            "sent_msg_s_median": round(median([r["sent_msg_s"] for r in run_rates]), 2),
            "loss_pct_median": round(median([r["loss_pct"] for r in run_rates]), 2),
        }
        if sc.id == "R1":
            summary["pass_persisted"] = pass_fail(
                summary["persisted_msg_s_median"],
                TARGETS["throughput_r1_persisted_msg_s"],
                higher_is_better=True,
            )
            summary["pass_loss"] = pass_fail(
                summary["loss_pct_median"],
                TARGETS["throughput_loss_pct"],
                higher_is_better=False,
            )
        all_rows.append(summary)

    out = run_dir / "throughput.csv"
    if all_rows:
        with open(out, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=all_rows[0].keys())
            w.writeheader()
            w.writerows(all_rows)
        if verbose:
            print(f"\nSaved: {out}")
    orch.update_latest_link()
    return all_rows


if __name__ == "__main__":
    from benchmarks.config import OPERATIONAL_SCENARIOS

    print("=" * 60)
    print("BENCHMARK v2: PIPELINE THROUGHPUT")
    print("=" * 60)
    run_throughput(list(OPERATIONAL_SCENARIOS), runs=1, verbose=True)