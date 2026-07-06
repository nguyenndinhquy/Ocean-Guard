#!/usr/bin/env python3
"""seed_history.py — Generate historical seed data for Ocean Guard demo.

Fills the gap from MAX(raw_vms.timestamp) to now with realistic vessel
movement and full analytics columns. Writes directly to DuckDB (no processor
needed). Seed rows are flagged with is_seeded=TRUE so real vs seed data
can be distinguished on the backend while the dashboard shows both seamlessly.

Usage:
    python scripts/seed_history.py [--vessels 500] [--tick-secs 30]
    python scripts/seed_history.py --vessels 200 --tick-secs 60 --from 2026-06-04T00:00:00
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import duckdb
import h3
import polars as pl

# ── Path setup ────────────────────────────────────────────────────────────────
_SCRIPT_DIR   = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.dirname(_SCRIPT_DIR)
sys.path.insert(0, os.path.join(_PROJECT_ROOT, "processor-py"))

import config as proc_config
from storage import DuckDBWriter

# Coarse res-7 water mask — dùng cho nearest-water search nhanh khi snap.
WATER7_JSON = os.path.join(_PROJECT_ROOT, "data", "seeds", "vietnam_water_h3_res7.json")

# ── Violator MMSIs (matches sim-rust/src/config.rs) ─────────────────────────
VIOLATOR_RESTRICTED_MMSI  = 574_000_099   # V1: fishing in restricted zone → is_violation
VIOLATOR_OUTSIDE_EEZ_MMSI = 574_000_098   # V2: outside EEZ → is_outside_zone
VIOLATOR_AIS_GAP_MMSI     = 574_000_097   # V3: position jumps → position_quality=unreliable

_VIOLATOR_MMSIS = frozenset({
    VIOLATOR_RESTRICTED_MMSI,
    VIOLATOR_OUTSIDE_EEZ_MMSI,
    VIOLATOR_AIS_GAP_MMSI,
})

# ── Geography — 19 grounds spread evenly from Quảng Ninh (21°N) → Phú Quốc (8.8°N) ──
FISHING_GROUNDS: list[tuple[float, float]] = [
    # Vịnh Bắc Bộ
    (21.0, 108.2),   # Quảng Ninh — bắc vịnh
    (20.5, 107.5),   # Hải Phòng — trung vịnh
    (20.0, 108.5),   # trung tâm Vịnh Bắc Bộ
    # Bắc Trung Bộ
    (19.5, 107.8),   # Thanh Hóa
    (18.5, 107.5),   # Nghệ An
    (17.8, 107.8),   # Hà Tĩnh / Quảng Bình
    # Trung Trung Bộ
    (17.0, 108.2),   # Quảng Trị
    (16.2, 108.8),   # Đà Nẵng / Hội An
    (15.5, 109.2),   # Quảng Ngãi
    # Nam Trung Bộ
    (14.5, 109.5),   # Bình Định / Quy Nhơn
    (13.5, 109.5),   # Phú Yên
    (12.5, 109.8),   # Khánh Hòa / Nha Trang
    (11.8, 109.5),   # Ninh Thuận
    # Đông Nam Bộ
    (11.0, 109.0),   # Bình Thuận
    (10.5, 108.5),   # Bà Rịa – Vũng Tàu gần bờ
    (10.0, 107.5),   # Vũng Tàu xa bờ
    # Vịnh Thái Lan / Tây Nam
    (9.5,  106.0),   # Cà Mau
    (9.0,  104.8),   # Kiên Giang / Nam Du
    (8.8,  104.0),   # Phú Quốc
    # ── Ngư trường ngoài khơi (EEZ) — tản tàu ra xa bờ, lấp vùng đặc quyền kinh tế.
    # Tất cả điểm đã verify nằm trong water mask (≤112.88°E) và NGOÀI vùng cấm
    # (Vịnh Bắc Bộ / Hoàng Sa / Trường Sa) để không tạo violator giả.
    (18.0, 107.5),   # ngoài khơi Hà Tĩnh — cửa Vịnh Bắc Bộ
    (17.0, 109.0),   # ngoài khơi Quảng Trị
    (15.0, 110.8),   # ngoài khơi Quảng Ngãi (tây-nam Hoàng Sa)
    (14.0, 111.5),   # ngoài khơi Bình Định
    (13.0, 111.8),   # ngoài khơi Phú Yên
    (12.8, 112.0),   # xa khơi Khánh Hòa (ngoài Trường Sa)
    (11.5, 110.5),   # ngoài khơi Ninh Thuận
    (10.5, 109.8),   # ngoài khơi Bình Thuận
    (9.8,  108.8),   # ngoài khơi Vũng Tàu xa
    (8.8,  107.0),   # ngoài khơi Côn Đảo
]

# V1: circles this point inside restricted zone (Vịnh Bắc Bộ)
RESTRICTED_CENTER = (20.8, 110.0)

# V2: circles this point outside Vietnam water mask (lon > 115°E)
OUTSIDE_EEZ_POS = (15.5, 117.0)

# ── Simulation parameters ─────────────────────────────────────────────────────
DEFAULT_TICK_SECS = 30       # 30s per tick → 120 ticks/hour
DEFAULT_VESSELS   = 500
AIS_GAP_EVERY_N   = 20       # V3 jumps every N ticks
AIS_JUMP_OFFSETS  = [(3.2, 2.5), (-2.8, 3.0), (2.5, -2.8), (-3.0, -2.5)]
BATCH_ROWS        = 5_000    # flush to DuckDB every N rows
FALLBACK_HOURS    = 6        # seed this many hours back if DB is empty

# Speed constants
TRANSIT_SPEED_MIN = 8.0      # knots
TRANSIT_SPEED_MAX = 12.0
FISHING_SPEED_MIN = 1.5
FISHING_SPEED_MAX = 4.0
FISHING_TICKS_MIN = 60       # ticks to stay fishing
FISHING_TICKS_MAX = 200
TRANSIT_TICKS_MIN = 40
TRANSIT_TICKS_MAX = 120
ARRIVE_DIST_NM    = 0.5      # distance threshold to switch transit→fishing

# Analytics thresholds (mirrors location.py)
MAX_REASONABLE_SPEED_KN = 45.0
MAX_SHORT_GAP_MINUTES   = 15.0

# ── Vietnamese labels (mirrors behavior.py / location.py) ────────────────────
_ACTIVITY_LABEL_VI = {
    "moving":            "Đang di chuyển",
    "suspected_fishing": "Nghi khai thác",
    "stopped":           "Dừng/neo",
    "unknown":           "Không rõ",
}
_POSITION_QUALITY_LABEL_VI = {
    "good":       "Tốt",
    "suspicious": "Đáng ngờ",
    "unreliable": "Không tin cậy",
}
_RISK_LABEL_VI = {
    "normal":   "Bình thường",
    "watch":    "Theo dõi",
    "warning":  "Cảnh báo",
    "critical": "Khẩn cấp",
}
_ZONE_LABEL_VI = {
    "safe":               "Bình thường",
    "near_restricted":    "Gần vùng cấm",
    "restricted":         "Trong vùng cấm",
    "outside_monitoring": "Ngoài vùng giám sát",
}


# ── Vessel state ─────────────────────────────────────────────────────────────
@dataclass
class VesselState:
    mmsi: int
    lat: float
    lon: float
    speed: float           # knots
    course: float          # degrees 0–360
    nav_status: int        # 0=underway, 7=fishing, 1=anchored
    trip_id: str
    phase: str             # "transit" | "fishing" | "stopped"
    phase_ticks: int       # ticks remaining in current phase
    target_lat: float
    target_lon: float
    prev_lat: float | None = None
    prev_lon: float | None = None
    prev_ts: datetime | None = None
    tick_count: int = 0
    loop_angle: float = 0.0   # violator circle angle (radians)


# ── Math helpers ──────────────────────────────────────────────────────────────
def _haversine_nm(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r_km = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    s = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2))
        * math.sin(d_lon / 2) ** 2
    )
    return 2.0 * r_km * math.asin(math.sqrt(max(s, 0.0))) / 1.852


def _bearing(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_lon = math.radians(lon2 - lon1)
    y = math.sin(d_lon) * math.cos(phi2)
    x = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(d_lon)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def _advance(lat: float, lon: float, speed_kn: float, course_deg: float, secs: float) -> tuple[float, float]:
    dist_km = speed_kn * 1.852 * secs / 3600.0
    ang = dist_km / 6371.0
    bearing = math.radians(course_deg)
    lat1, lon1 = math.radians(lat), math.radians(lon)
    lat2 = math.asin(
        math.sin(lat1) * math.cos(ang)
        + math.cos(lat1) * math.sin(ang) * math.cos(bearing)
    )
    lon2 = lon1 + math.atan2(
        math.sin(bearing) * math.sin(ang) * math.cos(lat1),
        math.cos(ang) - math.sin(lat1) * math.sin(lat2),
    )
    return math.degrees(lat2), ((math.degrees(lon2) + 540.0) % 360.0) - 180.0


def _clamp(lat: float, lon: float) -> tuple[float, float]:
    return max(-89.9, min(89.9, lat)), max(-179.9, min(179.9, lon))


# ── Fishing-ground selection ───────────────────────────────────────────────────
def _pick_regional_ground(
    lat: float, lon: float, rng: random.Random
) -> tuple[float, float]:
    """Chọn ngư trường trong số vài cái GẦN NHẤT theo khoảng cách.

    Tránh việc chọn ngẫu nhiên 1 trong 19 ngư trường khắp cả nước — vốn tạo ra
    đường transit thẳng cắt ngang đất liền (mirror pick_regional_ground_idx của
    sim-rust: giữ tàu di chuyển cùng phía bờ).
    """
    ranked = sorted(FISHING_GROUNDS, key=lambda g: _haversine_nm(lat, lon, g[0], g[1]))
    return rng.choice(ranked[:5])


# ── Water snapping (mirror sim-rust water_mask.snap_to_nearest_water) ───────────
_SNAP_COARSE_RES   = 7    # res của vietnam_water_h3_res7.json (tìm nước gần nhanh)
_SNAP_COARSE_MAX_K = 90   # ~215 km bán kính tìm ở res-7
_SNAP_REFINE_MAX_K = 4    # nudge nhỏ ở res-9 từ tâm water thô


def _load_water7(water9: set[str] | None = None) -> set[str]:
    """Nạp water mask res-7 (thô) cho nearest-water search nhanh.

    Nếu file res-7 thiếu/rỗng, suy ra mask thô từ res-9 WATER_CELLS bằng
    cell_to_parent → snap-to-water vẫn hoạt động mà không cần seed phụ.
    """
    try:
        with open(WATER7_JSON, encoding="utf-8") as f:
            data = json.load(f)
        cells = set(data.get("all_cells", []))
        if cells:
            return cells
    except Exception:
        pass
    # Fallback: coarsen res-9 water cells lên res-7.
    if water9:
        coarse: set[str] = set()
        for cell in water9:
            try:
                coarse.add(h3.cell_to_parent(cell, _SNAP_COARSE_RES))
            except Exception:
                continue
        return coarse
    return set()


def _ring(cell: str, k: int) -> list[str]:
    """grid_ring an toàn (rơi về grid_disk nếu gặp pentagon distortion)."""
    try:
        return list(h3.grid_ring(cell, k))
    except Exception:
        try:
            return list(h3.grid_disk(cell, k))
        except Exception:
            return []


def _snap_to_water(
    lat: float, lon: float, water9: set[str], water7: set[str], res9: int
) -> tuple[float, float]:
    """Trả về (lat, lon) đã snap về water cell gần nhất.

    Mirror water_mask.snap_to_nearest_water của sim-rust, nhưng tìm ở res-7 trước
    (rẻ) rồi refine về tâm water res-9 để analytics in_water chính xác. Giữ nguyên
    toạ độ gốc nếu không tìm thấy nước.
    """
    try:
        if h3.latlng_to_cell(lat, lon, res9) in water9:
            return lat, lon                      # đã ở trên biển → fast path
    except Exception:
        return lat, lon

    if not water7:
        return lat, lon

    # 1) Tìm thô ở res-7
    try:
        origin7 = h3.latlng_to_cell(lat, lon, _SNAP_COARSE_RES)
    except Exception:
        return lat, lon
    target7 = origin7 if origin7 in water7 else None
    if target7 is None:
        for k in range(1, _SNAP_COARSE_MAX_K + 1):
            hit = next((c for c in _ring(origin7, k) if c in water7), None)
            if hit is not None:
                target7 = hit
                break
    if target7 is None:
        return lat, lon

    clat, clon = h3.cell_to_latlng(target7)

    # 2) Refine về tâm water res-9 (đảm bảo in_water=True cho analytics)
    try:
        origin9 = h3.latlng_to_cell(clat, clon, res9)
        if origin9 in water9:
            return clat, clon
        for k in range(1, _SNAP_REFINE_MAX_K + 1):
            hit = next((c for c in _ring(origin9, k) if c in water9), None)
            if hit is not None:
                return h3.cell_to_latlng(hit)
    except Exception:
        pass
    return clat, clon


# ── near_restricted builder ───────────────────────────────────────────────────
def _build_near_restricted(restricted: set[str]) -> set[str]:
    near: set[str] = set()
    for cell in restricted:
        try:
            near.update(h3.grid_disk(cell, 1))
        except Exception:
            continue
    return near - restricted


# ── Analytics (inline, mirrors transformer.py / behavior.py / location.py) ──
def _compute_analytics(
    lat: float,
    lon: float,
    speed: float,
    nav_status: int,
    prev_lat: float | None,
    prev_lon: float | None,
    prev_ts: datetime | None,
    ts: datetime,
    restricted: set[str],
    water: set[str],
    near_restr: set[str],
    h3_res: int,
) -> dict[str, Any]:

    try:
        h3_idx = h3.latlng_to_cell(lat, lon, h3_res)
    except Exception:
        h3_idx = ""

    in_restricted = bool(h3_idx) and h3_idx in restricted
    in_water      = bool(h3_idx) and h3_idx in water
    in_near       = bool(h3_idx) and h3_idx in near_restr
    is_outside    = not in_water and not in_restricted

    # Activity state — simplified fishing detector based on nav_status + speed
    if nav_status == 7:
        activity, fscore, a_conf = "suspected_fishing", 0.78, 0.85
        a_reason = "nav_status=7 (đánh cá)"
    elif speed < 0.5:
        activity, fscore, a_conf = "stopped", 0.05, 0.90
        a_reason = "tốc độ rất thấp, gần như đứng yên"
    elif 0.5 <= speed <= 5.0:
        activity, fscore, a_conf = "suspected_fishing", 0.62, 0.72
        a_reason = "tốc độ thấp/vừa"
    elif speed >= 5.5:
        activity, fscore, a_conf = "moving", 0.08, 0.88
        a_reason = "tốc độ cao, hướng đi ổn định"
    else:
        activity, fscore, a_conf = "unknown", 0.20, 0.35
        a_reason = "mẫu di chuyển chưa đủ rõ để kết luận"

    is_fishing   = nav_status == 7 or activity == "suspected_fishing"
    is_violation = is_fishing and in_restricted

    # Position quality from implied speed vs previous point
    quality    = "good"
    loc_method = "smoothed"
    loc_conf   = 0.85
    loc_warn   = ""
    est_lat, est_lon = lat, lon

    if prev_lat is not None and prev_lon is not None and prev_ts is not None:
        gap_secs  = max((ts - prev_ts).total_seconds(), 0.0)
        gap_hours = max(gap_secs / 3600.0, 1.0 / 3600.0)
        dist_nm   = _haversine_nm(prev_lat, prev_lon, lat, lon)
        implied   = dist_nm / gap_hours

        if implied > MAX_REASONABLE_SPEED_KN:
            quality    = "unreliable"
            loc_method = "rejected_outlier"
            loc_conf   = 0.35
            loc_warn   = "AIS nhảy vị trí phi lý, dùng dự đoán từ điểm trước"
        elif gap_secs / 60.0 > MAX_SHORT_GAP_MINUTES:
            quality    = "suspicious"
            loc_method = "raw"
            loc_conf   = 0.45
            loc_warn   = "Tín hiệu bị gián đoạn lâu trước điểm hiện tại"
        else:
            est_lat = 0.7 * lat + 0.3 * prev_lat
            est_lon = 0.7 * lon + 0.3 * prev_lon
    else:
        loc_method = "raw"
        loc_conf   = 0.75

    # Zone status + risk
    if in_restricted:
        zone_status = "restricted"
        risk        = "critical"
        risk_reason = "Nghi khai thác trong vùng cấm" if is_fishing else "Tàu đã vào vùng cấm"
    elif is_outside:
        zone_status = "outside_monitoring"
        risk        = "warning"
        risk_reason = "Tàu ngoài vùng nước đang giám sát"
    elif in_near and is_fishing:
        zone_status = "near_restricted"
        risk        = "warning"
        risk_reason = "Nghi khai thác gần vùng cấm"
    elif in_near:
        zone_status = "near_restricted"
        risk        = "watch"
        risk_reason = "Tàu gần vùng cấm hoặc đang tiến gần vùng cấm"
    else:
        zone_status = "safe"
        risk        = "normal"
        risk_reason = "Không có tín hiệu rủi ro vùng biển"

    return {
        "h3_index":                  h3_idx,
        "is_violation":              is_violation,
        "is_outside_zone":           is_outside,
        "activity_state":            activity,
        "activity_label_vi":         _ACTIVITY_LABEL_VI[activity],
        "fishing_score":             round(fscore, 3),
        "activity_confidence":       round(a_conf, 3),
        "activity_reason":           a_reason,
        "estimated_lat":             est_lat,
        "estimated_lon":             est_lon,
        "location_confidence":       round(loc_conf, 3),
        "location_method":           loc_method,
        "position_quality":          quality,
        "position_quality_label_vi": _POSITION_QUALITY_LABEL_VI[quality],
        "location_warning":          loc_warn,
        "zone_status":               zone_status,
        "zone_status_label_vi":      _ZONE_LABEL_VI[zone_status],
        "risk_level":                risk,
        "risk_label_vi":             _RISK_LABEL_VI[risk],
        "risk_reason":               risk_reason,
    }


# ── Vessel tick functions ─────────────────────────────────────────────────────
def _tick_regular(
    state: VesselState,
    tick_secs: float,
    rng: random.Random,
) -> tuple[float, float, float, float, int]:
    """Returns (lat, lon, speed, course, nav_status). Mutates state for phase transitions."""
    state.tick_count += 1
    state.phase_ticks -= 1

    if state.phase == "transit":
        dist   = _haversine_nm(state.lat, state.lon, state.target_lat, state.target_lon)
        course = _bearing(state.lat, state.lon, state.target_lat, state.target_lon)
        speed  = rng.uniform(TRANSIT_SPEED_MIN, TRANSIT_SPEED_MAX)
        new_lat, new_lon = _advance(state.lat, state.lon, speed, course, tick_secs)

        if dist < ARRIVE_DIST_NM or state.phase_ticks <= 0:
            state.phase      = "fishing"
            state.phase_ticks = rng.randint(FISHING_TICKS_MIN, FISHING_TICKS_MAX)
            return new_lat, new_lon, speed, course, 7  # nav=fishing

        return new_lat, new_lon, speed, course, 0

    elif state.phase == "fishing":
        speed         = rng.uniform(FISHING_SPEED_MIN, FISHING_SPEED_MAX)
        state.course  = (state.course + rng.uniform(-30.0, 30.0)) % 360.0
        course        = state.course
        new_lat, new_lon = _advance(state.lat, state.lon, speed, course, tick_secs)

        if state.phase_ticks <= 0:
            gnd = _pick_regional_ground(new_lat, new_lon, rng)
            state.target_lat  = gnd[0]
            state.target_lon  = gnd[1]
            state.phase       = "transit"
            state.phase_ticks = rng.randint(TRANSIT_TICKS_MIN, TRANSIT_TICKS_MAX)
            course = _bearing(new_lat, new_lon, state.target_lat, state.target_lon)
            return new_lat, new_lon, speed, course, 0

        return new_lat, new_lon, speed, course, 7

    else:
        return state.lat, state.lon, 0.0, state.course, 1


def _tick_v1(state: VesselState) -> tuple[float, float, float, float, int]:
    """V1: circles restricted zone center, always fishing (nav=7)."""
    state.loop_angle = (state.loop_angle + 0.03) % (2.0 * math.pi)
    lat = RESTRICTED_CENTER[0] + 0.04 * math.sin(state.loop_angle)
    lon = RESTRICTED_CENTER[1] + 0.04 * math.cos(state.loop_angle)
    course = math.degrees(state.loop_angle + math.pi / 2.0) % 360.0
    return lat, lon, 2.5, course, 7


def _tick_v2(state: VesselState) -> tuple[float, float, float, float, int]:
    """V2: circles outside-EEZ position, always fishing (nav=7)."""
    state.loop_angle = (state.loop_angle + 0.04) % (2.0 * math.pi)
    lat = OUTSIDE_EEZ_POS[0] + 0.05 * math.sin(state.loop_angle)
    lon = OUTSIDE_EEZ_POS[1] + 0.05 * math.cos(state.loop_angle)
    course = math.degrees(state.loop_angle + math.pi / 2.0) % 360.0
    return lat, lon, 3.0, course, 7


def _tick_v3(
    state: VesselState,
    tick_secs: float,
    rng: random.Random,
) -> tuple[float, float, float, float, int]:
    """V3: normal movement but position jumps every AIS_GAP_EVERY_N ticks."""
    lat, lon, speed, course, nav = _tick_regular(state, tick_secs, rng)

    if state.tick_count > 0 and state.tick_count % AIS_GAP_EVERY_N == 0:
        idx = ((state.tick_count // AIS_GAP_EVERY_N) - 1) % len(AIS_JUMP_OFFSETS)
        dlat, dlon = AIS_JUMP_OFFSETS[idx]
        lat, lon = _clamp(lat + dlat, lon + dlon)

    return lat, lon, speed, course, nav


# ── DB helpers ────────────────────────────────────────────────────────────────
def _ensure_schema(db_path: str) -> None:
    """Ensure raw_vms exists with is_seeded column (calls storage.py's init_schema)."""
    writer = DuckDBWriter(db_path)
    del writer

    # ALTER TABLE ADD COLUMN does not backfill existing rows in DuckDB —
    # they get NULL instead of the DEFAULT value. Fix that here so that
    # real processor rows consistently show is_seeded=FALSE.
    try:
        conn = duckdb.connect(db_path)
        count = conn.execute(
            "SELECT COUNT(*) FROM raw_vms WHERE is_seeded IS NULL"
        ).fetchone()[0]
        if count:
            print(f"  Backfilling is_seeded=FALSE for {count:,} existing rows…")
            conn.execute("UPDATE raw_vms SET is_seeded = FALSE WHERE is_seeded IS NULL")
        conn.close()
    except Exception as exc:
        print(f"  Warning: could not backfill is_seeded — {exc}")


def _get_start_timestamp(db_path: str) -> datetime:
    """Return MAX(raw_vms.timestamp) or now - FALLBACK_HOURS if table is empty."""
    try:
        conn = duckdb.connect(db_path, read_only=True)
        row = conn.execute("SELECT MAX(timestamp) FROM raw_vms").fetchone()
        conn.close()
        if row and row[0] is not None:
            ts = row[0]
            return ts.replace(tzinfo=None) if hasattr(ts, "replace") else ts
    except Exception:
        pass
    # UTC-naive (không dùng giờ local) — khớp convention timestamp của raw_vms
    return datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=FALLBACK_HOURS)


