"""
DEPRECATED — use benchmarks/run_all.py (benchmark v2).

benchmarks/run_all_benchmarks.py — Chạy tất cả 5 benchmark, in bảng tổng hợp.

Thứ tự chạy:
  1. Conformance  — pure Python, luôn chạy được
  2. Throughput   — cần sim-rust binary (tự spawn/kill tiến trình)
  3. Reconnect    — cần sim-rust binary (tự spawn/kill tiến trình)
  4. Latency      — cần processor-py + simulator đang chạy sẵn (--with-live)
  5. Resources    — cần processor-py + simulator đang chạy sẵn (--with-live)

Chạy:
  # Chỉ offline benchmarks (conformance + throughput + reconnect):
  python benchmarks/run_all_benchmarks.py

  # Đầy đủ 5 benchmark (processor + simulator phải đang chạy trước):
  python benchmarks/run_all_benchmarks.py --with-live

Ghi ra:  benchmarks/results/summary.md
         benchmarks/results/summary.csv
         (+ CSV riêng của từng benchmark)
"""
from __future__ import annotations

import argparse
import csv
import sys
import time

# Windows console UTF-8 compatibility (mirrors processor-py/config.py)
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except AttributeError:
    pass
from pathlib import Path

PROJ_ROOT = Path(__file__).parent.parent
RESULTS_DIR = Path(__file__).parent / "results"

# ─────────────────────────────────────────────────────────────────────────────
# Targets
# ─────────────────────────────────────────────────────────────────────────────

TARGETS = {
    "throughput_baseline_msg_s":    0.5,
    "throughput_load_msg_s":        800.0,
    "throughput_stress_msg_s":      4_000.0,
    "latency_p99_pipeline_ms":      10_000.0,
    "latency_p99_dashboard_ms":     15_000.0,
    "cpu_processor_peak_pct":       80.0,
    "ram_processor_peak_mb":        512.0,
    "reconnect_avg_s":              5.0,
    "reconnect_max_s":              30.0,
    "conformance_match_pct":        95.0,
}


# ─────────────────────────────────────────────────────────────────────────────
# Safe benchmark runners
# ─────────────────────────────────────────────────────────────────────────────

def _run_conformance(verbose: bool) -> dict:
    from benchmarks.bench_conformance import run_conformance
    print("\n" + "=" * 60)
    print("BENCHMARK 5: LOGIC CONFORMANCE")
    print("=" * 60)
    return run_conformance(verbose=verbose)


def _run_throughput(verbose: bool) -> list[dict]:
    from benchmarks.bench_throughput import run_throughput
    print("\n" + "=" * 60)
    print("BENCHMARK 1: THROUGHPUT")
    print("=" * 60)
    return run_throughput(verbose=verbose)


def _run_reconnect(verbose: bool) -> dict:
    from benchmarks.bench_reconnect import run_reconnect
    print("\n" + "=" * 60)
    print("BENCHMARK 4: RECONNECT TIME")
    print("=" * 60)
    return run_reconnect(n_trials=5, verbose=verbose)


def _run_latency(verbose: bool) -> dict:
    from benchmarks.bench_latency import run_latency
    print("\n" + "=" * 60)
    print("BENCHMARK 2: END-TO-END LATENCY")
    print("=" * 60)
    return run_latency(n_samples=1_000, timeout=120.0, verbose=verbose)


def _run_resources(verbose: bool) -> list[dict]:
    from benchmarks.bench_resources import run_resources
    print("\n" + "=" * 60)
    print("BENCHMARK 3: CPU & RAM")
    print("=" * 60)
    return run_resources(duration=60.0, verbose=verbose)


# ─────────────────────────────────────────────────────────────────────────────
# Summary table builder
# ─────────────────────────────────────────────────────────────────────────────

def _fmt(value, unit: str = "") -> str:
    if value is None:
        return "N/A"
    if isinstance(value, float):
        if abs(value) >= 1_000:
            return f"{value:,.0f}{unit}"
        return f"{value:.2f}{unit}"
    return f"{value}{unit}"


