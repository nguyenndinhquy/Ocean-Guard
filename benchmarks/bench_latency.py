"""
DEPRECATED — use benchmarks/bench_pipeline_latency.py (UTC instrumentation v2).

benchmarks/bench_latency.py — Đo END-TO-END LATENCY (ms).

Phương pháp (không sửa code nghiệp vụ):
  - t_send  = cột `timestamp` trong AIS message — Rust dùng Utc::now() ngay
               trước khi ghi lên TCP, nên đây là thời điểm gửi thực tế.
  - t_db    = cột `ingest_time` trong raw_vms — DuckDB CURRENT_TIMESTAMP lúc INSERT.
  - latency = t_db − t_send (milli-giây).

  Vì processor gom batch 5s (BATCH_TIMEOUT_SECS), latency pipeline bao gồm:
    network transit  (~ms)
    + batch accumulation (0–5 000 ms)
    + transform (Polars, H3) (~50–500 ms per batch)
    + DuckDB write (~10–100 ms)

  Dashboard có thêm polling interval 5s → E2E với dashboard ≈ latency_pipeline + 5 000 ms.

Yêu cầu: processor-py đang chạy + simulator đang stream data vào DuckDB.
Nếu không đủ sample mới thì script sẽ đợi tối đa `timeout` giây.

Chạy độc lập:
  python benchmarks/bench_latency.py [--samples 1000] [--timeout 120]

Ghi ra:  benchmarks/results/latency.csv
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
    import duckdb
except ImportError:
    print("[ERROR] duckdb not found. Install: pip install duckdb")
    sys.exit(1)

PROJ_ROOT = Path(__file__).parent.parent
DB_PATH = PROJ_ROOT / "data" / "db" / "ocean_guard.db"
RESULTS_DIR = Path(__file__).parent / "results"

BATCH_TIMEOUT_SECS = 5          # cấu hình processor (config.BATCH_TIMEOUT_SECS)
DASHBOARD_POLL_SECS = 5         # Streamlit re-run interval ước tính

# Lọc outlier: latency > 2 phút có thể là timestamp lệch múi giờ → bỏ
MAX_VALID_LATENCY_MS = 120_000


# ─────────────────────────────────────────────────────────────────────────────
# Sampling
# ─────────────────────────────────────────────────────────────────────────────

_QUERY = """
SELECT
    datediff('millisecond', timestamp, ingest_time) AS latency_ms,
    ingest_time,
    mmsi,
    timestamp
FROM raw_vms
WHERE
    is_seeded     = FALSE
    AND timestamp IS NOT NULL
    AND ingest_time IS NOT NULL
