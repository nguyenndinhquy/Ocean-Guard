"""
Benchmark v2 — run all tiers and write summary.

  python benchmarks/run_all.py --tier operational --runs 1
  python benchmarks/run_all.py --tier all --runs 3
"""

from __future__ import annotations

import argparse
import csv
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except AttributeError:
    pass

from benchmarks.bench_dashboard_queries import run_dashboard_queries
from benchmarks.bench_data_freshness import run_data_freshness
from benchmarks.bench_pipeline_latency import run_latency
from benchmarks.bench_pipeline_throughput import run_throughput
from benchmarks.bench_reconnect import run_reconnect
from benchmarks.bench_resources import run_resources
from benchmarks.bench_stress import run_stress
from benchmarks.config import OPERATIONAL_SCENARIOS, TARGETS
from benchmarks.orchestrator import Orchestrator, create_run_dir


def _row(metric: str, target: str, value: str, status: str) -> dict[str, str]:
    return {"Chỉ số": metric, "Mục tiêu": target, "Kết quả": value, "Đạt/Không": status}


def build_summary(
    throughput: list[dict],
    latency: dict,
    queries: list[dict],
    freshness: dict,
    resources: list[dict],
    reconnect: dict,
    stress: list[dict] | None,
) -> tuple[list[dict[str, str]], str]:
    rows: list[dict[str, str]] = []

    r1 = next((r for r in throughput if r.get("scenario") == "R1"), {})
    rows.append(_row(
        "Throughput R1 — persisted msg/s",
        f"≥ {TARGETS['throughput_r1_persisted_msg_s']}",
        str(r1.get("persisted_msg_s_median", "N/A")),
        r1.get("pass_persisted", "—"),
    ))
    rows.append(_row(
        "Throughput R1 — loss %",
        f"= {TARGETS['throughput_loss_pct']}%",
        str(r1.get("loss_pct_median", "N/A")),
        r1.get("pass_loss", "—"),
    ))

    if latency:
        rows.extend([
            _row("Pipeline latency p50", f"≤ {TARGETS['latency_p50_ms']:.0f} ms", str(latency.get("p50_ms", "N/A")), latency.get("pass_p50", "—")),
            _row("Pipeline latency p95", f"≤ {TARGETS['latency_p95_ms']:.0f} ms", str(latency.get("p95_ms", "N/A")), latency.get("pass_p95", "—")),
            _row("Pipeline latency p99", f"≤ {TARGETS['latency_p99_ms']:.0f} ms", str(latency.get("p99_ms", "N/A")), latency.get("pass_p99", "—")),
        ])

    for q in queries:
        rows.append(_row(
            f"Query p95 — {q.get('query')}",
            f"≤ {TARGETS['query_p95_ms']:.0f} ms",
            str(q.get("p95_ms", "N/A")),
            q.get("pass_p95", "—"),
        ))

    if freshness:
        rows.append(_row(
            "Data freshness p95",
            f"≤ {TARGETS['freshness_p95_ms']:.0f} ms",
            str(freshness.get("p95_age_ms", "N/A")),
            freshness.get("pass_p95", "—"),
        ))

    for r in resources:
        if "error" in r:
            continue
        label = r.get("label", "?")
        cpu_peak = r.get("cpu_peak_pct", "N/A")
        ram_peak = r.get("mem_peak_mb", "N/A")
        cpu_target = TARGETS["cpu_processor_peak_pct"] if "processor" in label else TARGETS["cpu_sim_peak_pct"]
        ram_target = TARGETS["ram_processor_peak_mb"] if "processor" in label else TARGETS["ram_sim_peak_mb"]
        cpu_ok = "PASS" if isinstance(cpu_peak, (int, float)) and cpu_peak <= cpu_target else "FAIL"
        ram_ok = "PASS" if isinstance(ram_peak, (int, float)) and ram_peak <= ram_target else "FAIL"
        rows.append(_row(f"CPU peak — {label}", f"≤ {cpu_target}%", str(cpu_peak), cpu_ok))
        rows.append(_row(f"RAM peak — {label}", f"≤ {ram_target} MB", str(ram_peak), ram_ok))

    if reconnect:
        rows.append(_row(
            "Reconnect p95",
            f"≤ {TARGETS['reconnect_p95_s']} s",
            str(reconnect.get("p95_reconnect_s", "N/A")),
            reconnect.get("pass_p95", "—"),
        ))

    if stress:
        s1 = stress[0] if stress else {}
        rows.append(_row(
            "Stress S1 — max persisted msg/s (appendix)",
            "ghi nhận",
            str(s1.get("persisted_msg_s_median", "N/A")),
            "—",
        ))

    md_lines = [
        "# Ocean Guard — Benchmark v2 Summary",
        f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        "",
        "| Chỉ số | Mục tiêu | Kết quả | Đạt/Không |",
        "|--------|----------|---------|-----------|",
    ]
    for row in rows:
        md_lines.append(
            f"| {row['Chỉ số']} | {row['Mục tiêu']} | {row['Kết quả']} | {row['Đạt/Không']} |"
        )
    return rows, "\n".join(md_lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Ocean Guard benchmark v2")
    parser.add_argument("--tier", choices=("operational", "all"), default="operational")
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--skip-l2", action="store_true", help="Skip dashboard query + freshness")
    args = parser.parse_args()

    run_dir = create_run_dir()
    orch = Orchestrator(run_dir)
    print(f"Run directory: {run_dir}")

    throughput = run_throughput(list(OPERATIONAL_SCENARIOS), runs=args.runs, run_dir=run_dir, verbose=True)
    latency = run_latency(run_dir=run_dir, verbose=True)

    orch.start_processor(clean=True)
    from benchmarks.config import SCENARIOS
    orch.start_sim(SCENARIOS["R1"])
    import time
    time.sleep(30)
    resources = run_resources(run_dir=run_dir, verbose=True)
    orch.stop_all()

    reconnect = run_reconnect(run_dir=run_dir, verbose=True)

    queries: list[dict] = []
    freshness: dict = {}
    if not args.skip_l2:
        queries = run_dashboard_queries(run_dir=run_dir, verbose=True)
        freshness = run_data_freshness(run_dir=run_dir, verbose=True)

    stress: list[dict] | None = None
    if args.tier == "all":
        stress = run_stress(runs=1, verbose=True)

    rows, md = build_summary(throughput, latency, queries, freshness, resources, reconnect, stress)

    summary_md = run_dir / "summary.md"
    summary_csv = run_dir / "summary.csv"
    summary_md.write_text(md, encoding="utf-8")
    with open(summary_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)

    orch.update_latest_link()
    print(f"\nSummary: {summary_md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())