def _load_mmsis(db_path: str, count: int) -> list[int]:
    """Load up to `count` MMSIs from vessels_registry; pad with synthetic MMSIs."""
    mmsis: list[int] = []
    try:
        conn = duckdb.connect(db_path, read_only=True)
        rows = conn.execute(
            "SELECT mmsi FROM vessels_registry ORDER BY mmsi LIMIT ?", [count + 10]
        ).fetchall()
        conn.close()
        mmsis = [int(r[0]) for r in rows if int(r[0]) not in _VIOLATOR_MMSIS]
    except Exception:
        pass

    # Pad with synthetic Vietnamese MMSIs if not enough in registry
    synthetic = 574_000_000
    while len(mmsis) < count:
        if synthetic not in _VIOLATOR_MMSIS and synthetic not in mmsis:
            mmsis.append(synthetic)
        synthetic += 1

    mmsis = mmsis[:count]

    # Always include 3 violators at the end
    for v in [VIOLATOR_RESTRICTED_MMSI, VIOLATOR_OUTSIDE_EEZ_MMSI, VIOLATOR_AIS_GAP_MMSI]:
        if v not in mmsis:
            mmsis.append(v)

    return mmsis


def _load_last_positions(db_path: str) -> dict[int, dict]:
    """Load most recent position per MMSI from raw_vms (for continuity)."""
    result: dict[int, dict] = {}
    try:
        conn = duckdb.connect(db_path, read_only=True)
        rows = conn.execute("""
            SELECT mmsi, lat, lon, speed, course, nav_status, timestamp, trip_id
            FROM (
                SELECT *,
                    ROW_NUMBER() OVER (PARTITION BY mmsi ORDER BY timestamp DESC) AS rn
                FROM raw_vms
            )
            WHERE rn = 1
        """).fetchall()
        conn.close()
        for r in rows:
            ts = r[6]
            if hasattr(ts, "replace"):
                ts = ts.replace(tzinfo=None)
            result[int(r[0])] = {
                "lat":        float(r[1]),
                "lon":        float(r[2]),
                "speed":      float(r[3] or 5.0),
                "course":     float(r[4] or 0.0),
                "nav_status": int(r[5] or 0),
                "timestamp":  ts,
                "trip_id":    str(r[7] or ""),
            }
    except Exception:
        pass
    return result


