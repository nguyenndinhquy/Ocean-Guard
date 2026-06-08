"""Trusted location estimation for AIS/VMS records.

This module detects suspicious AIS movement and returns the best available
position estimate with a confidence score. It cannot prove the real-world
location of a spoofed vessel without external sensors.
"""

from __future__ import annotations

from datetime import datetime
from math import asin, atan2, cos, degrees, radians, sin, sqrt
from typing import Any


MAX_REASONABLE_SPEED_KN = 45.0
MAX_SHORT_GAP_MINUTES = 15.0

POSITION_QUALITY_LABEL_VI = {
    "good": "Tốt",
    "suspicious": "Đáng ngờ",
    "unreliable": "Không tin cậy",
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


def _valid_lat_lon(lat: float | None, lon: float | None) -> bool:
    return (
        lat is not None
        and lon is not None
        and -90.0 <= lat <= 90.0
        and -180.0 <= lon <= 180.0
    )


def _haversine_nm(a: dict, b: dict) -> float:
    lat1 = _as_float(a.get("lat"))
    lon1 = _as_float(a.get("lon"))
    lat2 = _as_float(b.get("lat"))
    lon2 = _as_float(b.get("lon"))
    if not _valid_lat_lon(lat1, lon1) or not _valid_lat_lon(lat2, lon2):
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


def _bearing_deg(a: dict, b: dict) -> float | None:
    lat1 = _as_float(a.get("lat"))
    lon1 = _as_float(a.get("lon"))
    lat2 = _as_float(b.get("lat"))
    lon2 = _as_float(b.get("lon"))
    if not _valid_lat_lon(lat1, lon1) or not _valid_lat_lon(lat2, lon2):
        return None

    phi1 = radians(lat1)
    phi2 = radians(lat2)
    d_lon = radians(lon2 - lon1)
    y = sin(d_lon) * cos(phi2)
    x = cos(phi1) * sin(phi2) - sin(phi1) * cos(phi2) * cos(d_lon)
    return (degrees(atan2(y, x)) + 360.0) % 360.0


def _project_position(
    lat: float,
    lon: float,
    speed_kn: float,
    course_deg: float,
    elapsed_seconds: float,
) -> tuple[float, float]:
    distance_nm = max(speed_kn, 0.0) * max(elapsed_seconds, 0.0) / 3600.0
    distance_km = distance_nm * 1.852
    radius_km = 6371.0
    bearing = radians(course_deg)
    lat1 = radians(lat)
    lon1 = radians(lon)
    ang_dist = distance_km / radius_km

    lat2 = asin(
        sin(lat1) * cos(ang_dist)
        + cos(lat1) * sin(ang_dist) * cos(bearing)
    )
    lon2 = lon1 + atan2(
        sin(bearing) * sin(ang_dist) * cos(lat1),
        cos(ang_dist) - sin(lat1) * sin(lat2),
    )
    return degrees(lat2), ((degrees(lon2) + 540.0) % 360.0) - 180.0


def _latest_previous(current_ts: datetime | None, history: list[dict]) -> dict | None:
    candidates: list[tuple[datetime, dict]] = []
    for row in history:
        ts = _as_datetime(row.get("timestamp"))
        lat = _as_float(row.get("lat"))
        lon = _as_float(row.get("lon"))
        if ts is None or not _valid_lat_lon(lat, lon):
            continue
        if current_ts is not None and ts >= current_ts:
            continue
        candidates.append((ts, row))
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0])
    return candidates[-1][1]


