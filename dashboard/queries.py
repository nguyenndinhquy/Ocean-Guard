"""queries.py — Toàn bộ DuckDB queries cho Dashboard."""

import os
import time

import duckdb
import pandas as pd

import config

_MAX_RETRIES = 3
_RETRY_DELAY = 0.3


def _connect() -> duckdb.DuckDBPyConnection:
    return duckdb.connect(config.DB_PATH, read_only=True)


def load_latest_vessels() -> pd.DataFrame:
    """Vị trí mới nhất của mỗi tàu (ROW_NUMBER OVER mmsi), JOIN thêm vessels_registry."""
    if not os.path.exists(config.DB_PATH):
        return pd.DataFrame()
    for _ in range(_MAX_RETRIES):
        try:
            conn = _connect()
            df = conn.execute("""
                SELECT pos.mmsi, pos.lat, pos.lon, pos.speed, pos.timestamp,
                       pos.heading, pos.nav_status, pos.is_violation, pos.is_outside_zone,
                       pos.h3_index,
                       v.vessel_class, v.length_m, v.engine_power_kw,
                       v.tonnage_gt, v.active_hours, v.fishing_hours
                FROM (
                    SELECT *,
                        ROW_NUMBER() OVER (PARTITION BY mmsi ORDER BY timestamp DESC) AS rn
                    FROM raw_vms
                ) pos
                LEFT JOIN vessels_registry v ON pos.mmsi = v.mmsi
                WHERE pos.rn = 1
            """).fetchdf()
            conn.close()
            if "heading"         not in df.columns: df["heading"]         = 511
            if "nav_status"      not in df.columns: df["nav_status"]      = 0
            if "is_violation"    not in df.columns: df["is_violation"]    = False
            if "is_outside_zone" not in df.columns: df["is_outside_zone"] = False
            if "h3_index"        not in df.columns: df["h3_index"]        = None
            for col in ("vessel_class", "length_m", "engine_power_kw",
                        "tonnage_gt", "active_hours", "fishing_hours"):
                if col not in df.columns:
                    df[col] = None
            df["is_fishing"] = df["nav_status"] == 7
            return df
        except Exception:
            time.sleep(_RETRY_DELAY)
    return pd.DataFrame()


def _resolve_status(row: dict) -> str:
    """Outside Zone > IUU Suspect > Fishing > Anchored > Underway."""
    if row.get("is_outside_zone"):                            return "Outside Zone"
    if row.get("is_violation"):                               return "IUU Suspect"
    if row.get("is_fishing") or row.get("nav_status") == 7:  return "Fishing"
    if row.get("nav_status") in (1, 5):                      return "Anchored"
    if float(row.get("speed") or 0) < 0.5:                   return "Anchored"
    return "Underway"


def load_fleet_summary(time_window_minutes: int) -> dict:
    """Aggregate per-MMSI fleet counts for the LIVE OVERVIEW sidebar section.

    Deduplicates to one row per MMSI (latest timestamp) before counting so a
    vessel that sent N pings in the window is not counted N times.

    Returns keys: total, active, fishing, violation, last_updated (str | None).
    Returns a zeros-dict when the DB is unavailable.
    """
    empty: dict = {
        "total": 0, "active": 0, "fishing": 0, "violation": 0, "last_updated": None
    }
    if not os.path.exists(config.DB_PATH):
        return empty
    interval_expr = f"INTERVAL '{int(time_window_minutes)} minutes'"
    for _ in range(_MAX_RETRIES):
        try:
            conn = _connect()
            row = conn.execute(f"""
                WITH latest AS (
                    SELECT mmsi, speed, nav_status, is_violation, timestamp,
                           ROW_NUMBER() OVER (
                               PARTITION BY mmsi ORDER BY timestamp DESC
                           ) AS rn
                    FROM raw_vms
                    WHERE timestamp >= now() - {interval_expr}
                )
                SELECT
                    COUNT(*)                                     AS total,
                    COUNT(*) FILTER (WHERE speed > 0.3)         AS active,
                    COUNT(*) FILTER (WHERE nav_status = 7)      AS fishing,
                    COUNT(*) FILTER (WHERE is_violation = TRUE)  AS violation,
                    MAX(timestamp)                               AS last_updated
                FROM latest
                WHERE rn = 1
            """).fetchone()
            conn.close()
            if row:
                return {
                    "total":        int(row[0] or 0),
                    "active":       int(row[1] or 0),
                    "fishing":      int(row[2] or 0),
                    "violation":    int(row[3] or 0),
                    "last_updated": (
                        str(row[4])[:16].replace("T", " ") if row[4] else None
                    ),
                }
            return empty
        except Exception:
            time.sleep(_RETRY_DELAY)
    return empty


