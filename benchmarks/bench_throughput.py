"""
DEPRECATED — use benchmarks/bench_pipeline_throughput.py (full pipeline v2).

benchmarks/bench_throughput.py — Đo THROUGHPUT (msg/s) của pipeline.

Phương pháp:
  Chạy mock TCP sink (không xử lý AIS, chỉ đếm JSON lines) riêng biệt với
  processor thật để đo ceiling throughput của mạng + serialization. Sau đó
  so sánh với throughput thực qua polling DuckDB (nếu processor đang chạy).

Kịch bản:
  (a) baseline : VESSEL_COUNT=20,  TICK_INTERVAL_SCALE=1.0   → ~0.7 msg/s
  (b) load     : VESSEL_COUNT=200, TICK_INTERVAL_SCALE=0.15  → ~1 000 msg/s (mục tiêu)
  (c) stress   : VESSEL_COUNT=500, TICK_INTERVAL_SCALE=0.03  → ~5 000 msg/s (mục tiêu)

Chạy độc lập:
  python benchmarks/bench_throughput.py

Ghi ra:  benchmarks/results/throughput.csv
"""
from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
import threading

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except AttributeError:
    pass
import time
from pathlib import Path
from socket import AF_INET, SO_REUSEADDR, SOCK_STREAM, SOL_SOCKET
from socket import socket as Socket

PROJ_ROOT = Path(__file__).parent.parent
SIM_DIR = PROJ_ROOT / "sim-rust"
RESULTS_DIR = Path(__file__).parent / "results"

MOCK_PORT = 5001          # dùng port khác để không xung đột processor :5000
WARMUP_SECS = 5           # bỏ qua giai đoạn kết nối đầu tiên
WINDOW_SECS = 60          # cửa sổ đo throughput (giây)
CONNECT_TIMEOUT = 30      # timeout chờ simulator kết nối (giây)

SCENARIOS = [
    {
        "name": "baseline",
        "vessel_count": 20,
        "tick_scale": 1.0,
        # 20v × 1/30s ≈ 0.67 msg/s Class B; target 80%
        "target_msg_s": 0.5,
        "description": "20 tàu @30s interval",
    },
    {
        "name": "load",
        "vessel_count": 200,
        "tick_scale": 0.15,
        # 200v × 1/4.5s ≈ 44 msg/s; target 80%
        "target_msg_s": 35.0,
        "description": "200 tàu @4.5s interval (~44 msg/s)",
    },
    {
        "name": "stress",
        "vessel_count": 500,
        "tick_scale": 0.03,
        # 500v × 1/0.9s ≈ 556 msg/s; target 80% (sim min_sleep=500ms đặt trần ~1k msg/s)
        "target_msg_s": 400.0,
        "description": "500 tàu @0.9s interval (~556 msg/s)",
    },
]


# ─────────────────────────────────────────────────────────────────────────────
# Mock TCP sink — đếm JSON lines, không xử lý AIS
# ─────────────────────────────────────────────────────────────────────────────

class MockSink:
    """TCP server đơn giản: nhận byte stream, tách JSON lines, đếm."""

    def __init__(self, port: int = MOCK_PORT) -> None:
        self.port = port
        self._count: int = 0
        self._drop_estimate: int = 0
        self._lock = threading.Lock()
        self._server: Socket | None = None
        self._clients: list[Socket] = []
        self._stop = threading.Event()
        self._ts_list: list[float] = []  # monotonic time per message

    # ── lifecycle ─────────────────────────────────────────────────────────────

    def start(self) -> None:
        self._stop.clear()
        self._server = Socket(AF_INET, SOCK_STREAM)
        self._server.setsockopt(SOL_SOCKET, SO_REUSEADDR, 1)
        self._server.bind(("127.0.0.1", self.port))
        self._server.listen(20)
        self._server.settimeout(0.3)
        threading.Thread(target=self._accept_loop, daemon=True, name="sink-accept").start()

    def stop(self) -> None:
        self._stop.set()
        for c in list(self._clients):
            try:
                c.close()
            except OSError:
                pass
        if self._server:
            try:
                self._server.close()
            except OSError:
                pass

    def reset(self) -> None:
        with self._lock:
            self._count = 0
            self._drop_estimate = 0
            self._ts_list.clear()

    def snapshot(self) -> tuple[int, int, list[float]]:
        with self._lock:
            return self._count, self._drop_estimate, list(self._ts_list)

    # ── network loops ─────────────────────────────────────────────────────────

    def _accept_loop(self) -> None:
        while not self._stop.is_set():
            try:
                conn, _ = self._server.accept()  # type: ignore[union-attr]
                self._clients.append(conn)
                threading.Thread(
                    target=self._recv_loop, args=(conn,), daemon=True, name="sink-recv"
                ).start()
            except OSError:
                pass

    def _recv_loop(self, conn: Socket) -> None:
        buf = ""
        conn.settimeout(0.3)
        try:
            while not self._stop.is_set():
                try:
                    data = conn.recv(65_536)
                except TimeoutError:
                    continue
                except OSError:
                    break
                if not data:
                    break
                buf += data.decode("utf-8", errors="replace")
                while "\n" in buf:
                    line, buf = buf.split("\n", 1)
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        json.loads(line)
                        now = time.monotonic()
                        with self._lock:
                            self._count += 1
                            self._ts_list.append(now)
                    except json.JSONDecodeError:
                        with self._lock:
                            self._drop_estimate += 1
        finally:
            try:
                self._clients.remove(conn)
            except ValueError:
                pass
            try:
                conn.close()
            except OSError:
                pass


