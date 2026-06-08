"""Fishing behavior inference for AIS/VMS position histories.

The detector returns an explainable probability-style signal. It does not
claim legal certainty that a vessel is fishing.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from math import asin, cos, radians, sin, sqrt
from typing import Any


WINDOW_MINUTES = 15
MIN_POINTS_FOR_BEHAVIOR = 3

ACTIVITY_LABEL_VI = {
    "moving": "Đang di chuyển",
    "suspected_fishing": "Nghi khai thác",
    "stopped": "Dừng/neo",
    "unknown": "Không rõ",
}


def _as_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _as_datetime(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value.replace(tzinfo=None)
    if not isinstance(value, str):
        return None
    for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    return None


def _haversine_nm(a: dict, b: dict) -> float:
    lat1 = _as_float(a.get("lat"))
    lon1 = _as_float(a.get("lon"))
    lat2 = _as_float(b.get("lat"))
    lon2 = _as_float(b.get("lon"))
    if None in (lat1, lon1, lat2, lon2):
        return 0.0

    r_km = 6371.0
    d_lat = radians(lat2 - lat1)
    d_lon = radians(lon2 - lon1)
    s = (
        sin(d_lat / 2) ** 2
        + cos(radians(lat1)) * cos(radians(lat2)) * sin(d_lon / 2) ** 2
    )
    km = 2 * r_km * asin(sqrt(s))
    return km / 1.852


def _course_delta(a: Any, b: Any) -> float | None:
    ca = _as_float(a)
    cb = _as_float(b)
    if ca is None or cb is None:
        return None
    delta = abs((cb - ca + 180.0) % 360.0 - 180.0)
    return delta


def _window(history: list[dict], minutes: int) -> list[dict]:
    timed: list[dict] = []
    for row in history:
        ts = _as_datetime(row.get("timestamp"))
        lat = _as_float(row.get("lat"))
        lon = _as_float(row.get("lon"))
        if ts is None or lat is None or lon is None:
            continue
        if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
            continue
        timed.append({**row, "_ts": ts})

    timed.sort(key=lambda r: r["_ts"])
    if not timed:
        return []

    cutoff = timed[-1]["_ts"] - timedelta(minutes=minutes)
    return [r for r in timed if r["_ts"] >= cutoff]


def analyze_fishing_behavior(
    history: list[dict],
    window_minutes: int = WINDOW_MINUTES,
) -> dict:
    """Infer vessel activity from recent movement.

    Args:
        history: Recent records for one MMSI. Each record should include
            timestamp, lat, lon, speed, and optionally course/h3_index/nav_status.
        window_minutes: Event-time window used for the decision.

    Returns:
        Dict with activity_state, Vietnamese label, fishing score, confidence,
        and a short reason suitable for dashboard/tooltips.
    """
    rows = _window(history, window_minutes)
    if len(rows) < MIN_POINTS_FOR_BEHAVIOR:
        return {
            "activity_state": "unknown",
            "activity_label_vi": ACTIVITY_LABEL_VI["unknown"],
            "fishing_score": 0.0,
            "activity_confidence": 0.25 if rows else 0.0,
            "activity_reason": "Không đủ dữ liệu trong cửa sổ 15 phút",
        }

    speeds = [_as_float(r.get("speed")) for r in rows]
    speeds = [s for s in speeds if s is not None]
    avg_speed = sum(speeds) / len(speeds) if speeds else 0.0
    speed_std = (
        (sum((s - avg_speed) ** 2 for s in speeds) / len(speeds)) ** 0.5
        if len(speeds) > 1
        else 0.0
    )

    segments = [_haversine_nm(a, b) for a, b in zip(rows, rows[1:])]
    path_nm = sum(segments)
    straight_nm = _haversine_nm(rows[0], rows[-1])
    sinuosity = path_nm / max(straight_nm, 0.05)

    turns = [
        d
        for d in (
            _course_delta(a.get("course"), b.get("course"))
            for a, b in zip(rows, rows[1:])
        )
        if d is not None
    ]
    avg_turn = sum(turns) / len(turns) if turns else 0.0
    total_turn = sum(turns)

    h3_cells = [str(r.get("h3_index")) for r in rows if r.get("h3_index")]
    h3_revisit_count = len(h3_cells) - len(set(h3_cells)) if h3_cells else 0
    loop_like = path_nm >= 0.4 and straight_nm <= 0.35 and sinuosity >= 1.8

    if avg_speed < 0.5 and straight_nm < 0.15 and path_nm < 0.4:
        return {
            "activity_state": "stopped",
            "activity_label_vi": ACTIVITY_LABEL_VI["stopped"],
            "fishing_score": 0.05,
            "activity_confidence": 0.8,
            "activity_reason": "Tốc độ rất thấp và gần như không dịch chuyển",
        }

    fishing_score = 0.0
    reasons: list[str] = []
    if 0.5 <= avg_speed <= 6.0:
        fishing_score += 0.25
        reasons.append("tốc độ thấp/vừa")
    if avg_turn >= 25.0 or total_turn >= 120.0:
        fishing_score += 0.25
        reasons.append("đổi hướng nhiều")
    if sinuosity >= 1.8:
        fishing_score += 0.2
        reasons.append("đường đi vòng/zigzag")
    if h3_revisit_count >= 2:
        fishing_score += 0.15
        reasons.append("lặp lại trong cụm H3")
    if loop_like:
        fishing_score += 0.2
        reasons.append("có dấu hiệu quay vòng")
    if speed_std >= 1.5 and avg_speed <= 6.0:
        fishing_score += 0.05

    fishing_score = min(fishing_score, 1.0)
    confidence = min(0.35 + 0.12 * len(rows), 0.9)

    if fishing_score >= 0.55:
        return {
            "activity_state": "suspected_fishing",
            "activity_label_vi": ACTIVITY_LABEL_VI["suspected_fishing"],
            "fishing_score": round(fishing_score, 3),
            "activity_confidence": round(confidence, 3),
            "activity_reason": " + ".join(reasons) or "mẫu di chuyển nghi khai thác",
        }

    if avg_speed >= 5.0 and avg_turn < 20.0 and sinuosity < 1.6:
        return {
            "activity_state": "moving",
            "activity_label_vi": ACTIVITY_LABEL_VI["moving"],
            "fishing_score": round(min(fishing_score, 0.35), 3),
            "activity_confidence": round(confidence, 3),
            "activity_reason": "Tốc độ cao hơn và hướng đi ổn định",
        }

    return {
        "activity_state": "unknown",
        "activity_label_vi": ACTIVITY_LABEL_VI["unknown"],
        "fishing_score": round(fishing_score, 3),
        "activity_confidence": round(max(confidence - 0.15, 0.25), 3),
        "activity_reason": "Mẫu di chuyển chưa đủ rõ để kết luận",
    }