ORDER BY ingest_time DESC
LIMIT {limit}
"""


def _fetch_samples(limit: int) -> list[int]:
    """Truy vấn DuckDB, trả danh sách latency_ms hợp lệ."""
    if not DB_PATH.exists():
        return []
    try:
        conn = duckdb.connect(str(DB_PATH), read_only=True)
        rows = conn.execute(_QUERY.format(limit=limit * 2)).fetchall()
        conn.close()
    except Exception as exc:
        print(f"  [WARN] DuckDB query lỗi: {exc}")
        return []

    valid = [
        int(r[0])
        for r in rows
        if r[0] is not None and 0 <= r[0] <= MAX_VALID_LATENCY_MS
    ]
    return valid


def _wait_for_samples(n_samples: int, timeout: float, poll: float = 5.0) -> list[int]:
    """Đợi cho đến khi có đủ n_samples (hoặc timeout)."""
    deadline = time.monotonic() + timeout
    collected: list[int] = []

    while time.monotonic() < deadline:
        batch = _fetch_samples(n_samples)
        # Merge + deduplicate bằng list (ordered) — DuckDB rows là snapshot
        # nên lần poll sau có thể chứa toàn bộ rows poll trước cộng thêm.
        if len(batch) >= n_samples:
            return batch[:n_samples]
        if len(batch) > len(collected):
            collected = batch
            print(f"  ... {len(collected)}/{n_samples} samples")
        time.sleep(poll)

    print(f"  [WARN] Hết timeout — chỉ thu được {len(collected)} samples")
    return collected


# ─────────────────────────────────────────────────────────────────────────────
# Percentile helpers
# ─────────────────────────────────────────────────────────────────────────────

def _percentile(data: list[int], pct: float) -> float:
    if not data:
        return float("nan")
    s = sorted(data)
    k = (len(s) - 1) * pct / 100
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


# ─────────────────────────────────────────────────────────────────────────────
# Main benchmark
# ─────────────────────────────────────────────────────────────────────────────

def run_latency(n_samples: int = 1_000, timeout: float = 120.0, verbose: bool = True) -> dict:
    """
    Thu thập n_samples latency từ DuckDB, tính percentile.
    Trả dict kết quả. Ghi chi tiết ra CSV.
    """
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    if not DB_PATH.exists():
        print(f"  [LỖI] Không tìm thấy DB: {DB_PATH}")
        print("  Hãy chạy processor-py trước: cd processor-py && python run_ingest.py")
        return {}

    if verbose:
        print(f"  Thu thập ≥ {n_samples} samples latency (timeout={timeout}s) ...")
        print(f"  Ghi chú: BATCH_TIMEOUT_SECS={BATCH_TIMEOUT_SECS}s → latency pipeline ≥ {BATCH_TIMEOUT_SECS*1000}ms dự kiến")

    samples = _wait_for_samples(n_samples, timeout=timeout)

    if not samples:
        print("  [LỖI] Không có sample hợp lệ. Kiểm tra processor + simulator đang chạy.")
        return {}

    p50  = _percentile(samples, 50)
    p95  = _percentile(samples, 95)
    p99  = _percentile(samples, 99)
    pmax = max(samples)
    mean = sum(samples) / len(samples)

    # Dashboard thêm polling interval 5s
    p50_dash  = p50  + DASHBOARD_POLL_SECS * 1_000
    p95_dash  = p95  + DASHBOARD_POLL_SECS * 1_000
    p99_dash  = p99  + DASHBOARD_POLL_SECS * 1_000
    pmax_dash = pmax + DASHBOARD_POLL_SECS * 1_000

    result = {
        "n_samples": len(samples),
        "mean_ms": round(mean, 1),
        "p50_ms": round(p50, 1),
        "p95_ms": round(p95, 1),
        "p99_ms": round(p99, 1),
        "max_ms": pmax,
        "p50_with_dashboard_ms": round(p50_dash, 1),
        "p95_with_dashboard_ms": round(p95_dash, 1),
        "p99_with_dashboard_ms": round(p99_dash, 1),
        "max_with_dashboard_ms": pmax_dash,
        "batch_timeout_ms": BATCH_TIMEOUT_SECS * 1_000,
        "dashboard_poll_ms": DASHBOARD_POLL_SECS * 1_000,
    }

    if verbose:
        print(f"\n  n_samples = {len(samples):,}")
        print(f"  Pipeline (sim → DuckDB):   p50={p50:.0f}ms  p95={p95:.0f}ms  p99={p99:.0f}ms  max={pmax}ms")
        print(f"  Với dashboard polling +5s: p50={p50_dash:.0f}ms  p95={p95_dash:.0f}ms  p99={p99_dash:.0f}ms  max={pmax_dash}ms")

    # Lưu raw samples CSV
    raw_path = RESULTS_DIR / "latency_raw.csv"
    with open(raw_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["latency_ms"])
        for v in samples:
            w.writerow([v])

    # Lưu summary CSV
    summary_path = RESULTS_DIR / "latency_summary.csv"
    with open(summary_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=result.keys())
        w.writeheader()
        w.writerow(result)

    if verbose:
        print(f"\n  Đã lưu: {raw_path}")
        print(f"  Đã lưu: {summary_path}")

    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Đo end-to-end latency")
    parser.add_argument("--samples", type=int, default=1_000, help="Số samples tối thiểu")
    parser.add_argument("--timeout", type=float, default=120.0, help="Timeout chờ samples (giây)")
    args = parser.parse_args()

    print("=" * 60)
    print("BENCHMARK 2: END-TO-END LATENCY")
    print("=" * 60)
    result = run_latency(n_samples=args.samples, timeout=args.timeout, verbose=True)
    if result:
        TARGET_P99_MS = 10_000
        flag = "ĐẠT" if result["p99_ms"] <= TARGET_P99_MS else "KHÔNG ĐẠT"
        print(f"\n  Mục tiêu p99 ≤ {TARGET_P99_MS}ms: {flag}")
