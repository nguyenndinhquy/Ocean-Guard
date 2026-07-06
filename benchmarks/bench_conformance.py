"""
benchmarks/bench_conformance.py — Kiểm tra LOGIC CONFORMANCE (Fishing Detection).

Phương pháp:
  Sinh 120+ bản ghi synthetic với nhãn ground-truth đã biết, chạy qua
  VmsTransformer (logic nghiệp vụ thật), so sánh kết quả is_fishing / is_violation.

  *** QUAN TRỌNG: Đây là conformance test trên synthetic data, KHÔNG phải
      real-world accuracy. Benchmark GFW CNN ~90% dùng dữ liệu AIS thực
      nhiều năm — KHÔNG so sánh trực tiếp với kết quả của script này. ***

Business rule được kiểm tra:
  is_fishing   = (nav_status == 7) OR (activity_state == "suspected_fishing")
  is_violation = is_fishing AND h3_index IN RESTRICTED_ZONES

Test case groups:
  G1 (30): nav_status=7, in restricted  → GT: is_violation=True
  G2 (30): nav_status=7, NOT restricted → GT: is_violation=False (is_fishing=True)
  G3 (30): nav_status=1 Anchor, speed=0, in restricted → GT: is_violation=False
  G4 (30): nav_status=0 transit 12kn straight, in restricted → GT: is_violation=False
  G5 (10×5 seq): behavior fishing (zigzag 2kn) in restricted → GT: is_violation=True
  G6 (10×5 seq): behavior transit (12kn straight) in restricted → GT: is_violation=False

Transformer dùng mock restricted zones để test tự chứa (không cần seed file).

Chạy độc lập:
  python benchmarks/bench_conformance.py

Ghi ra:  benchmarks/results/conformance.csv
         benchmarks/results/conformance_detail.csv
"""
from __future__ import annotations

import csv
import sys
from datetime import datetime, timedelta

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except AttributeError:
    pass
from pathlib import Path

try:
    import h3
except ImportError:
    print("[LỖI] Cần cài h3: pip install h3")
    sys.exit(1)

# Thêm processor-py vào path để import transformer.
# Import tường minh benchmarks.config trước — import trần `config` bị resolve nhầm
# sang processor-py/config.py khi module này được import từ test trong processor-py/.
try:
    from benchmarks.config import PROJ_ROOT, RESULTS_DIR
except ImportError:
    from config import PROJ_ROOT, RESULTS_DIR  # chạy trực tiếp: python benchmarks/bench_conformance.py
sys.path.insert(0, str(PROJ_ROOT / "processor-py"))

try:
    from transformer import VmsTransformer
except ImportError as exc:
    print(f"[LỖI] Không import được VmsTransformer: {exc}")
    print("  Chạy từ thư mục gốc dự án: python benchmarks/bench_conformance.py")
    sys.exit(1)


# ─────────────────────────────────────────────────────────────────────────────
# Mock restricted + water zones (tự chứa, không cần seed file)
# ─────────────────────────────────────────────────────────────────────────────

H3_RES = 9

# Vùng cấm tổng hợp — Vịnh Bắc Bộ (khớp VIOLATOR_GROUND trong config.rs)
RESTR_LAT, RESTR_LON = 20.55, 109.15
# Vùng an toàn — ngư trường EEZ bình thường
SAFE_LAT, SAFE_LON = 10.5, 108.8

# LON_OFFSET phải khớp với _gen_group5_behavior_fishing()
_LON_OFFSET = 0.0009

# Tất cả H3 cells mà các records zigzag của G5 sẽ rơi vào
# (bước chẵn = RESTR_LON, bước lẻ = RESTR_LON+_LON_OFFSET) — cả hai đều restricted
_restr_cells_raw = {
    h3.latlng_to_cell(RESTR_LAT, RESTR_LON + (_LON_OFFSET if step % 2 == 0 else 0.0), H3_RES)
    for step in range(5)
}
_safe_cell = h3.latlng_to_cell(SAFE_LAT, SAFE_LON, H3_RES)
# Cũng thêm ô chính và các ô kề để covers G1/G3/G4 tại (RESTR_LAT, RESTR_LON)
_restr_cells_raw.add(h3.latlng_to_cell(RESTR_LAT, RESTR_LON, H3_RES))

MOCK_RESTRICTED: set[str] = _restr_cells_raw
MOCK_WATER: set[str]      = _restr_cells_raw | {_safe_cell}


