"""
benchmarks/bench_resources.py — Đo CPU & RAM (psutil).

Giám sát tiến trình processor-py và sim-rust trong kịch bản stress
(VESSEL_COUNT=500, TICK_INTERVAL_SCALE=0.03). Lấy sample mỗi 0.5 giây trong 60 giây.

Processor được nhận dạng qua port 5000 (đang LISTEN).
Simulator được nhận dạng qua cmdline chứa "sim-rust".

Yêu cầu:
  pip install psutil
  Processor + simulator phải đang chạy TRƯỚC khi chạy script này.

Chạy độc lập:
  python benchmarks/bench_resources.py [--duration 60] [--interval 0.5]

Ghi ra:  benchmarks/results/resources.csv
         benchmarks/results/resources_timeseries.csv
"""
from __future__ import annotations

import argparse
import csv
import sys
import time

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except AttributeError:
    pass
from pathlib import Path

try:
    import psutil
except ImportError:
    print("[ERROR] psutil not found. Install: pip install psutil")
    sys.exit(1)

RESULTS_DIR = Path(__file__).parent / "results"

DEFAULT_DURATION_SECS = 60
DEFAULT_INTERVAL_SECS = 0.5

PROC_LISTEN_PORT = 5000  # processor lắng nghe port này


# ─────────────────────────────────────────────────────────────────────────────
# Process detection
# ─────────────────────────────────────────────────────────────────────────────

def _find_processor() -> psutil.Process | None:
    """Tìm processor qua port :5000 LISTEN."""
    try:
        for conn in psutil.net_connections(kind="tcp"):
            if (
                conn.laddr.port == PROC_LISTEN_PORT
                and conn.status == "LISTEN"
                and conn.pid
            ):
                return psutil.Process(conn.pid)
    except (psutil.AccessDenied, PermissionError):
        pass
    # Fallback: tìm qua cmdline
    for proc in psutil.process_iter(["pid", "cmdline"]):
        try:
            cmd = " ".join(proc.info.get("cmdline") or [])
            if "run_ingest" in cmd or ("python" in cmd and "ingest" in cmd):
                return proc
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    return None


def _find_simulator() -> psutil.Process | None:
    """Tìm simulator qua cmdline chứa 'sim-rust'."""
    for proc in psutil.process_iter(["pid", "cmdline", "name"]):
        try:
            name = proc.info.get("name") or ""
            cmd = " ".join(proc.info.get("cmdline") or [])
            if "sim-rust" in name.lower() or "sim-rust" in cmd:
                return proc
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    return None


# ─────────────────────────────────────────────────────────────────────────────
# Monitoring loop
# ─────────────────────────────────────────────────────────────────────────────

def _sample(
    proc: psutil.Process,
    cpu_interval: float = 0.1,
) -> tuple[float, float] | None:
    """(cpu_percent, rss_mb) hoặc None nếu process chết."""
    try:
        cpu = proc.cpu_percent(interval=cpu_interval)
        mem = proc.memory_info().rss / 1_024 / 1_024  # bytes → MB
        return cpu, mem
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return None


def _monitor_process(
    proc: psutil.Process,
    label: str,
    duration: float,
    interval: float,
    timeseries: list[dict],
    verbose: bool = True,
) -> dict:
    """
    Giám sát `proc` trong `duration` giây, ghi timeseries, trả summary.
    """
    cpu_samples: list[float] = []
    mem_samples: list[float] = []
    t_start = time.monotonic()

    if verbose:
        print(f"  Giám sát '{label}' (PID={proc.pid}) trong {duration:.0f}s ...")

    # Warm up cpu_percent (lần đầu luôn = 0.0)
    try:
        proc.cpu_percent(interval=0.1)
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return {}

    while (time.monotonic() - t_start) < duration:
        t = time.monotonic() - t_start
        sample = _sample(proc, cpu_interval=0)
        if sample is None:
            if verbose:
                print(f"  [WARN] '{label}' đã tắt sau {t:.1f}s")
            break
        cpu, mem = sample
        cpu_samples.append(cpu)
        mem_samples.append(mem)
        timeseries.append(
            {"elapsed_s": round(t, 2), "process": label, "cpu_pct": cpu, "mem_mb": round(mem, 2)}
        )
        time.sleep(interval)

    if not cpu_samples:
        return {"label": label, "error": "no samples"}

    return {
        "label": label,
        "pid": proc.pid,
        "n_samples": len(cpu_samples),
        "cpu_avg_pct": round(sum(cpu_samples) / len(cpu_samples), 2),
        "cpu_peak_pct": round(max(cpu_samples), 2),
        "mem_avg_mb": round(sum(mem_samples) / len(mem_samples), 2),
        "mem_peak_mb": round(max(mem_samples), 2),
    }


