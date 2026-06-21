"""Trusted location estimation for AIS/VMS records.

This module detects suspicious AIS movement and returns the best available
position estimate with a confidence score. It cannot prove the real-world
location of a spoofed vessel without external sensors.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from geo_utils import (
    as_float,
    bearing_deg,
    haversine_nm,
    parse_ts,
    project_position,
    valid_lat_lon,
)


MAX_REASONABLE_SPEED_KN = 45.0
MAX_SHORT_GAP_MINUTES = 15.0

POSITION_QUALITY_LABEL_VI = {
    "good": "Tốt",
    "suspicious": "Đáng ngờ",
    "unreliable": "Không tin cậy",
}


def _latest_previous(current_ts: datetime | None, history: list[dict]) -> dict | None:
    candidates: list[tuple[datetime, dict]] = []
    for row in history:
        ts = parse_ts(row.get("timestamp"))
        lat = as_float(row.get("lat"))
        lon = as_float(row.get("lon"))
        if ts is None or not valid_lat_lon(lat, lon):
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
    lat = as_float(current.get("lat"))
    lon = as_float(current.get("lon"))
    ts = parse_ts(current.get("timestamp"))
    prev = _latest_previous(ts, history)

    if not valid_lat_lon(lat, lon):
        if prev is not None and ts is not None:
            prev_ts = parse_ts(prev.get("timestamp"))
            prev_lat = as_float(prev.get("lat"))
            prev_lon = as_float(prev.get("lon"))
            speed = as_float(prev.get("speed"))
            course = as_float(prev.get("course"))
            if (
                prev_ts is not None
                and prev_lat is not None
                and prev_lon is not None
                and speed is not None
                and course is not None
            ):
                est_lat, est_lon = project_position(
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

    prev_ts = parse_ts(prev.get("timestamp"))
    if prev_ts is None:
        gap_seconds = 0.0
    else:
        gap_seconds = max((ts - prev_ts).total_seconds(), 0.0)
    gap_hours = max(gap_seconds / 3600.0, 1.0 / 3600.0)
    implied_speed = haversine_nm(prev, current) / gap_hours

    reported_speed = as_float(current.get("speed")) or 0.0
    course = as_float(prev.get("course"))
    if course is None:
        course = bearing_deg(prev, current)

    if implied_speed > MAX_REASONABLE_SPEED_KN:
        if course is not None and prev_ts is not None:
            p_lat = as_float(prev.get("lat"))
            p_lon = as_float(prev.get("lon"))
            p_speed = as_float(prev.get("speed")) or min(reported_speed, 12.0)
            est_lat, est_lon = project_position(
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

    prev_lat = as_float(prev.get("lat"))
    prev_lon = as_float(prev.get("lon"))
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