# ─────────────────────────────────────────────────────────────────────────────
# Record factory
# ─────────────────────────────────────────────────────────────────────────────

_BASE_TIME = datetime.now(tz=None).replace(microsecond=0)  # local wall-clock (no tz)


def _rec(
    mmsi: int,
    lat: float,
    lon: float,
    speed: float,
    course: float,
    nav_status: int,
    offset_min: int = 0,
    msg_type: int = 18,
) -> dict:
    ts = _BASE_TIME - timedelta(minutes=12) + timedelta(minutes=offset_min)
    return {
        "msg_type": msg_type,
        "mmsi": mmsi,
        "timestamp": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "lat": lat,
        "lon": lon,
        "speed": speed,
        "course": course,
        "heading": int(course) % 360,
        "nav_status": nav_status,
    }


# ─────────────────────────────────────────────────────────────────────────────
# Test case generators
# ─────────────────────────────────────────────────────────────────────────────

def _gen_group1_nav7_restricted(n: int = 30) -> tuple[list[dict], list[dict]]:
    """G1: nav_status=7 trong vùng cấm → GT is_violation=True."""
    records, labels = [], []
    for i in range(n):
        records.append(_rec(910_001 + i, RESTR_LAT, RESTR_LON, speed=2.0,
                            course=45.0, nav_status=7))
        labels.append({"mmsi": 910_001 + i, "group": "G1_nav7_restricted",
                       "gt_is_fishing": True, "gt_is_violation": True})
    return records, labels


def _gen_group2_nav7_safe(n: int = 30) -> tuple[list[dict], list[dict]]:
    """G2: nav_status=7 NGOÀI vùng cấm → GT is_fishing=True, is_violation=False."""
    records, labels = [], []
    for i in range(n):
        records.append(_rec(920_001 + i, SAFE_LAT, SAFE_LON, speed=2.0,
                            course=45.0, nav_status=7))
        labels.append({"mmsi": 920_001 + i, "group": "G2_nav7_safe",
                       "gt_is_fishing": True, "gt_is_violation": False})
    return records, labels


def _gen_group3_anchor_restricted(n: int = 30) -> tuple[list[dict], list[dict]]:
    """G3: neo đậu (nav_status=1, speed=0) trong vùng cấm → GT is_violation=False."""
    records, labels = [], []
    for i in range(n):
        records.append(_rec(930_001 + i, RESTR_LAT, RESTR_LON, speed=0.0,
                            course=0.0, nav_status=1))
        labels.append({"mmsi": 930_001 + i, "group": "G3_anchor_restricted",
                       "gt_is_fishing": False, "gt_is_violation": False})
    return records, labels


def _gen_group4_transit_restricted(n: int = 30) -> tuple[list[dict], list[dict]]:
    """G4: transit tốc độ cao (nav_status=0, 12kn) trong vùng cấm → GT is_violation=False."""
    records, labels = [], []
    for i in range(n):
        records.append(_rec(940_001 + i, RESTR_LAT, RESTR_LON, speed=12.0,
                            course=90.0, nav_status=0))
        labels.append({"mmsi": 940_001 + i, "group": "G4_transit_restricted",
                       "gt_is_fishing": False, "gt_is_violation": False})
    return records, labels


def _gen_group5_behavior_fishing(n_vessels: int = 10) -> tuple[list[dict], list[dict]]:
    """
    G5: hành vi khai thác rõ ràng (zigzag 2kn) trong vùng cấm → GT is_violation=True.

    5 records/tàu tại cùng H3 cell → h3_revisit ≥ 2, avg_turn=180°, score ≥ 0.70.
    Chỉ record cuối (offset=12) được kiểm tra kết quả.
    """
    LON_OFFSET = _LON_OFFSET  # phải khớp với _restr_cells_raw ở trên
    records, labels = [], []
    for i in range(n_vessels):
        mmsi = 950_001 + i
        for step in range(5):
            course = 90.0 if step % 2 == 0 else 270.0
            lon_jitter = LON_OFFSET if step % 2 == 0 else 0.0
            records.append(_rec(mmsi, RESTR_LAT, RESTR_LON + lon_jitter,
                                speed=2.0, course=course, nav_status=0,
                                offset_min=step * 3))
        labels.append({"mmsi": mmsi, "group": "G5_behavior_fish_restricted",
                       "gt_is_fishing": True, "gt_is_violation": True})
    return records, labels