def load_active_violations() -> pd.DataFrame:
    """Tàu vi phạm trong 10 phút gần nhất, tối đa 20 bản ghi."""
    if not os.path.exists(config.DB_PATH):
        return pd.DataFrame()
    for _ in range(_MAX_RETRIES):
        try:
            conn = _connect()
            df = conn.execute("""
                SELECT mmsi, lat, lon, speed, trip_id, timestamp
                FROM raw_vms
                WHERE is_violation = TRUE
                  AND timestamp >= now() - INTERVAL '10 minutes'
                ORDER BY timestamp DESC
                LIMIT 20
            """).fetchdf()
            conn.close()
            return df
        except Exception:
            time.sleep(_RETRY_DELAY)
    return pd.DataFrame()


def load_outside_zone_vessels() -> pd.DataFrame:
    """Tàu ngoài vùng giám sát trong 10 phút gần nhất, tối đa 20 bản ghi."""
    if not os.path.exists(config.DB_PATH):
        return pd.DataFrame()
    for _ in range(_MAX_RETRIES):
        try:
            conn = _connect()
            df = conn.execute("""
                SELECT mmsi, lat, lon, speed, timestamp
                FROM raw_vms
                WHERE is_outside_zone = TRUE
                  AND timestamp >= now() - INTERVAL '10 minutes'
                ORDER BY timestamp DESC
                LIMIT 20
            """).fetchdf()
            conn.close()
            return df
        except Exception:
            time.sleep(_RETRY_DELAY)
    return pd.DataFrame()


def load_vessel_trip(mmsi: int) -> dict:
    """Thông tin chuyến đi hiện tại của tàu (trip_id gần nhất)."""
    if not os.path.exists(config.DB_PATH):
        return {}
    for _ in range(_MAX_RETRIES):
        try:
            conn = _connect()
            row = conn.execute("""
                SELECT trip_id,
                       MIN(timestamp)        AS start_time,
                       MAX(timestamp)        AS end_time,
                       COUNT(*)              AS points,
                       SUM(is_violation::INT) AS violations
                FROM raw_vms
                WHERE mmsi = ?
                  AND trip_id = (
                      SELECT trip_id FROM raw_vms
                      WHERE mmsi = ?
                      ORDER BY timestamp DESC LIMIT 1
                  )
                GROUP BY trip_id
            """, [mmsi, mmsi]).fetchone()
            conn.close()
            if row:
                return {
                    "trip_id":    row[0],
                    "start_time": str(row[1])[:16] if row[1] else "N/A",
                    "end_time":   str(row[2])[:16] if row[2] else "N/A",
                    "points":     row[3],
                    "violations": int(row[4] or 0),
                }
            return {}
        except Exception:
            time.sleep(_RETRY_DELAY)
    return {}


def load_db_status() -> dict:
    """Trạng thái DB: tồn tại, lần ghi cuối, số bản ghi, kích thước file."""
    result: dict = {
        "exists":       os.path.exists(config.DB_PATH),
        "last_update":  None,
        "record_count": 0,
        "size_mb":      0.0,
    }
    if not result["exists"]:
        return result
    try:
        result["size_mb"] = round(os.path.getsize(config.DB_PATH) / 1024 / 1024, 2)
    except OSError:
        pass
    for _ in range(_MAX_RETRIES):
        try:
            conn = _connect()
            row = conn.execute(
                "SELECT MAX(timestamp), COUNT(*) FROM raw_vms"
            ).fetchone()
            conn.close()
            if row:
                result["last_update"]  = (
                    str(row[0])[:19].replace("T", " ") if row[0] else None
                )
                result["record_count"] = int(row[1] or 0)
            return result
        except Exception:
            time.sleep(_RETRY_DELAY)
    return result


def load_vessel_trail(mmsi: int, limit: int = 100) -> pd.DataFrame:
    """Các điểm tracking gần nhất của một tàu, trả về theo thứ tự thời gian."""
    if not os.path.exists(config.DB_PATH):
        return pd.DataFrame()
    for _ in range(_MAX_RETRIES):
        try:
            conn = _connect()
            df = conn.execute("""
                SELECT lat, lon, speed, heading, nav_status, timestamp, trip_id, is_violation
                FROM (
                    SELECT lat, lon, speed, heading, nav_status, timestamp, trip_id, is_violation
                    FROM raw_vms
                    WHERE mmsi = ?
                    ORDER BY timestamp DESC
                    LIMIT ?
                )
                ORDER BY timestamp ASC
            """, [mmsi, limit]).fetchdf()
            conn.close()
            return df
        except Exception:
            time.sleep(_RETRY_DELAY)
    return pd.DataFrame()
