"""
benchmarks/bench_reconnect.py — Đo RECONNECT TIME (s).

Phương pháp:
  Script chạy mock TCP server trên port 5001, spawn sim-rust trỏ vào đó.
  Sau khi simulator kết nối, server đóng connection đột ngột để kích hoạt
  reconnect logic của Rust (exponential backoff: base=1s, cap=30s).
  Đo thời gian từ lúc đóng đến lúc nhận được connection mới.
  Lặp N_TRIALS lần, báo cáo avg + max.

Chi tiết Rust backoff (config.rs):
  RECONNECT_BASE_SECS = 1
  RECONNECT_CAP_SECS  = 30
  → Reconnect thử đầu tiên sau ~1s từ lần disconnect.

Chạy độc lập:
  python benchmarks/bench_reconnect.py [--trials 5] [--timeout 45]

Ghi ra:  benchmarks/results/reconnect.csv
"""
from __future__ import annotations

import argparse
import csv
import math
import os
import subprocess
import sys
import time

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except AttributeError:
    pass
from pathlib import Path
from socket import AF_INET, SO_REUSEADDR, SOCK_STREAM, SOL_SOCKET
from socket import socket as Socket

PROJ_ROOT = Path(__file__).parent.parent
SIM_DIR = PROJ_ROOT / "sim-rust"
RESULTS_DIR = Path(__file__).parent / "results"

BENCH_PORT = 5001               # mock server port — tách biệt với processor :5000
DEFAULT_TRIALS = 5
DEFAULT_TIMEOUT = 45.0          # tối đa 45s mỗi trial (backoff cap=30s)
FIRST_MSG_TIMEOUT = 20.0        # chờ simulator gửi message đầu tiên
VESSEL_COUNT = 5                # nhỏ để giảm noise; mỗi tàu đều có reconnect logic


# ─────────────────────────────────────────────────────────────────────────────
# Simulator binary
# ─────────────────────────────────────────────────────────────────────────────

def _find_sim_binary() -> Path:
    candidates = [
        SIM_DIR / "target" / "release" / "ais_simulator.exe",
        SIM_DIR / "target" / "release" / "ais_simulator",
        SIM_DIR / "target" / "release" / "sim-rust.exe",
        SIM_DIR / "target" / "release" / "sim-rust",
    ]
    for p in candidates:
        if p.exists():
            return p
    print("  [build] Build simulator --release ...")
    subprocess.run(["cargo", "build", "--release"], cwd=SIM_DIR, check=True)
    for p in candidates:
        if p.exists():
            return p
    raise FileNotFoundError("Không tìm thấy simulator binary.")


# ─────────────────────────────────────────────────────────────────────────────
# Single-trial helper
# ─────────────────────────────────────────────────────────────────────────────

def _accept_one(server: Socket, timeout: float) -> Socket | None:
    """Chấp nhận 1 kết nối với timeout, trả None nếu hết giờ."""
    server.settimeout(timeout)
    try:
        conn, _ = server.accept()
        return conn
    except OSError:
        return None


def _drain_until_data(conn: Socket, timeout: float) -> bool:
    """Đọc đến khi nhận dữ liệu đầu tiên (stream ổn định)."""
    conn.settimeout(timeout)
    deadline = time.monotonic() + timeout
    try:
        while time.monotonic() < deadline:
            data = conn.recv(1024)
            if data:
                return True
    except OSError:
        pass
    return False


def _run_trial(server: Socket, accept_timeout: float) -> float | None:
    """
    Chấp nhận kết nối hiện tại, đọc vài byte, đóng đột ngột,
    mở lại listener, đo reconnect time.
    Trả float (giây) hoặc None nếu fail.
    """
    # Chấp nhận kết nối từ simulator
    conn = _accept_one(server, timeout=accept_timeout)
    if conn is None:
        return None

    # Chờ dữ liệu đầu tiên (xác nhận connection ổn định)
    ok = _drain_until_data(conn, timeout=5.0)
    if not ok:
        conn.close()
        return None

    # Đóng connection đột ngột — kích hoạt reconnect Rust
    t_disconnect = time.monotonic()
    try:
        conn.close()
    except OSError:
        pass

    # Đóng server socket, rebind ngay để sẵn sàng nhận kết nối mới
    try:
        server.close()
    except OSError:
        pass

    time.sleep(0.05)  # nhường OS thu hồi port

    new_server = Socket(AF_INET, SOCK_STREAM)
    new_server.setsockopt(SOL_SOCKET, SO_REUSEADDR, 1)
    new_server.bind(("127.0.0.1", BENCH_PORT))
    new_server.listen(20)
    new_server.settimeout(accept_timeout)

    # Đợi reconnect
    new_conn = _accept_one(new_server, timeout=accept_timeout)
    t_reconnect = time.monotonic()

    if new_conn:
        try:
            new_conn.close()
        except OSError:
            pass
        reconnect_time = t_reconnect - t_disconnect
        return reconnect_time, new_server  # type: ignore[return-value]

    new_server.close()
    return None