def _gen_group6_behavior_transit(n_vessels: int = 10) -> tuple[list[dict], list[dict]]:
    """
    G6: hành vi transit thẳng (12kn) trong vùng cấm → GT is_violation=False.

    5 records/tàu, tốc độ cao + hướng cố định → behavior="moving" → is_fishing=False.
    Chỉ record cuối (offset=12) được kiểm tra.
    """
    records, labels = [], []
    for i in range(n_vessels):
        mmsi = 960_001 + i
        for step in range(5):
            records.append(_rec(mmsi, RESTR_LAT, RESTR_LON + step * 0.01,
                                speed=12.0, course=90.0, nav_status=0,
                                offset_min=step * 3))
        labels.append({"mmsi": mmsi, "group": "G6_behavior_transit_restricted",
                       "gt_is_fishing": False, "gt_is_violation": False})
    return records, labels


# ─────────────────────────────────────────────────────────────────────────────
# Confusion matrix helper
# ─────────────────────────────────────────────────────────────────────────────

def _confusion(
    gt_list: list[bool],
    pred_list: list[bool],
) -> dict[str, int]:
    tp = fp = tn = fn = 0
    for gt, pred in zip(gt_list, pred_list):
        if gt and pred:
            tp += 1
        elif gt and not pred:
            fn += 1
        elif not gt and pred:
            fp += 1
        else:
            tn += 1
    return {"TP": tp, "FP": fp, "TN": tn, "FN": fn}


# ─────────────────────────────────────────────────────────────────────────────
# Main benchmark
# ─────────────────────────────────────────────────────────────────────────────