def estimate_trusted_location(current: dict, history: list[dict]) -> dict:
    """Return the best available location estimate for one AIS point.

    Args:
        current: Current position record.
        history: Earlier records for the same MMSI.

    Returns:
        Dict with estimated lat/lon, confidence, method, quality, Vietnamese
        quality label, and a warning string.
    """
    lat = _as_float(current.get("lat"))
    lon = _as_float(current.get("lon"))
    ts = _as_datetime(current.get("timestamp"))
    prev = _latest_previous(ts, history)

    if not _valid_lat_lon(lat, lon):
        if prev is not None and ts is not None:
            prev_ts = _as_datetime(prev.get("timestamp"))
            prev_lat = _as_float(prev.get("lat"))
            prev_lon = _as_float(prev.get("lon"))
            speed = _as_float(prev.get("speed"))
            course = _as_float(prev.get("course"))
            if (
                prev_ts is not None
                and prev_lat is not None
                and prev_lon is not None
                and speed is not None
                and course is not None
            ):
                est_lat, est_lon = _project_position(
                    prev_lat,
                    prev_lon,
                    speed,
                    course,
                    max((ts - prev_ts).total_seconds(), 0.0),
                )
                return {
                    "estimated_lat": est_lat,
                    "estimated_lon": est_lon,
                    "location_confidence": 0.3,
                    "location_method": "predicted",
                    "position_quality": "unreliable",
                    "position_quality_label_vi": POSITION_QUALITY_LABEL_VI["unreliable"],
                    "location_warning": "Tọa độ AIS không hợp lệ, dùng dự đoán từ điểm trước",
                }
        return {
            "estimated_lat": None,
            "estimated_lon": None,
            "location_confidence": 0.0,
            "location_method": "rejected_outlier",
            "position_quality": "unreliable",
            "position_quality_label_vi": POSITION_QUALITY_LABEL_VI["unreliable"],
            "location_warning": "Tọa độ AIS không hợp lệ",
        }

    if prev is None or ts is None:
        return {
            "estimated_lat": lat,
            "estimated_lon": lon,
            "location_confidence": 0.75,
            "location_method": "raw",
            "position_quality": "good",
            "position_quality_label_vi": POSITION_QUALITY_LABEL_VI["good"],
            "location_warning": "",
        }

    prev_ts = _as_datetime(prev.get("timestamp"))
    if prev_ts is None:
        gap_seconds = 0.0
    else:
        gap_seconds = max((ts - prev_ts).total_seconds(), 0.0)
    gap_hours = max(gap_seconds / 3600.0, 1.0 / 3600.0)
    implied_speed = _haversine_nm(prev, current) / gap_hours

    reported_speed = _as_float(current.get("speed")) or 0.0
    course = _as_float(prev.get("course"))
    if course is None:
        course = _bearing_deg(prev, current)

    if implied_speed > MAX_REASONABLE_SPEED_KN:
        if course is not None and prev_ts is not None:
            p_lat = _as_float(prev.get("lat"))
            p_lon = _as_float(prev.get("lon"))
            p_speed = _as_float(prev.get("speed")) or min(reported_speed, 12.0)
            est_lat, est_lon = _project_position(
                p_lat,
                p_lon,
                p_speed,
                course,
                gap_seconds,
            )
            return {
                "estimated_lat": est_lat,
                "estimated_lon": est_lon,
                "location_confidence": 0.35,
                "location_method": "rejected_outlier",
                "position_quality": "unreliable",
                "position_quality_label_vi": POSITION_QUALITY_LABEL_VI["unreliable"],
                "location_warning": "AIS nhảy vị trí phi lý, dùng dự đoán từ điểm trước",
            }
        return {
            "estimated_lat": lat,
            "estimated_lon": lon,
            "location_confidence": 0.25,
            "location_method": "raw",
            "position_quality": "unreliable",
            "position_quality_label_vi": POSITION_QUALITY_LABEL_VI["unreliable"],
            "location_warning": "AIS nhảy vị trí phi lý, không đủ dữ liệu để sửa",
        }

    if gap_seconds / 60.0 > MAX_SHORT_GAP_MINUTES:
        return {
            "estimated_lat": lat,
            "estimated_lon": lon,
            "location_confidence": 0.45,
            "location_method": "raw",
            "position_quality": "suspicious",
            "position_quality_label_vi": POSITION_QUALITY_LABEL_VI["suspicious"],
            "location_warning": "Tín hiệu bị gián đoạn lâu trước điểm hiện tại",
        }

    if reported_speed > MAX_REASONABLE_SPEED_KN:
        return {
            "estimated_lat": lat,
            "estimated_lon": lon,
            "location_confidence": 0.55,
            "location_method": "raw",
            "position_quality": "suspicious",
            "position_quality_label_vi": POSITION_QUALITY_LABEL_VI["suspicious"],
            "location_warning": "Tốc độ AIS báo cáo cao bất thường",
        }

    prev_lat = _as_float(prev.get("lat"))
    prev_lon = _as_float(prev.get("lon"))
    est_lat = lat if prev_lat is None else (0.7 * lat + 0.3 * prev_lat)
    est_lon = lon if prev_lon is None else (0.7 * lon + 0.3 * prev_lon)

    return {
        "estimated_lat": est_lat,
        "estimated_lon": est_lon,
        "location_confidence": 0.85,
        "location_method": "smoothed",
        "position_quality": "good",
        "position_quality_label_vi": POSITION_QUALITY_LABEL_VI["good"],
        "location_warning": "",
    }
