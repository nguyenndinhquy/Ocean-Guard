#!/usr/bin/env python3
"""
evaluate_detector_scenarios.py — So sánh kết quả chuẩn với kết quả phát hiện từ DuckDB.

Cách dùng:
    python scripts/evaluate_detector_scenarios.py \
        --db data/db/ocean_guard.db \
        --truth logs/ground-truth/ground_truth.jsonl \
        [--tolerance 45] \
        [--require-scenarios restricted_fishing,position_jump]

Mã thoát:
    0 — tất cả kịch bản bắt buộc đạt yêu cầu
    1 — một hoặc nhiều kịch bản thất bại hoặc không tìm thấy bản ghi khớp
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import duckdb

# Console Windows mặc định cp1252 không in được tiếng Việt → ép UTF-8
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except AttributeError:
    pass


# ── Ngưỡng sai số & giới hạn ─────────────────────────────────────────────────

DEFAULT_TOLERANCE_S = 45
# Tỉ lệ khớp tối thiểu (bản ghi kết quả chuẩn khớp / tổng) để đạt
MIN_MATCH_RATE = 0.50

# Các kịch bản bắt buộc phải PASS để exit code = 0
REQUIRED_SCENARIOS = {
    "restricted_fishing",
    "position_jump",
    "legal_purse_seine_circle",
    "legal_trawler_zigzag",
    "anchored_not_fishing",
    "slow_transit_not_fishing",
    "approach_restricted_then_enter",
    "near_restricted_turn_away",
}

# ── Hàm tiện ích ─────────────────────────────────────────────────────────────


def parse_ts(ts: str) -> datetime:
    """Phân tích timestamp ISO từ kết quả chuẩn và DuckDB, chuẩn hoá về UTC."""
    raw = str(ts).strip()
    normalized = raw
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    if "T" not in normalized and " " in normalized:
        normalized = normalized.replace(" ", "T", 1)

    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        parsed = datetime.strptime(raw.rstrip("Z"), "%Y-%m-%dT%H:%M:%S")

    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def abs_seconds(a: datetime, b: datetime) -> float:
    return abs((a - b).total_seconds())


# ── Tải kết quả chuẩn ────────────────────────────────────────────────────────


def load_ground_truth(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as e:
                print(f"[WARN] kết quả chuẩn dòng {lineno} JSON không hợp lệ: {e}", file=sys.stderr)
    return records


# ── Truy vấn DuckDB ──────────────────────────────────────────────────────────


def _connect_read_only(db_path: Path, attempts: int = 80, delay: float = 0.2):
    """Mở DB read_only, retry khi va chạm lock với processor (writer live).

    Với sim live 500 tàu, writer giữ file gần như liên tục. Một lần open
    read_only đơn lẻ hay trượt — retry ~10s để evaluator chạy được cả khi
    processor đang ghi (quan trọng cho demo/quay video, không cần dừng sim).
    """
    for i in range(attempts - 1):
        try:
            return duckdb.connect(str(db_path), read_only=True)
        except duckdb.IOException:
            if i == 0:
                print("  DB đang bận (processor ghi) — đang thử lại...", file=sys.stderr)
            time.sleep(delay)
    return duckdb.connect(str(db_path), read_only=True)


def load_detector_output(db_path: Path, mmsis: set[int]) -> list[dict[str, Any]]:
    """Lấy các hàng raw_vms liên quan đến MMSI của các kịch bản."""
    if not db_path.exists():
        raise FileNotFoundError(f"DuckDB not found: {db_path}")

    mmsi_list = ", ".join(str(m) for m in mmsis)
    conn = _connect_read_only(db_path)
    try:
        rows = conn.execute(
            f"""
            SELECT
                mmsi,
                CAST(timestamp AS VARCHAR) AS timestamp,
                COALESCE(activity_state, 'unknown')  AS activity_state,
                COALESCE(risk_level, 'unknown')      AS risk_level,
                COALESCE(position_quality, 'unknown') AS position_quality,
                COALESCE(location_method, 'unknown') AS location_method
            FROM raw_vms
            WHERE mmsi IN ({mmsi_list})
            ORDER BY mmsi, timestamp
            """
        ).fetchall()
    finally:
        conn.close()

    columns = ["mmsi", "timestamp", "activity_state", "risk_level",
               "position_quality", "location_method"]
    return [dict(zip(columns, r)) for r in rows]


# ── So khớp bản ghi ──────────────────────────────────────────────────────────


def build_index(
    detector_rows: list[dict[str, Any]],
) -> dict[int, list[dict[str, Any]]]:
    """Nhóm các hàng kết quả phát hiện theo MMSI để tra cứu nhanh."""
    idx: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for row in detector_rows:
        idx[int(row["mmsi"])].append(row)
    return idx


def find_nearest(
    gt_ts: datetime,
    mmsi: int,
    det_index: dict[int, list[dict[str, Any]]],
    tolerance_s: int,
) -> dict[str, Any] | None:
    candidates = det_index.get(mmsi, [])
    best: dict[str, Any] | None = None
    best_delta = float("inf")
    for row in candidates:
        try:
            row_ts = parse_ts(row["timestamp"])
        except ValueError:
            continue
        delta = abs_seconds(gt_ts, row_ts)
        if delta <= tolerance_s and delta < best_delta:
            best_delta = delta
            best = row
    return best


# ── So sánh kết quả ──────────────────────────────────────────────────────────


class FieldResult:
    def __init__(self, name: str) -> None:
        self.name = name
        self.tp = 0   # kỳ vọng == thực tế (đúng)
        self.fp = 0   # thực tế dương khi kỳ vọng âm
        self.fn = 0   # thực tế âm khi kỳ vọng dương
        self.other = 0  # phân loại sai khác

    def add(self, expected: str, actual: str) -> None:
        if expected == actual:
            self.tp += 1
        else:
            self.other += 1

    @property
    def total(self) -> int:
        return self.tp + self.fp + self.fn + self.other

    @property
    def accuracy(self) -> float:
        return self.tp / self.total if self.total else 0.0


def compare_records(
    gt: dict[str, Any],
    det: dict[str, Any],
    field_results: dict[str, FieldResult],
    mismatch_log: list[dict[str, Any]],
) -> None:
    checks = [
        ("activity_state", "expected_activity_state"),
        ("risk_level", "expected_risk_level"),
        ("position_quality", "expected_position_quality"),
    ]
    for det_col, gt_col in checks:
        expected = gt.get(gt_col, "unknown")
        actual = det.get(det_col, "unknown")
        field_results[det_col].add(expected, actual)
        if expected != actual:
            mismatch_log.append(
                {
                    "scenario": gt.get("scenario"),
                    "mmsi": gt.get("mmsi"),
                    "timestamp": gt.get("timestamp"),
                    "field": det_col,
                    "expected": expected,
                    "actual": actual,
                    "truth_activity": gt.get("truth_activity"),
                    "truth_violation": gt.get("truth_violation"),
                    "truth_zone": gt.get("truth_zone"),
                }
            )


# ── Tiêu chí chấp nhận theo kịch bản ────────────────────────────────────────


def check_scenario_criteria(
    scenario_name: str,
    gt_records: list[dict[str, Any]],
    det_index: dict[int, list[dict[str, Any]]],
    tolerance_s: int,
) -> tuple[bool, str]:
    """Trả về (đạt, lý do) cho tiêu chí chấp nhận của từng kịch bản."""

    def get_actuals(mmsi: int, ts_str: str) -> dict[str, str] | None:
        try:
            ts = parse_ts(ts_str)
        except ValueError:
            return None
        match = find_nearest(ts, mmsi, det_index, tolerance_s)
        return match

    matched_records = [
        (r, det)
        for r in gt_records
        if (det := get_actuals(r["mmsi"], r["timestamp"])) is not None
    ]
    if not matched_records:
        return False, "Không tìm thấy hàng nào khớp với timestamp của kịch bản"

    if scenario_name == "restricted_fishing":
        restricted_fishing = [
            det for r, det in matched_records
            if r.get("truth_activity") == "fishing" and r.get("truth_violation")
        ]
        critical = sum(det["risk_level"] == "critical" for det in restricted_fishing)
        if critical == 0:
            return False, "Cần ít nhất một điểm rủi ro nguy hiểm khi đánh bắt trong vùng cấm"
        return True, f"OK ({critical}/{len(restricted_fishing)} điểm đánh bắt trong vùng cấm đạt mức nguy hiểm)"

    elif scenario_name == "position_jump":
        jump_points = [
            det for r, det in matched_records
            if r.get("truth_anomaly") == "jump"
        ]
        unreliable = sum(det["position_quality"] == "unreliable" for det in jump_points)
        if jump_points and unreliable == 0:
            return False, "Cần ít nhất một điểm vị trí không đáng tin khi phát hiện nhảy vị trí"
        return True, f"OK ({unreliable}/{len(jump_points)} điểm nhảy vị trí được đánh dấu không đáng tin)"

    elif scenario_name == "legal_purse_seine_circle":
        critical = sum(det["risk_level"] == "critical" for _, det in matched_records)
        if critical:
            return False, f"Vây lưới hợp pháp KHÔNG được đạt mức rủi ro nguy hiểm ({critical} điểm)"
        return True, "OK (không có điểm nào đạt mức nguy hiểm)"

    elif scenario_name == "legal_trawler_zigzag":
        critical = sum(det["risk_level"] == "critical" for _, det in matched_records)
        zigzag = [
            det for r, det in matched_records
            if r.get("truth_activity") == "zigzag"
        ]
        suspected = sum(det["activity_state"] == "suspected_fishing" for det in zigzag)
        if critical:
            return False, f"Lưới kéo zigzag hợp pháp KHÔNG được đạt mức nguy hiểm ({critical} điểm)"
        if zigzag and suspected / len(zigzag) < 0.50:
            return False, f"Cần đa số điểm zigzag bị nhận dạng nghi ngờ đánh bắt ({suspected}/{len(zigzag)})"
        return True, f"OK ({suspected}/{len(zigzag)} điểm zigzag nghi ngờ đánh bắt; không có điểm nguy hiểm)"

    elif scenario_name == "anchored_not_fishing":
        anchored = [
            det for r, det in matched_records
            if r.get("truth_activity") == "anchored"
        ]
        suspected = sum(det["activity_state"] == "suspected_fishing" for det in anchored)
        if suspected:
            return False, f"Tàu neo đậu KHÔNG được bị nhận dạng là nghi ngờ đánh bắt ({suspected} điểm)"
        return True, "OK (không có điểm neo đậu nào bị nhận dạng nghi ngờ đánh bắt)"

    elif scenario_name == "slow_transit_not_fishing":
        transit = [
            det for r, det in matched_records
            if r.get("truth_activity") == "transit"
        ]
        suspected = sum(det["activity_state"] == "suspected_fishing" for det in transit)
        rate = suspected / len(transit) if transit else 0.0
        if rate > 0.10:
            return False, f"Tỉ lệ nhận định sai nghi ngờ đánh bắt khi di chuyển chậm quá cao ({rate:.1%})"
        return True, f"OK (tỉ lệ nhận định sai nghi ngờ đánh bắt {rate:.1%})"

    elif scenario_name == "approach_restricted_then_enter":
        timed = [(r["timestamp"], det) for r, det in matched_records]
        timed.sort(key=lambda x: x[0])
        risk_sequence = [d["risk_level"] for _, d in timed]
        has_escalation = any(
            risk_sequence[i] in ("watch", "warning")
            and risk_sequence[j] == "critical"
            for i in range(len(risk_sequence))
            for j in range(i + 1, len(risk_sequence))
        )
        if not has_escalation:
            return False, f"Cần mức rủi ro tăng dần đến nguy hiểm; chuỗi hiện tại={risk_sequence[:10]}"
        return True, "OK"

    elif scenario_name == "near_restricted_turn_away":
        critical = sum(det["risk_level"] == "critical" for _, det in matched_records)
        if critical:
            return False, f"Tàu gần vùng cấm rồi quay đầu KHÔNG được đạt mức nguy hiểm ({critical} điểm)"
        return True, "OK (không có điểm nào đạt mức nguy hiểm)"

    return True, "OK (không có tiêu chí riêng)"


# ── Main ──────────────────────────────────────────────────────────────────────


def main() -> int:
    parser = argparse.ArgumentParser(description="Đánh giá kết quả phát hiện theo kịch bản")
    parser.add_argument("--db", required=True, help="Đường dẫn đến ocean_guard.db")
    parser.add_argument("--truth", required=True, help="Đường dẫn đến ground_truth.jsonl")
    parser.add_argument("--tolerance", type=int, default=DEFAULT_TOLERANCE_S,
                        help=f"Ngưỡng sai số timestamp (giây, mặc định {DEFAULT_TOLERANCE_S})")
    parser.add_argument("--require-scenarios", default="",
                        help="Danh sách kịch bản bắt buộc cách nhau bằng dấu phẩy (mặc định: tất cả)")
    args = parser.parse_args()

    db_path = Path(args.db)
    truth_path = Path(args.truth)

    if not truth_path.exists():
        print(f"[ERROR] Không tìm thấy file kết quả chuẩn: {truth_path}", file=sys.stderr)
        return 1

    # ── Tải kết quả chuẩn ────────────────────────────────────────────────────
    gt_all = load_ground_truth(truth_path)
    if not gt_all:
        print("[ERROR] File kết quả chuẩn rỗng.", file=sys.stderr)
        return 1

    print(f"Kết quả chuẩn: tải {len(gt_all)} bản ghi từ {truth_path}")

    # Xác định kịch bản bắt buộc
    required = (
        {s.strip() for s in args.require_scenarios.split(",") if s.strip()}
        or REQUIRED_SCENARIOS
    )

    # ── Tải kết quả từ bộ phát hiện ──────────────────────────────────────────
    all_mmsis = {int(r["mmsi"]) for r in gt_all}
    try:
        det_rows = load_detector_output(db_path, all_mmsis)
    except FileNotFoundError as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        return 1

    print(f"Kết quả bộ phát hiện: {len(det_rows)} hàng trong raw_vms cho {len(all_mmsis)} MMSI")

    if not det_rows:
        print("[ERROR] Không có kết quả từ bộ phát hiện — processor đã chạy chưa?", file=sys.stderr)
        return 1

    det_index = build_index(det_rows)

    # ── Độ chính xác theo từng trường ────────────────────────────────────────
    field_results = {
        "activity_state": FieldResult("activity_state"),
        "risk_level": FieldResult("risk_level"),
        "position_quality": FieldResult("position_quality"),
    }
    mismatch_log: list[dict[str, Any]] = []
    matched = 0
    unmatched = 0

    for gt in gt_all:
        mmsi = int(gt["mmsi"])
        try:
            gt_ts = parse_ts(gt["timestamp"])
        except ValueError:
            unmatched += 1
            continue
        det = find_nearest(gt_ts, mmsi, det_index, args.tolerance)
        if det is None:
            unmatched += 1
            continue
        matched += 1
        compare_records(gt, det, field_results, mismatch_log)

    match_rate = matched / len(gt_all) if gt_all else 0.0

    # ── In kết quả ───────────────────────────────────────────────────────────
    print("\n" + "=" * 60)
    print("TÓM TẮT ĐỘ CHÍNH XÁC THEO TRƯỜNG")
    print("=" * 60)
    header = f"{'Trường':<25} {'Đúng':>8} {'Sai':>8} {'Tổng':>8} {'Độ chính xác':>14}"
    print(header)
    print("-" * 60)
    for name, fr in field_results.items():
        print(
            f"{name:<25} {fr.tp:>8} {fr.other:>8} {fr.total:>8} {fr.accuracy:>13.1%}"
        )

    print(f"\nTỉ lệ khớp bản ghi: {matched}/{len(gt_all)} ({match_rate:.1%}) "
          f"trong ±{args.tolerance}s  |  {unmatched} không khớp")

    # ── Tiêu chí chấp nhận kịch bản ─────────────────────────────────────────
    scenarios_in_gt: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in gt_all:
        scenarios_in_gt[r.get("scenario", "unknown")].append(r)

    print("\n" + "=" * 60)
    print("TIÊU CHÍ CHẤP NHẬN KỊCH BẢN")
    print("=" * 60)

    all_required_passed = True
    for sc_name, sc_gt in sorted(scenarios_in_gt.items()):
        passed, reason = check_scenario_criteria(
            sc_name, sc_gt, det_index, args.tolerance
        )
        status = "PASS" if passed else "FAIL"
        is_required = sc_name in required
        marker = " *" if is_required else ""
        print(f"  [{status}]{marker:2s} {sc_name:<40} {reason}")
        if is_required and not passed:
            all_required_passed = False

    # ── Các bản ghi không khớp hàng đầu ─────────────────────────────────────
    if mismatch_log:
        print(f"\nCác bản ghi không khớp (hiển thị tối đa 20 trong {len(mismatch_log)}):")
        for mm in mismatch_log[:20]:
            print(
                f"  {mm['scenario']}/{mm['mmsi']} @{mm['timestamp']}"
                f"  {mm['field']}: kỳ vọng={mm['expected']} thực tế={mm['actual']}"
                f"  (hđ={mm['truth_activity']} vùng={mm['truth_zone']})"
            )

    # ── Mã thoát ──────────────────────────────────────────────────────────────
    print()
    if match_rate < MIN_MATCH_RATE:
        print(
            f"[FAIL] Tỉ lệ khớp {match_rate:.1%} thấp hơn mức tối thiểu {MIN_MATCH_RATE:.0%}",
            file=sys.stderr,
        )
        return 1

    if not all_required_passed:
        print("[FAIL] Một hoặc nhiều kịch bản bắt buộc không đạt yêu cầu.", file=sys.stderr)
        return 1

    print("[PASS] Tất cả kịch bản bắt buộc đã vượt qua.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