def run_conformance(verbose: bool = True) -> dict:
    """
    Chạy conformance test, trả dict kết quả.
    Ghi CSV vào benchmarks/results/conformance*.csv.
    """
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    # Thu thập tất cả test cases
    all_records: list[dict] = []
    all_labels: list[dict] = []

    for gen in [
        _gen_group1_nav7_restricted,
        _gen_group2_nav7_safe,
        _gen_group3_anchor_restricted,
        _gen_group4_transit_restricted,
        _gen_group5_behavior_fishing,
        _gen_group6_behavior_transit,
    ]:
        recs, labs = gen()  # type: ignore[call-arg]
        all_records.extend(recs)
        all_labels.extend(labs)

    if verbose:
        print(f"  Tổng {len(all_records)} records ({len(all_labels)} test cases)")
        print(f"  Restricted cells ({len(MOCK_RESTRICTED)}): {sorted(MOCK_RESTRICTED)} @ (~{RESTR_LAT}, {RESTR_LON})")
        print(f"  Safe cell:            {_safe_cell} @ ({SAFE_LAT}, {SAFE_LON})")
        print(f"  Chạy qua VmsTransformer ...")

    # Transformer với mock zones
    transformer = VmsTransformer(
        restricted_zones=MOCK_RESTRICTED,
        water_cells=MOCK_WATER,
    )

    # Process tất cả records trong 1 batch (transformer duy trì history theo MMSI)
    result_df = transformer.process(all_records)

    if result_df is None or result_df.is_empty():
        print("  [LỖI] Transformer trả None — kiểm tra processor-py setup")
        return {}

    # Build lookup: mmsi → (is_fishing, is_violation, activity_state)
    result_rows = result_df.to_dicts()
    # Lấy record CUỐI CÙNG của mỗi MMSI (đại diện cho toàn bộ sequence)
    last_by_mmsi: dict[int, dict] = {}
    for row in result_rows:
        mmsi = int(row["mmsi"])
        last_by_mmsi[mmsi] = row

    # Đối chiếu với labels
    detail_rows: list[dict] = []
    gt_violation = []
    pred_violation = []
    gt_fishing = []
    pred_fishing = []
    mismatch_count = 0

    for label in all_labels:
        mmsi = label["mmsi"]
        row = last_by_mmsi.get(mmsi)

        if row is None:
            # Record bị drop bởi validator (bình thường nếu msg_type không hợp lệ)
            continue

        pred_is_violation = bool(row.get("is_violation", False))
        pred_nav_status = row.get("nav_status")
        pred_activity = row.get("activity_state", "unknown")
        # is_fishing = (nav_status==7) OR (suspected_fishing) — tái tính từ output
        pred_is_fishing = (pred_nav_status == 7) or (pred_activity == "suspected_fishing")

        gt_v = label["gt_is_violation"]
        gt_f = label["gt_is_fishing"]

        violation_match = pred_is_violation == gt_v
        fishing_match   = pred_is_fishing   == gt_f
        match = violation_match and fishing_match

        if not match:
            mismatch_count += 1

        gt_violation.append(gt_v)
        pred_violation.append(pred_is_violation)
        gt_fishing.append(gt_f)
        pred_fishing.append(pred_is_fishing)

        detail_rows.append({
            "mmsi": mmsi,
            "group": label["group"],
            "gt_is_fishing": gt_f,
            "pred_is_fishing": pred_is_fishing,
            "gt_is_violation": gt_v,
            "pred_is_violation": pred_is_violation,
            "activity_state": pred_activity,
            "match": match,
        })

    n = len(detail_rows)
    n_match = n - mismatch_count
    match_rate = n_match / n if n > 0 else 0.0

    cm_violation = _confusion(gt_violation, pred_violation)
    cm_fishing   = _confusion(gt_fishing,   pred_fishing)

    # Per-group match rate
    group_stats: dict[str, dict] = {}
    for d in detail_rows:
        g = d["group"]
        if g not in group_stats:
            group_stats[g] = {"total": 0, "match": 0}
        group_stats[g]["total"] += 1
        if d["match"]:
            group_stats[g]["match"] += 1

    result = {
        "n_total": n,
        "n_match": n_match,
        "match_rate_pct": round(match_rate * 100, 2),
        "confusion_violation_TP": cm_violation["TP"],
        "confusion_violation_FP": cm_violation["FP"],
        "confusion_violation_TN": cm_violation["TN"],
        "confusion_violation_FN": cm_violation["FN"],
        "confusion_fishing_TP": cm_fishing["TP"],
        "confusion_fishing_FP": cm_fishing["FP"],
        "confusion_fishing_TN": cm_fishing["TN"],
        "confusion_fishing_FN": cm_fishing["FN"],
    }

    if verbose:
        print(f"\n  *** GHI CHÚ: Đây là logic conformance trên synthetic data ***")
        print(f"  *** KHÔNG phải real-world accuracy. GFW CNN benchmark ~90% ***")
        print(f"  *** dùng AIS thực nhiều năm — không so sánh trực tiếp.     ***\n")
        print(f"  Kết quả tổng: {n_match}/{n} khớp = {match_rate*100:.1f}%")
        print(f"\n  Confusion Matrix — is_violation:")
        print(f"    TP={cm_violation['TP']}  FP={cm_violation['FP']}  "
              f"TN={cm_violation['TN']}  FN={cm_violation['FN']}")
        print(f"\n  Confusion Matrix — is_fishing:")
        print(f"    TP={cm_fishing['TP']}  FP={cm_fishing['FP']}  "
              f"TN={cm_fishing['TN']}  FN={cm_fishing['FN']}")
        print(f"\n  Per-group:")
        for g, s in group_stats.items():
            rate = s["match"] / s["total"] * 100
            print(f"    {g}: {s['match']}/{s['total']} ({rate:.0f}%)")

        if mismatch_count > 0:
            mismatches = [d for d in detail_rows if not d["match"]][:5]
            print(f"\n  Top mismatches (hiển thị tối đa 5/{mismatch_count}):")
            for m in mismatches:
                print(f"    MMSI={m['mmsi']} group={m['group']} "
                      f"gt_viol={m['gt_is_violation']} pred_viol={m['pred_is_violation']} "
                      f"activity={m['activity_state']}")

    # Lưu CSV chi tiết
    detail_path = RESULTS_DIR / "conformance_detail.csv"
    if detail_rows:
        with open(detail_path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=detail_rows[0].keys())
            w.writeheader()
            w.writerows(detail_rows)

    # Lưu summary CSV
    summary_path = RESULTS_DIR / "conformance.csv"
    with open(summary_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=result.keys())
        w.writeheader()
        w.writerow(result)

    if verbose:
        print(f"\n  Đã lưu: {detail_path}")
        print(f"  Đã lưu: {summary_path}")

    return result


if __name__ == "__main__":
    print("=" * 60)
    print("BENCHMARK 5: LOGIC CONFORMANCE (Fishing Detection)")
    print("=" * 60)
    result = run_conformance(verbose=True)
    if result:
        TARGET_MATCH_PCT = 95.0
        flag = "ĐẠT" if result["match_rate_pct"] >= TARGET_MATCH_PCT else "KHÔNG ĐẠT"
        print(f"\n  Mục tiêu ≥ {TARGET_MATCH_PCT}% match: {flag}")