def _init_states(
    mmsis: list[int],
    last_positions: dict[int, dict],
    start_ts: datetime,
    rng: random.Random,
) -> list[VesselState]:
    states: list[VesselState] = []

    for mmsi in mmsis:
        lp = last_positions.get(mmsi)

        if lp:
            lat, lon    = lp["lat"], lp["lon"]
            speed       = lp["speed"]
            course      = lp["course"]
            nav         = lp["nav_status"]
            trip_id     = lp["trip_id"] or f"{mmsi}_{int(start_ts.timestamp())}"
            prev_ts     = lp["timestamp"]
            phase       = "fishing" if nav == 7 else "transit"
            phase_ticks = rng.randint(FISHING_TICKS_MIN, FISHING_TICKS_MAX) if phase == "fishing" \
                          else rng.randint(TRANSIT_TICKS_MIN, TRANSIT_TICKS_MAX)
        else:
            # Start at a fishing ground (guaranteed offshore) not at home port (coastal/land)
            gnd_start   = rng.choice(FISHING_GROUNDS)
            lat, lon    = gnd_start[0] + rng.uniform(-0.25, 0.25), gnd_start[1] + rng.uniform(-0.25, 0.25)
            speed       = rng.uniform(TRANSIT_SPEED_MIN, TRANSIT_SPEED_MAX)
            course      = rng.uniform(0.0, 360.0)
            nav         = 0
            trip_id     = f"{mmsi}_{int(start_ts.timestamp())}"
            prev_ts     = None
            phase       = "transit"
            phase_ticks = rng.randint(TRANSIT_TICKS_MIN, TRANSIT_TICKS_MAX)

        gnd = _pick_regional_ground(lat, lon, rng)

        # Violator overrides
        if mmsi == VIOLATOR_RESTRICTED_MMSI:
            lat         = RESTRICTED_CENTER[0] + rng.uniform(-0.03, 0.03)
            lon         = RESTRICTED_CENTER[1] + rng.uniform(-0.03, 0.03)
            phase       = "fishing"
            phase_ticks = 9_999_999
            nav         = 7
        elif mmsi == VIOLATOR_OUTSIDE_EEZ_MMSI:
            lat         = OUTSIDE_EEZ_POS[0] + rng.uniform(-0.02, 0.02)
            lon         = OUTSIDE_EEZ_POS[1] + rng.uniform(-0.02, 0.02)
            phase       = "fishing"
            phase_ticks = 9_999_999
            nav         = 7

        states.append(VesselState(
            mmsi        = mmsi,
            lat         = lat,
            lon         = lon,
            speed       = speed,
            course      = course,
            nav_status  = nav,
            trip_id     = trip_id,
            phase       = phase,
            phase_ticks = phase_ticks,
            target_lat  = gnd[0],
            target_lon  = gnd[1],
            prev_lat    = lat,
            prev_lon    = lon,
            prev_ts     = prev_ts,
            tick_count  = 0,
            loop_angle  = rng.uniform(0.0, 2.0 * math.pi),
        ))

    return states