def _check(key: str, value) -> str:
    target = TARGETS.get(key)
    if target is None or value is None:
        return "—"
    if key in ("throughput_baseline_msg_s", "throughput_load_msg_s",
               "throughput_stress_msg_s", "conformance_match_pct"):
        return "✓ ĐẠT" if float(value) >= target else "✗ KHÔNG ĐẠT"
    else:
        return "✓ ĐẠT" if float(value) <= target else "✗ KHÔNG ĐẠT"


def build_summary_table(
    thr: list[dict],
    lat: dict,
    res: list[dict],
    rcon: dict,
    conf: dict,
) -> tuple[list[dict], str]:
    """
    Xây dựng bảng tổng hợp.
    Trả (rows, markdown_text).
    """

    def _thr(name: str) -> float | None:
        matches = [r for r in thr if r.get("scenario") == name]
        return matches[0].get("actual_msg_s") if matches else None

    def _res(label: str, key: str) -> float | None:
        matches = [r for r in res if r.get("label") == label]
        return matches[0].get(key) if matches else None

    rows = [
        # ── 1. THROUGHPUT ─────────────────────────────────────────────────────
        {
            "Chỉ số": "Throughput — baseline (20 tàu @30s)",
            "Mục tiêu": f"≥ {TARGETS['throughput_baseline_msg_s']} msg/s",
            "Kết quả đo": _fmt(_thr("baseline"), " msg/s"),
            "Đạt/Không": _check("throughput_baseline_msg_s", _thr("baseline")),
        },
        {
            "Chỉ số": "Throughput — load (200 tàu @4.5s, ~1k msg/s)",
            "Mục tiêu": f"≥ {TARGETS['throughput_load_msg_s']:,.0f} msg/s",
            "Kết quả đo": _fmt(_thr("load"), " msg/s"),
            "Đạt/Không": _check("throughput_load_msg_s", _thr("load")),
        },
        {
            "Chỉ số": "Throughput — stress (500 tàu @0.9s, ~5k msg/s)",
            "Mục tiêu": f"≥ {TARGETS['throughput_stress_msg_s']:,.0f} msg/s",
            "Kết quả đo": _fmt(_thr("stress"), " msg/s"),
            "Đạt/Không": _check("throughput_stress_msg_s", _thr("stress")),
        },
        # ── 2. LATENCY ────────────────────────────────────────────────────────
        {
            "Chỉ số": "Latency p99 — pipeline (sim→DuckDB)",
            "Mục tiêu": f"≤ {TARGETS['latency_p99_pipeline_ms']:,.0f} ms",
            "Kết quả đo": _fmt(lat.get("p99_ms") if lat else None, " ms"),
            "Đạt/Không": _check("latency_p99_pipeline_ms", lat.get("p99_ms") if lat else None),
        },
        {
            "Chỉ số": "Latency p99 — với dashboard polling +5s",
            "Mục tiêu": f"≤ {TARGETS['latency_p99_dashboard_ms']:,.0f} ms",
            "Kết quả đo": _fmt(lat.get("p99_with_dashboard_ms") if lat else None, " ms"),
            "Đạt/Không": _check("latency_p99_dashboard_ms",
                                lat.get("p99_with_dashboard_ms") if lat else None),
        },
        {
            "Chỉ số": "Latency p50 — pipeline",
            "Mục tiêu": "(tham khảo)",
            "Kết quả đo": _fmt(lat.get("p50_ms") if lat else None, " ms"),
            "Đạt/Không": "—",
        },
        {
            "Chỉ số": "Latency max — pipeline",
            "Mục tiêu": "(tham khảo)",
            "Kết quả đo": _fmt(lat.get("max_ms") if lat else None, " ms"),
            "Đạt/Không": "—",
        },
        # ── 3. CPU & RAM ──────────────────────────────────────────────────────
        {
            "Chỉ số": "CPU processor-py (avg %)",
            "Mục tiêu": "(tham khảo)",
            "Kết quả đo": _fmt(_res("processor-py", "cpu_avg_pct"), "%"),
            "Đạt/Không": "—",
        },
        {
            "Chỉ số": "CPU processor-py (peak %)",
            "Mục tiêu": f"≤ {TARGETS['cpu_processor_peak_pct']:.0f}%",
            "Kết quả đo": _fmt(_res("processor-py", "cpu_peak_pct"), "%"),
            "Đạt/Không": _check("cpu_processor_peak_pct",
                                _res("processor-py", "cpu_peak_pct")),
        },
        {
            "Chỉ số": "RAM processor-py (peak MB)",
            "Mục tiêu": f"≤ {TARGETS['ram_processor_peak_mb']:.0f} MB",
            "Kết quả đo": _fmt(_res("processor-py", "mem_peak_mb"), " MB"),
            "Đạt/Không": _check("ram_processor_peak_mb",
                                _res("processor-py", "mem_peak_mb")),
        },
        {
            "Chỉ số": "CPU sim-rust (avg %)",
            "Mục tiêu": "(tham khảo)",
            "Kết quả đo": _fmt(_res("sim-rust", "cpu_avg_pct"), "%"),
            "Đạt/Không": "—",
        },
        {
            "Chỉ số": "RAM sim-rust (peak MB)",
            "Mục tiêu": "(tham khảo)",
            "Kết quả đo": _fmt(_res("sim-rust", "mem_peak_mb"), " MB"),
            "Đạt/Không": "—",
        },
        # ── 4. RECONNECT ──────────────────────────────────────────────────────
        {
            "Chỉ số": "Reconnect time (avg, 5 lần)",
            "Mục tiêu": f"≤ {TARGETS['reconnect_avg_s']:.0f} s",
            "Kết quả đo": _fmt(rcon.get("avg_reconnect_s") if rcon else None, " s"),
            "Đạt/Không": _check("reconnect_avg_s",
                                rcon.get("avg_reconnect_s") if rcon else None),
        },
        {
            "Chỉ số": "Reconnect time (max)",
            "Mục tiêu": f"≤ {TARGETS['reconnect_max_s']:.0f} s",
            "Kết quả đo": _fmt(rcon.get("max_reconnect_s") if rcon else None, " s"),
            "Đạt/Không": _check("reconnect_max_s",
                                rcon.get("max_reconnect_s") if rcon else None),
        },
        # ── 5. CONFORMANCE ────────────────────────────────────────────────────
        {
            "Chỉ số": "Logic conformance — match rate (synthetic)",
            "Mục tiêu": f"≥ {TARGETS['conformance_match_pct']:.0f}%",
            "Kết quả đo": _fmt(conf.get("match_rate_pct") if conf else None, "%"),
            "Đạt/Không": _check("conformance_match_pct",
                                conf.get("match_rate_pct") if conf else None),
        },
        {
            "Chỉ số": "Conformance — is_violation TP",
            "Mục tiêu": "(confusion matrix)",
            "Kết quả đo": str(conf.get("confusion_violation_TP", "N/A")) if conf else "N/A",
            "Đạt/Không": "—",
        },
        {
            "Chỉ số": "Conformance — is_violation FP",
            "Mục tiêu": "(confusion matrix)",
            "Kết quả đo": str(conf.get("confusion_violation_FP", "N/A")) if conf else "N/A",
            "Đạt/Không": "—",
        },
        {
            "Chỉ số": "Conformance — is_violation FN",
            "Mục tiêu": "(confusion matrix)",
            "Kết quả đo": str(conf.get("confusion_violation_FN", "N/A")) if conf else "N/A",
            "Đạt/Không": "—",
        },
    ]

    # Build Markdown
    cols = list(rows[0].keys())
    col_widths = {c: max(len(c), max(len(str(r[c])) for r in rows)) for c in cols}

    def _row(r: dict) -> str:
        return "| " + " | ".join(str(r[c]).ljust(col_widths[c]) for c in cols) + " |"

    header = "| " + " | ".join(c.ljust(col_widths[c]) for c in cols) + " |"
    sep    = "| " + " | ".join("-" * col_widths[c] for c in cols) + " |"
    lines  = [header, sep] + [_row(r) for r in rows]
    md     = "\n".join(lines)

    return rows, md