# ─────────────────────────────────────────────────────────────────────────────
# Simulator binary helpers
# ─────────────────────────────────────────────────────────────────────────────

def _find_sim_binary() -> Path:
    """Tìm binary simulator đã build; nếu không có thì build --release."""
    candidates = [
        SIM_DIR / "target" / "release" / "ais_simulator.exe",
        SIM_DIR / "target" / "release" / "ais_simulator",
        SIM_DIR / "target" / "release" / "sim-rust.exe",
        SIM_DIR / "target" / "release" / "sim-rust",
    ]
    for p in candidates:
        if p.exists():
            return p
    print("  [build] Không tìm thấy binary, đang build --release...")
    subprocess.run(["cargo", "build", "--release"], cwd=SIM_DIR, check=True)
    for p in candidates:
        if p.exists():
            return p
    raise FileNotFoundError("Không tìm thấy simulator binary sau khi build.")


def _spawn_sim(binary: Path, vessel_count: int, tick_scale: float) -> subprocess.Popen:
    env = os.environ.copy()
    env["SERVER_ADDR"] = f"127.0.0.1:{MOCK_PORT}"
    env["VESSEL_COUNT"] = str(vessel_count)
    env["TICK_INTERVAL_SCALE"] = str(tick_scale)
    return subprocess.Popen(
        [str(binary)],
        cwd=SIM_DIR,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


# ─────────────────────────────────────────────────────────────────────────────
# Metric helpers
# ─────────────────────────────────────────────────────────────────────────────

def _estimate_drops(ts_list: list[float], vessel_count: int, tick_scale: float) -> int:
    """
    Ước tính số message drop bằng cách phát hiện gap bất thường trong chuỗi thời gian.

    Expected interval per vessel ≈ 30s * tick_scale (Class B).
    Gap > 5× expected_interval_combined → có thể có drop.
    """
    if len(ts_list) < 2:
        return 0
    # Expected msg rate across all vessels
    expected_interval_s = (30.0 * tick_scale) / vessel_count
    threshold = expected_interval_s * 5.0
    gaps = [b - a for a, b in zip(ts_list, ts_list[1:])]
    return sum(1 for g in gaps if g > max(threshold, 0.5))


# ─────────────────────────────────────────────────────────────────────────────
# Main benchmark
# ─────────────────────────────────────────────────────────────────────────────

def run_throughput(verbose: bool = True) -> list[dict]:
    """
    Chạy 3 kịch bản throughput, trả danh sách dict kết quả.
    Ghi CSV vào benchmarks/results/throughput.csv.
    """
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    try:
        binary = _find_sim_binary()
    except (FileNotFoundError, subprocess.CalledProcessError) as exc:
        print(f"  [LỖI] Không thể tìm/build simulator: {exc}")
        print("  Hãy chạy: cd sim-rust && cargo build --release")
        return []

    sink = MockSink(port=MOCK_PORT)
    sink.start()
    time.sleep(0.5)  # đợi server socket ready

    results: list[dict] = []

    for sc in SCENARIOS:
        if verbose:
            print(
                f"\n  Kịch bản '{sc['name']}': {sc['description']}\n"
                f"  → Warm-up {WARMUP_SECS}s, sau đó đo {WINDOW_SECS}s ..."
            )

        proc = _spawn_sim(binary, sc["vessel_count"], sc["tick_scale"])

        try:
            # Warm-up: đợi simulator kết nối và ổn định
            time.sleep(WARMUP_SECS)
            sink.reset()
            t0 = time.monotonic()
            time.sleep(WINDOW_SECS)
            t1 = time.monotonic()

            total, parse_errors, ts_list = sink.snapshot()
            actual_window = t1 - t0
            msg_per_s = total / actual_window if actual_window > 0 else 0.0
            drop_est = _estimate_drops(ts_list, sc["vessel_count"], sc["tick_scale"])

        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()

        row = {
            "scenario": sc["name"],
            "description": sc["description"],
            "vessel_count": sc["vessel_count"],
            "tick_scale": sc["tick_scale"],
            "target_msg_s": sc["target_msg_s"],
            "actual_msg_s": round(msg_per_s, 2),
            "total_messages": total,
            "window_secs": round(actual_window, 1),
            "parse_errors": parse_errors,
            "drop_estimate": drop_est,
        }
        results.append(row)

        if verbose:
            flag = "✓" if msg_per_s >= sc["target_msg_s"] * 0.8 else "✗"
            print(
                f"  {flag} actual={msg_per_s:.1f} msg/s  "
                f"total={total:,}  parse_err={parse_errors}  "
                f"drop_estimate={drop_est}"
            )

        time.sleep(3)  # cool-down giữa kịch bản

    sink.stop()

    # Lưu CSV
    if results:
        csv_path = RESULTS_DIR / "throughput.csv"
        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=results[0].keys())
            w.writeheader()
            w.writerows(results)
        if verbose:
            print(f"\n  Đã lưu: {csv_path}")

    return results


if __name__ == "__main__":
    print("=" * 60)
    print("BENCHMARK 1: THROUGHPUT")
    print("=" * 60)
    results = run_throughput(verbose=True)
    if results:
        print("\nKết quả tổng hợp:")
        for r in results:
            flag = "ĐẠT" if r["actual_msg_s"] >= r["target_msg_s"] * 0.8 else "KHÔNG ĐẠT"
            print(
                f"  {r['scenario']:10s} | target={r['target_msg_s']:>6} | "
                f"actual={r['actual_msg_s']:>8.1f} msg/s | {flag}"
            )