def _write_batch(db_path: str, rows: list[dict], retries: int = 20) -> None:
    """Ghi 1 batch vào DuckDB, retry khi DB tạm bị tiến trình khác (vd dashboard)
    giữ khoá ghi. DuckDB chỉ cho 1 writer độc quyền nên contention là bình thường."""
    if not rows:
        return
    df = pl.DataFrame(rows, infer_schema_length=len(rows))
    cols = ", ".join(df.columns)
    for attempt in range(retries):
        try:
            conn = duckdb.connect(db_path)
            try:
                conn.register("_seed_batch", df)
                conn.execute(f"INSERT INTO raw_vms ({cols}) SELECT {cols} FROM _seed_batch")
                return
            finally:
                conn.close()
        except duckdb.IOException:
            if attempt == retries - 1:
                raise
            time.sleep(0.5 * (attempt + 1))   # backoff tuyến tính, tối đa ~10s/lần


# ── Main ──────────────────────────────────────────────────────────────────────
def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate historical seed data for Ocean Guard demo",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python scripts/seed_history.py                          # 500 vessels, 30s/tick
  python scripts/seed_history.py --vessels 200            # smaller fleet
  python scripts/seed_history.py --tick-secs 60           # coarser resolution
  python scripts/seed_history.py --from 2026-06-04T00:00  # custom start
        """,
    )
    parser.add_argument("--vessels",    type=int, default=DEFAULT_VESSELS,
                        help=f"Number of regular vessels (default: {DEFAULT_VESSELS})")
    parser.add_argument("--tick-secs",  type=int, default=DEFAULT_TICK_SECS,
                        help=f"Seconds between ticks (default: {DEFAULT_TICK_SECS})")
    parser.add_argument("--from",       dest="from_ts", default=None,
                        help="Override start timestamp (ISO format). Default: MAX(raw_vms.timestamp) or now-6h")
    parser.add_argument("--db",         default=None,
                        help="DuckDB path (default: from processor-py/config.py)")
    args = parser.parse_args()

    db_path    = args.db or proc_config.DB_PATH
    tick_secs  = max(1, args.tick_secs)
    n_vessels  = max(1, args.vessels)

    print("=" * 60)
    print("Ocean Guard — Seed History Generator")
    print("=" * 60)
    print(f"  DB path:   {db_path}")
    print(f"  Fleet:     {n_vessels} regular + 3 violators")
    print(f"  Tick:      {tick_secs}s/tick ({3600 // tick_secs} ticks/hour)")

    # ── 1. Ensure schema (creates tables + is_seeded column if needed) ────────
    _ensure_schema(db_path)

    # ── 2. Determine time range ───────────────────────────────────────────────
    if args.from_ts:
        start_ts = datetime.fromisoformat(args.from_ts.rstrip("Z"))
    else:
        start_ts = _get_start_timestamp(db_path)

    # UTC-naive: seed bằng giờ local (UTC+7) sẽ chạy TRƯỚC dữ liệu live 7 tiếng,
    # khiến dashboard (neo theo MAX(timestamp)) không bao giờ hiển thị tàu live.
    end_ts   = datetime.now(timezone.utc).replace(tzinfo=None)
    duration = end_ts - start_ts

    if duration.total_seconds() <= 0:
        print(f"\n  No gap to fill — DB is already current at {start_ts.isoformat()[:19]}")
        print("  Hint: use --from <timestamp> to seed a specific range")
        return

    total_ticks = int(duration.total_seconds() / tick_secs)
    total_rows  = total_ticks * (n_vessels + 3)

    print(f"  From:      {start_ts.isoformat()[:19]}")
    print(f"  To:        {end_ts.isoformat()[:19]}")
    print(f"  Duration:  {duration}")
    print(f"  Ticks:     {total_ticks:,}  →  ~{total_rows:,} rows")

    # ── 3. Load fleet MMSIs ──────────────────────────────────────────────────
    rng   = random.Random(42)
    mmsis = _load_mmsis(db_path, n_vessels)
    print(f"\n  Loading last positions from raw_vms…")
    last_pos = _load_last_positions(db_path)
    known    = sum(1 for m in mmsis if m in last_pos)
    print(f"  Known positions: {known}/{len(mmsis)} (rest start from offshore fishing grounds)")

    # ── 4. Load geo seeds ────────────────────────────────────────────────────
    restricted  = proc_config.RESTRICTED_ZONES
    water       = proc_config.WATER_CELLS
    water7      = _load_water7(water)
    h3_res      = proc_config.H3_RESOLUTION
    near_restr  = _build_near_restricted(restricted)
    print(f"  Restricted H3: {len(restricted):,} | Near-restricted: {len(near_restr):,} | "
          f"Water mask: {len(water):,} (res9) / {len(water7):,} (res7)")
    if not water7:
        print("  ⚠️  res-7 water mask trống — snap-to-water bị tắt (marker có thể lên cạn)")

    # ── 5. Init vessel states ─────────────────────────────────────────────────
    vessel_states = _init_states(mmsis, last_pos, start_ts, rng)
    vessel_rngs   = {s.mmsi: random.Random(s.mmsi) for s in vessel_states}

    # ── 6. Generate ticks ────────────────────────────────────────────────────
    print(f"\n  Generating… (batch size: {BATCH_ROWS:,} rows)")
    rows_buffer: list[dict] = []
    total_written = 0
    t0 = datetime.now()

    for tick_i in range(total_ticks):
        ts = start_ts + timedelta(seconds=tick_secs * tick_i)

        for state in vessel_states:
            vrng = vessel_rngs[state.mmsi]

            # Movement
            if state.mmsi == VIOLATOR_RESTRICTED_MMSI:
                lat, lon, speed, course, nav = _tick_v1(state)
            elif state.mmsi == VIOLATOR_OUTSIDE_EEZ_MMSI:
                lat, lon, speed, course, nav = _tick_v2(state)
            elif state.mmsi == VIOLATOR_AIS_GAP_MMSI:
                lat, lon, speed, course, nav = _tick_v3(state, tick_secs, vrng)
            else:
                lat, lon, speed, course, nav = _tick_regular(state, tick_secs, vrng)

            lat, lon = _clamp(lat, lon)

            # Snap tàu thường về biển (violator giữ nguyên vị trí kịch bản demo)
            if state.mmsi not in _VIOLATOR_MMSIS:
                lat, lon = _snap_to_water(lat, lon, water, water7, h3_res)

            # Analytics
            analytics = _compute_analytics(
                lat, lon, speed, nav,
                state.prev_lat, state.prev_lon, state.prev_ts,
                ts, restricted, water, near_restr, h3_res,
            )

            rows_buffer.append({
                "mmsi":       state.mmsi,
                "msg_type":   1,
                "timestamp":  ts,
                "lat":        round(lat,    6),
                "lon":        round(lon,    6),
                "speed":      round(speed,  2),
                "course":     round(course, 1),
                "heading":    int(course) % 360,
                "nav_status": nav,
                "trip_id":    state.trip_id,
                "is_seeded":  True,
                **analytics,
            })

            # Advance state for next tick
            state.lat      = lat
            state.lon      = lon
            state.speed    = speed
            state.course   = course
            state.nav_status = nav
            state.prev_lat = lat
            state.prev_lon = lon
            state.prev_ts  = ts

        # Batch flush
        if len(rows_buffer) >= BATCH_ROWS:
            _write_batch(db_path, rows_buffer)
            total_written += len(rows_buffer)
            rows_buffer.clear()
            elapsed = (datetime.now() - t0).total_seconds()
            pct     = 100.0 * tick_i / max(total_ticks, 1)
            rate    = total_written / max(elapsed, 0.001)
            print(f"  {pct:5.1f}%  {total_written:>9,} rows  {rate:,.0f} rows/s", end="\r")

    # Final flush
    if rows_buffer:
        _write_batch(db_path, rows_buffer)
        total_written += len(rows_buffer)

    elapsed = (datetime.now() - t0).total_seconds()
    rate    = total_written / max(elapsed, 0.001)

    print(f"\n\n{'=' * 60}")
    print(f"  Done: {total_written:,} rows in {elapsed:.1f}s ({rate:,.0f} rows/s)")
    print(f"  Violators seeded:")
    print(f"    V1 MMSI {VIOLATOR_RESTRICTED_MMSI}: restricted zone fishing (is_violation=True)")
    print(f"    V2 MMSI {VIOLATOR_OUTSIDE_EEZ_MMSI}: outside EEZ (is_outside_zone=True)")
    print(f"    V3 MMSI {VIOLATOR_AIS_GAP_MMSI}: AIS gap / position jump (position_quality=unreliable)")
    print(f"\n  Verify with:")
    print(f"    python -c \"import duckdb; c=duckdb.connect('{db_path}',read_only=True); print(c.execute('SELECT COUNT(*), SUM(is_seeded::INT) FROM raw_vms').fetchone())\"")
    print("=" * 60)


if __name__ == "__main__":
    main()