# ─────────────────────────────────────────────────────────────────────────────
# Main
# ─────────────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Chạy tất cả benchmark Ocean Guard")
    parser.add_argument("--with-live", action="store_true",
                        help="Chạy thêm latency + resources (cần processor+sim đang chạy)")
    parser.add_argument("--quiet", action="store_true",
                        help="Giảm verbose output")
    args = parser.parse_args()
    verbose = not args.quiet

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    t_total_start = time.monotonic()

    # ── Conformance (luôn chạy) ───────────────────────────────────────────────
    conf: dict = {}
    try:
        conf = _run_conformance(verbose)
    except Exception as exc:
        print(f"  [LỖI] Conformance failed: {exc}")

    # ── Throughput (cần binary) ───────────────────────────────────────────────
    thr: list[dict] = []
    try:
        thr = _run_throughput(verbose)
    except Exception as exc:
        print(f"  [LỖI] Throughput failed: {exc}")

    # ── Reconnect (cần binary) ────────────────────────────────────────────────
    rcon: dict = {}
    try:
        rcon = _run_reconnect(verbose)
    except Exception as exc:
        print(f"  [LỖI] Reconnect failed: {exc}")

    # ── Latency + Resources (chỉ nếu --with-live) ────────────────────────────
    lat: dict = {}
    res: list[dict] = []

    if args.with_live:
        try:
            lat = _run_latency(verbose)
        except Exception as exc:
            print(f"  [LỖI] Latency failed: {exc}")
        try:
            res = _run_resources(verbose)
        except Exception as exc:
            print(f"  [LỖI] Resources failed: {exc}")
    else:
        print("\n[INFO] Bỏ qua Latency + Resources (thêm --with-live để chạy).")
        print("       Cần: cd processor-py && python run_ingest.py   (terminal 1)")
        print("            cd sim-rust && VESSEL_COUNT=500 TICK_INTERVAL_SCALE=0.03 cargo run (terminal 2)")

    t_total = time.monotonic() - t_total_start

    # ── Bảng tổng hợp ─────────────────────────────────────────────────────────
    rows, md = build_summary_table(thr, lat, res, rcon, conf)

    print("\n\n" + "=" * 60)
    print("KẾT QUẢ TỔNG HỢP — OCEAN GUARD PERFORMANCE BENCHMARKS")
    print(f"Thời gian chạy: {t_total/60:.1f} phút")
    print("=" * 60)
    print()

    # Markdown table
    print(md)
    print()
    print("**Ghi chú:**")
    print("- Throughput đo tại mock TCP sink (ceiling); processor thực thấp hơn do DuckDB write.")
    print("- Latency = ingest_time − timestamp (wall-clock); bao gồm batch accumulation 5s.")
    print("- Conformance trên synthetic data — KHÔNG phải real-world accuracy.")
    print("- GFW CNN ~90% là benchmark học máy trên dữ liệu AIS toàn cầu nhiều năm,")
    print("  không thể so sánh trực tiếp với rule-based detector này.")

    # Lưu Markdown
    md_path = RESULTS_DIR / "summary.md"
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(f"# Ocean Guard — Performance Benchmark Summary\n\n")
        f.write(f"Ngày đo: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"Thời gian chạy: {t_total/60:.1f} phút\n\n")
        f.write(md)
        f.write("\n\n## Ghi chú\n\n")
        f.write("- **Throughput**: đo tại mock TCP sink (ceiling). Processor thực thấp hơn do DuckDB write overhead.\n")
        f.write("- **Latency**: `ingest_time − timestamp` (wall-clock UTC). Bao gồm batch accumulation 5s của processor.\n")
        f.write("- **Dashboard latency** = pipeline latency + 5s polling interval ước tính.\n")
        f.write("- **Conformance**: synthetic data chỉ kiểm tra logic đúng/sai của business rule, "
                "KHÔNG phải real-world fishing detection accuracy.\n")
        f.write("- **GFW CNN ~90%**: benchmark học máy trên AIS toàn cầu nhiều năm, "
                "không so sánh được với rule-based detector single-node này.\n")

    # Lưu CSV tổng hợp
    csv_path = RESULTS_DIR / "summary.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)

    print(f"\nĐã lưu: {md_path}")
    print(f"Đã lưu: {csv_path}")
    print(f"Raw CSV: {RESULTS_DIR}/")


if __name__ == "__main__":
    main()
