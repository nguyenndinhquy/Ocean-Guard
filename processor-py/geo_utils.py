"""Shared geospatial and timestamp helpers for the processor pipeline."""

from __future__ import annotations

from datetime import datetime
from math import asin, atan2, cos, degrees, radians, sin, sqrt
from typing import Any


def as_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def parse_ts(value: Any) -> datetime | None:
    """Parse AIS timestamp ('...Z' from simulator or '...' from seed) → naive datetime."""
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


def valid_lat_lon(lat: float | None, lon: float | None) -> bool:
    return (
        lat is not None
        and lon is not None
        and -90.0 <= lat <= 90.0
        and -180.0 <= lon <= 180.0
    )


def haversine_nm(a: dict, b: dict) -> float:
    lat1 = as_float(a.get("lat"))
    lon1 = as_float(a.get("lon"))
    lat2 = as_float(b.get("lat"))
    lon2 = as_float(b.get("lon"))
    if not valid_lat_lon(lat1, lon1) or not valid_lat_lon(lat2, lon2):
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


def bearing_deg(a: dict, b: dict) -> float | None:
    lat1 = as_float(a.get("lat"))
    lon1 = as_float(a.get("lon"))
    lat2 = as_float(b.get("lat"))
    lon2 = as_float(b.get("lon"))
    if not valid_lat_lon(lat1, lon1) or not valid_lat_lon(lat2, lon2):
        return None

    phi1 = radians(lat1)
    phi2 = radians(lat2)
    d_lon = radians(lon2 - lon1)
    y = sin(d_lon) * cos(phi2)
    x = cos(phi1) * sin(phi2) - sin(phi1) * cos(phi2) * cos(d_lon)
    return (degrees(atan2(y, x)) + 360.0) % 360.0


def project_position(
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