# ─────────────────────────────────────────────────────────────────────────────
# Main benchmark
# ─────────────────────────────────────────────────────────────────────────────

def run_resources(
    duration: float = DEFAULT_DURATION_SECS,
    interval: float = DEFAULT_INTERVAL_SECS,
    verbose: bool = True,
    run_dir: Path | None = None,
) -> list[dict]:
    """
    Giám sát processor và simulator song song.
    Trả danh sách summary dict (1 phần tử mỗi tiến trình).
    """
    out_dir = run_dir or RESULTS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    proc_py = _find_processor()
    proc_sim = _find_simulator()

    if proc_py is None:
        print("  [LỖI] Không tìm thấy processor-py (port 5000 LISTEN).")
        print("  Hãy chạy: cd processor-py && python run_ingest.py")
    if proc_sim is None:
        print("  [LỖI] Không tìm thấy sim-rust.")
        print("  Hãy chạy: cd sim-rust && VESSEL_COUNT=500 TICK_INTERVAL_SCALE=0.03 cargo run")

    targets = []
    if proc_py:
        targets.append((proc_py, "processor-py"))
    if proc_sim:
        targets.append((proc_sim, "sim-rust"))

    if not targets:
        return []

    timeseries: list[dict] = []
    results: list[dict] = []

    # Giám sát tuần tự từng tiến trình (không cần parallel vì cpu_percent() blocking)
    # Để giám sát song song, cần 2 thread
    import threading

    def _mon(p: psutil.Process, label: str) -> None:
        r = _monitor_process(p, label, duration, interval, timeseries, verbose)
        results.append(r)

    threads = [threading.Thread(target=_mon, args=t, daemon=True) for t in targets]
    for th in threads:
        th.start()
    for th in threads:
        th.join()

    # Lưu timeseries CSV
    ts_path = out_dir / "resources_timeseries.csv"
    if timeseries:
        with open(ts_path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=timeseries[0].keys())
            w.writeheader()
            w.writerows(timeseries)

    # Lưu summary CSV
    summary_path = out_dir / "resources.csv"
    if results:
        cols = ["label", "pid", "n_samples", "cpu_avg_pct", "cpu_peak_pct",
                "mem_avg_mb", "mem_peak_mb"]
        with open(summary_path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            w.writerows(results)

    if verbose:
        print(f"\n  Đã lưu: {ts_path}")
        print(f"  Đã lưu: {summary_path}")
        for r in results:
            if "error" not in r:
                print(
                    f"  {r.get('label')}: "
                    f"CPU avg={r.get('cpu_avg_pct')}% peak={r.get('cpu_peak_pct')}%  "
                    f"RAM avg={r.get('mem_avg_mb')} MB peak={r.get('mem_peak_mb')} MB"
                )

    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Đo CPU & RAM của processor + simulator")
    parser.add_argument("--duration", type=float, default=DEFAULT_DURATION_SECS,
                        help="Thời gian giám sát (giây)")
    parser.add_argument("--interval", type=float, default=DEFAULT_INTERVAL_SECS,
                        help="Chu kỳ lấy sample (giây)")
    args = parser.parse_args()

    print("=" * 60)
    print("BENCHMARK 3: CPU & RAM")
    print("=" * 60)
    print("Lưu ý: Đảm bảo simulator đang chạy ở chế độ stress trước:")
    print("  cd sim-rust && VESSEL_COUNT=500 TICK_INTERVAL_SCALE=0.03 cargo run")
    print()
    results = run_resources(duration=args.duration, interval=args.interval, verbose=True)

    CPU_TARGET = 80.0
    RAM_TARGET_MB = 512.0
    for r in results:
        if "error" in r:
            continue
        cpu_ok = r.get("cpu_peak_pct", 999) <= CPU_TARGET
        ram_ok = r.get("mem_peak_mb", 999) <= RAM_TARGET_MB
        print(
            f"  {r['label']}: CPU peak {'ĐẠT' if cpu_ok else 'KHÔNG ĐẠT'} "
            f"(target ≤{CPU_TARGET}%)  "
            f"RAM peak {'ĐẠT' if ram_ok else 'KHÔNG ĐẠT'} "
            f"(target ≤{RAM_TARGET_MB}MB)"
        )