# ─────────────────────────────────────────────────────────────────────────────
# Main benchmark
# ─────────────────────────────────────────────────────────────────────────────

def run_reconnect(
    n_trials: int = DEFAULT_TRIALS,
    trial_timeout: float = DEFAULT_TIMEOUT,
    verbose: bool = True,
) -> dict:
    """
    Chạy n_trials lần reconnect, báo cáo avg + max.
    Ghi CSV vào benchmarks/results/reconnect.csv.
    """
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    try:
        binary = _find_sim_binary()
    except (FileNotFoundError, subprocess.CalledProcessError) as exc:
        print(f"  [LỖI] {exc}")
        return {}

    # Spawn simulator trỏ vào BENCH_PORT
    env = os.environ.copy()
    env["SERVER_ADDR"] = f"127.0.0.1:{BENCH_PORT}"
    env["VESSEL_COUNT"] = str(VESSEL_COUNT)
    env["TICK_INTERVAL_SCALE"] = "1.0"

    server = Socket(AF_INET, SOCK_STREAM)
    server.setsockopt(SOL_SOCKET, SO_REUSEADDR, 1)
    server.bind(("127.0.0.1", BENCH_PORT))
    server.listen(20)

    proc = subprocess.Popen(
        [str(binary)],
        cwd=SIM_DIR,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    if verbose:
        print(f"  Simulator (PID={proc.pid}) → port {BENCH_PORT}")
        print(f"  Chờ kết nối đầu tiên (timeout={FIRST_MSG_TIMEOUT}s)...")

    # Chờ kết nối đầu tiên để ổn định trước khi bắt đầu trial
    init_conn = _accept_one(server, timeout=FIRST_MSG_TIMEOUT)
    if init_conn is None:
        print("  [LỖI] Simulator không kết nối trong thời gian chờ. Dừng.")
        proc.terminate()
        server.close()
        return {}

    ok = _drain_until_data(init_conn, timeout=10.0)
    if verbose:
        print(f"  Simulator đã kết nối và gửi dữ liệu. Bắt đầu {n_trials} trials...")

    times: list[float] = []
    current_server = server

    for i in range(n_trials):
        result = _run_trial(current_server, accept_timeout=trial_timeout)
        if result is None:
            if verbose:
                print(f"  Trial {i+1}: TIMEOUT / LỖI")
            times.append(float("nan"))
            # Tạo server mới để thử trial tiếp theo
            current_server = Socket(AF_INET, SOCK_STREAM)
            current_server.setsockopt(SOL_SOCKET, SO_REUSEADDR, 1)
            current_server.bind(("127.0.0.1", BENCH_PORT))
            current_server.listen(20)
        else:
            t, current_server = result  # type: ignore[misc]
            times.append(t)
            if verbose:
                print(f"  Trial {i+1}: {t:.3f}s")

    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
    try:
        current_server.close()
    except OSError:
        pass

    valid = [t for t in times if not math.isnan(t)]
    avg_t = sum(valid) / len(valid) if valid else float("nan")
    max_t = max(valid) if valid else float("nan")

    result_dict = {
        "n_trials": n_trials,
        "successful_trials": len(valid),
        "avg_reconnect_s": round(avg_t, 3) if valid else None,
        "max_reconnect_s": round(max_t, 3) if valid else None,
        "all_times_s": [round(t, 3) if not math.isnan(t) else None for t in times],
    }

    # CSV — 1 riga per trial
    csv_path = RESULTS_DIR / "reconnect.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["trial", "reconnect_s"])
        for idx, t in enumerate(times, 1):
            w.writerow([idx, round(t, 3) if not math.isnan(t) else "TIMEOUT"])

    if verbose:
        print(f"\n  avg={avg_t:.3f}s  max={max_t:.3f}s  "
              f"({len(valid)}/{n_trials} trial thành công)")
        print(f"  Đã lưu: {csv_path}")

    return result_dict


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Đo reconnect time")
    parser.add_argument("--trials", type=int, default=DEFAULT_TRIALS)
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT)
    args = parser.parse_args()

    print("=" * 60)
    print("BENCHMARK 4: RECONNECT TIME")
    print("=" * 60)
    result = run_reconnect(n_trials=args.trials, trial_timeout=args.timeout, verbose=True)
    if result:
        TARGET_AVG_S = 5.0
        TARGET_MAX_S = 30.0
        avg_ok = (result.get("avg_reconnect_s") or 999) <= TARGET_AVG_S
        max_ok = (result.get("max_reconnect_s") or 999) <= TARGET_MAX_S
        print(f"  avg ≤ {TARGET_AVG_S}s: {'ĐẠT' if avg_ok else 'KHÔNG ĐẠT'}")
        print(f"  max ≤ {TARGET_MAX_S}s: {'ĐẠT' if max_ok else 'KHÔNG ĐẠT'}")
