#!/usr/bin/env python3
"""
run_all_scenarios.py — Chạy tuần tự tất cả 8 kịch bản sim-rust, merge ground truth.

Cách dùng:
    python scripts/run_all_scenarios.py [--tick-scale 0.01]

Yêu cầu:
    - processor-py đang chạy và lắng nghe ở 127.0.0.1:5000
    - Đang chạy từ thư mục gốc của dự án (ocean-guard/)

Kết quả:
    - logs/ground-truth/ground_truth.jsonl  — ground truth merged từ 8 kịch bản
    - In lệnh chạy evaluator sau khi hoàn thành

Exit codes:
    0 — tất cả 8 kịch bản chạy thành công
    1 — không kết nối được processor hoặc có scenario lỗi
"""

from __future__ import annotations

import argparse
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

# ── Đường dẫn (tương đối từ project root) ─────────────────────────────────────

REPO_ROOT = Path(__file__).parent.parent
SIM_RUST_DIR = REPO_ROOT / "sim-rust"
SCENARIOS_DIR = SIM_RUST_DIR / "scenarios"
GT_DIR = REPO_ROOT / "logs" / "ground-truth"
MERGED_GT = GT_DIR / "ground_truth.jsonl"
DB_PATH = REPO_ROOT / "data" / "db" / "ocean_guard.db"

PROCESSOR_HOST = "127.0.0.1"
PROCESSOR_PORT = 5000
PROCESSOR_TIMEOUT = 3.0  # giây


# ── Kiểm tra processor ─────────────────────────────────────────────────────────

def check_processor() -> bool:
    """Trả True nếu processor đang lắng nghe ở PROCESSOR_HOST:PROCESSOR_PORT."""
    try:
        with socket.create_connection(
            (PROCESSOR_HOST, PROCESSOR_PORT), timeout=PROCESSOR_TIMEOUT
        ):
            return True
    except (OSError, ConnectionRefusedError):
        return False


# ── Chạy một kịch bản ─────────────────────────────────────────────────────────

def run_scenario(
    scenario_file: Path,
    gt_out: Path,
    tick_scale: float,
) -> int:
    """
    Chạy một kịch bản sim-rust.

    Returns:
        Số bản ghi ground truth được ghi ra nếu thành công, -1 nếu lỗi.
    """
    env = {
        **os.environ,
        "SIM_MODE": "scenario",
        "SCENARIO_FILE": str(scenario_file.resolve()),
        "GROUND_TRUTH_OUT": str(gt_out.resolve()),
        "TICK_INTERVAL_SCALE": str(tick_scale),
    }

    try:
        result = subprocess.run(
            ["cargo", "run"],
            cwd=str(SIM_RUST_DIR),
            env=env,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError:
        print("[ERROR] cargo không tìm thấy — kiểm tra Rust toolchain đã cài chưa.", file=sys.stderr)
        return -1

    if result.returncode != 0:
        print(f"[ERROR] Scenario '{scenario_file.stem}' thất bại (exit {result.returncode}):", file=sys.stderr)
        # In 20 dòng cuối của stderr để debug
        stderr_lines = result.stderr.strip().splitlines()
        for line in stderr_lines[-20:]:
            print(f"  {line}", file=sys.stderr)
        return -1

    # Đếm bản ghi trong file GT tạm
    if not gt_out.exists():
        print(f"[WARN] Ground truth không được ghi: {gt_out}", file=sys.stderr)
        return 0

    count = sum(1 for line in gt_out.read_text(encoding="utf-8").splitlines() if line.strip())
    return count


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> int:
    parser = argparse.ArgumentParser(
        description="Chạy tất cả 8 kịch bản sim-rust và merge ground truth."
    )
    parser.add_argument(
        "--tick-scale",
        type=float,
        default=0.01,
        help="Hệ số tốc độ tick (default 0.01 ≈ ~10 phút tổng cho 8 kịch bản).",
    )
    args = parser.parse_args()
    tick_scale = args.tick_scale

    # ── Kiểm tra processor ────────────────────────────────────────────────────
    print(f"Kiểm tra processor tại {PROCESSOR_HOST}:{PROCESSOR_PORT} ...")
    if not check_processor():
        print(
            f"[ERROR] Processor không lắng nghe ở {PROCESSOR_HOST}:{PROCESSOR_PORT}.\n"
            "  → Hãy chạy: cd processor-py && python run_ingest.py",
            file=sys.stderr,
        )
        return 1
    print("  ✓ Processor đang chạy.\n")

    # ── Thu thập scenario files ────────────────────────────────────────────────
    if not SCENARIOS_DIR.exists():
        print(f"[ERROR] Thư mục scenarios không tìm thấy: {SCENARIOS_DIR}", file=sys.stderr)
        return 1

    scenario_files = sorted(SCENARIOS_DIR.glob("*.json"))
    if not scenario_files:
        print(f"[ERROR] Không tìm thấy file .json trong {SCENARIOS_DIR}", file=sys.stderr)
        return 1

    total = len(scenario_files)
    print(f"Tìm thấy {total} kịch bản trong {SCENARIOS_DIR.relative_to(REPO_ROOT)}")
    print(f"Tick scale: {tick_scale}x  |  Ground truth → {MERGED_GT.relative_to(REPO_ROOT)}\n")

    # ── Chuẩn bị thư mục output ───────────────────────────────────────────────
    GT_DIR.mkdir(parents=True, exist_ok=True)
    if MERGED_GT.exists():
        MERGED_GT.unlink()
        print(f"  Đã xóa file cũ: {MERGED_GT.name}")

    # ── Chạy từng kịch bản ───────────────────────────────────────────────────
    t_start = time.time()
    total_records = 0

    for idx, scenario_file in enumerate(scenario_files, 1):
        sc_name = scenario_file.stem
        gt_temp = GT_DIR / f"_tmp_{sc_name}.jsonl"

        print(f"[{idx}/{total}] {sc_name} ...", end="", flush=True)
        t0 = time.time()
        count = run_scenario(scenario_file, gt_temp, tick_scale)

        if count < 0:
            print(f"\n[FAIL] Kịch bản '{sc_name}' gặp lỗi — dừng lại.", file=sys.stderr)
            return 1

        elapsed = time.time() - t0
        print(f" {count} bản ghi GT ({elapsed:.1f}s)")
        total_records += count

        # Append vào merged file
        if gt_temp.exists():
            with MERGED_GT.open("a", encoding="utf-8") as out, gt_temp.open(encoding="utf-8") as src:
                out.write(src.read())
            gt_temp.unlink()

    # ── Tổng kết ─────────────────────────────────────────────────────────────
    elapsed_total = time.time() - t_start
    print(f"\n{'='*60}")
    print(f"Hoàn thành {total}/{total} kịch bản trong {elapsed_total:.1f}s")
    print(f"Tổng ground truth: {total_records} bản ghi → {MERGED_GT.relative_to(REPO_ROOT)}")
    print(f"{'='*60}")
    print("\nBước tiếp theo — chạy evaluator:")
    print(
        f"  python scripts/evaluate_detector_scenarios.py \\\n"
        f"      --db {DB_PATH.relative_to(REPO_ROOT)} \\\n"
        f"      --truth {MERGED_GT.relative_to(REPO_ROOT)}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
