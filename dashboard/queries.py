"""queries.py — Toàn bộ DuckDB queries cho Dashboard."""

import logging
import os
import time

import duckdb
import pandas as pd

import config

_MAX_RETRIES = 3
_RETRY_DELAY = 0.3

logger = logging.getLogger(__name__)


def _connect() -> duckdb.DuckDBPyConnection:
    return duckdb.connect(config.DB_PATH, read_only=True)


def _table_exists(conn: duckdb.DuckDBPyConnection, name: str) -> bool:
    """True nếu bảng tồn tại — dùng để query optional schema an toàn trên DB cũ."""
    try:
        row = conn.execute(
            "SELECT 1 FROM information_schema.tables WHERE table_name = ?",
            [name],
        ).fetchone()
        return row is not None
    except Exception:
        return False


def _table_columns(conn: duckdb.DuckDBPyConnection, name: str) -> set[str]:
    """Column names for optional-schema queries. Empty set if table is unavailable."""
    try:
        return {
            str(row[0])
            for row in conn.execute(f"DESCRIBE {name}").fetchall()
            if row and row[0]
        }
    except Exception:
        return set()


def _optional_select(
    available_columns: set[str],
    column: str,
    sql_type: str,
    alias: str = "pos",
) -> str:
    """Return a SELECT expression for optional raw_vms columns on old DBs."""
    if column in available_columns:
        return f"{alias}.{column} AS {column}"
    return f"NULL::{sql_type} AS {column}"


def _parquet_ref(path: str) -> str:
    """DuckDB-safe parquet path literal for local, controlled config paths."""
    return "'" + path.replace("\\", "/").replace("'", "''") + "'"


def _clamp_int(value, default: int, min_value: int, max_value: int) -> int:
    """Convert controlled numeric inputs to a bounded int."""
    try:
        n = int(value)
    except (TypeError, ValueError):
        n = default
    return max(min_value, min(n, max_value))


def _historical_where(
    start_date: str,
    end_date: str,
    vessel_class: str | None,
    fishing_only: bool,
) -> tuple[str, list]:
    clauses = ["CAST(ais.date AS DATE) BETWEEN ? AND ?"]
    params: list = [start_date, end_date]
    if vessel_class and vessel_class != "All":
        clauses.append("v.vessel_class = ?")
        params.append(vessel_class)
    if fishing_only:
        clauses.append("ais.fishing_hours > 0")
    return " AND ".join(clauses), params


def load_historical_metadata() -> dict:
    """Metadata for AIS 2024 Parquet filters."""
    empty = {
        "exists": os.path.exists(config.AIS_2024_PARQUET),
        "min_date": None,
        "max_date": None,
        "rows": 0,
        "vessels": 0,
        "vessel_classes": [],
    }
    if not empty["exists"]:
        return empty

    ais_ref = _parquet_ref(config.AIS_2024_PARQUET)
    vessels_ref = _parquet_ref(config.VESSELS_VN_PARQUET)
    conn = duckdb.connect()
    try:
        row = conn.execute(f"""
            SELECT
                MIN(CAST(date AS DATE)) AS min_date,
                MAX(CAST(date AS DATE)) AS max_date,
                COUNT(*) AS rows,
                COUNT(DISTINCT mmsi) AS vessels
            FROM read_parquet({ais_ref})
        """).fetchone()
        classes = []
        if os.path.exists(config.VESSELS_VN_PARQUET):
            class_rows = conn.execute(f"""
                SELECT DISTINCT vessel_class_inferred
                FROM read_parquet({vessels_ref})
                WHERE vessel_class_inferred IS NOT NULL
                ORDER BY vessel_class_inferred
            """).fetchall()
            classes = [str(r[0]) for r in class_rows if r and r[0]]
        return {
            "exists": True,
            "min_date": str(row[0]) if row and row[0] else None,
            "max_date": str(row[1]) if row and row[1] else None,
            "rows": int(row[2] or 0) if row else 0,
            "vessels": int(row[3] or 0) if row else 0,
            "vessel_classes": classes,
        }
    finally:
        conn.close()


def _latest_vessels_cte() -> str:
    vessels_ref = _parquet_ref(config.VESSELS_VN_PARQUET)
    return f"""
        latest_vessels AS (
            SELECT
                mmsi,
                vessel_class_inferred AS vessel_class,
                length_m_inferred AS length_m,
                engine_power_kw_inferred AS engine_power_kw,
                tonnage_gt_inferred AS tonnage_gt,
                active_hours,
                fishing_hours AS registry_fishing_hours
            FROM (
                SELECT *,
                    ROW_NUMBER() OVER (
                        PARTITION BY mmsi ORDER BY year DESC
                    ) AS rn
                FROM read_parquet({vessels_ref})
            )
            WHERE rn = 1
        )
    """


def load_historical_summary(
    start_date: str,
    end_date: str,
    vessel_class: str | None = None,
    fishing_only: bool = False,
) -> dict:
    """Aggregate totals for the AIS 2024 Parquet dataset."""
    empty = {"records": 0, "vessels": 0, "hours": 0.0, "fishing_hours": 0.0}
    if not os.path.exists(config.AIS_2024_PARQUET):
        return empty

    has_vessels = os.path.exists(config.VESSELS_VN_PARQUET)
    if not has_vessels:
        vessel_class = None
    ais_ref = _parquet_ref(config.AIS_2024_PARQUET)
    where_sql, params = _historical_where(
        start_date, end_date, vessel_class, fishing_only
    )
    join_sql = ""
    cte_sql = ""
    if has_vessels:
        cte_sql = "WITH " + _latest_vessels_cte()
        join_sql = "LEFT JOIN latest_vessels v ON ais.mmsi = v.mmsi"
    conn = duckdb.connect()
    try:
        row = conn.execute(f"""
            {cte_sql}
            SELECT
                COUNT(*) AS records,
                COUNT(DISTINCT ais.mmsi) AS vessels,
                SUM(ais.hours) AS hours,
                SUM(ais.fishing_hours) AS fishing_hours
            FROM read_parquet({ais_ref}) ais
            {join_sql}
            WHERE {where_sql}
        """, params).fetchone()
        if not row:
            return empty
        return {
            "records": int(row[0] or 0),
            "vessels": int(row[1] or 0),
            "hours": float(row[2] or 0),
            "fishing_hours": float(row[3] or 0),
        }
    finally:
        conn.close()


def load_historical_top_vessels(
    start_date: str,
    end_date: str,
    vessel_class: str | None = None,
    fishing_only: bool = False,
    limit: int = 8,
) -> pd.DataFrame:
    """Top vessels by fishing hours for the AIS 2024 sidebar."""
    if not os.path.exists(config.AIS_2024_PARQUET):
        return pd.DataFrame()

    has_vessels = os.path.exists(config.VESSELS_VN_PARQUET)
    if not has_vessels:
        vessel_class = None
    ais_ref = _parquet_ref(config.AIS_2024_PARQUET)
    where_sql, params = _historical_where(
        start_date, end_date, vessel_class, fishing_only
    )
    params.append(int(limit))
    join_sql = ""
    cte_sql = ""
    select_class = "NULL AS vessel_class"
    if has_vessels:
        cte_sql = "WITH " + _latest_vessels_cte()
        join_sql = "LEFT JOIN latest_vessels v ON ais.mmsi = v.mmsi"
        select_class = "MAX(v.vessel_class) AS vessel_class"

    conn = duckdb.connect()
    try:
        return conn.execute(f"""
            {cte_sql}
            SELECT
                ais.mmsi,
                {select_class},
                SUM(ais.hours) AS hours,
                SUM(ais.fishing_hours) AS fishing_hours,
                COUNT(DISTINCT ais.date) AS active_days
            FROM read_parquet({ais_ref}) ais
            {join_sql}
            WHERE {where_sql}
            GROUP BY ais.mmsi
            ORDER BY SUM(ais.fishing_hours) DESC, SUM(ais.hours) DESC
            LIMIT ?
        """, params).fetchdf()
    finally:
        conn.close()


def load_live_dashboard_bundle(time_window_minutes: int) -> dict:
    """Single DuckDB connection, single MAX(timestamp) anchor — no race condition.

    The anchor is read once in the DB-status query; the vessel query uses
    that same cutoff (passed as a parameter) so marker count and fleet
    summary are always consistent even during active ingest.

    Returns:
        ok:      bool           — True only when all queries succeeded
        error:   str | None     — exception message on failure
        vessels: pd.DataFrame   — latest pos per MMSI in window (map-ready)
        fleet:   dict           — summary derived from `vessels` (always matches)
        db:      dict           — DB file status (exists, ok, size_mb, ...)
    """
    db: dict = {
        "exists":       os.path.exists(config.DB_PATH),
        "ok":           False,
        "error":        None,
        "last_update":  None,
        "record_count": None,
        "size_mb":      0.0,
    }
    fleet_empty: dict = {
        "total": 0, "active": 0, "fishing": 0, "violation": 0, "outside_zone": 0,
        "last_updated": None, "window_start": None, "window_end": None,
        "mode": "event_time",
    }
    _empty: dict = {
        "ok": False, "error": None,
        "vessels": pd.DataFrame(),
        "fleet": fleet_empty,
        "db": db,
    }
    if not db["exists"]:
        return _empty

    try:
        db["size_mb"] = round(os.path.getsize(config.DB_PATH) / 1024 / 1024, 2)
    except OSError:
        pass

    mins = int(time_window_minutes)
    last_exc = ""
    for _ in range(_MAX_RETRIES):
        conn = None
        try:
            conn = _connect()

            # ── Step 1: DB status + authoritative anchor ───────────────────────
            status_row = conn.execute(
                "SELECT MAX(timestamp), COUNT(*) FROM raw_vms"
            ).fetchone()
            max_ts = status_row[0] if status_row else None
            db["last_update"]  = str(max_ts)[:19].replace("T", " ") if max_ts else None
            db["record_count"] = int(status_row[1] or 0) if status_row else 0
            db["ok"] = True

            # ── Step 2: Vessel positions anchored to exact max_ts ──────────────
            if max_ts is None:
                df = pd.DataFrame()
            else:
                cutoff = pd.Timestamp(max_ts) - pd.Timedelta(minutes=mins)
                # Optional-schema guards keep dashboard compatible with old DBs.
                raw_cols = _table_columns(conn, "raw_vms")
                optional_cols = [
                    ("msg_type", "UTINYINT"),
                    ("course", "FLOAT"),
                    ("activity_state", "VARCHAR"),
                    ("activity_label_vi", "VARCHAR"),
                    ("fishing_score", "FLOAT"),
                    ("activity_confidence", "FLOAT"),
                    ("activity_reason", "VARCHAR"),
                    ("estimated_lat", "DOUBLE"),
                    ("estimated_lon", "DOUBLE"),
                    ("location_confidence", "FLOAT"),
                    ("location_method", "VARCHAR"),
                    ("position_quality", "VARCHAR"),
                    ("position_quality_label_vi", "VARCHAR"),
                    ("location_warning", "VARCHAR"),
                    ("zone_status", "VARCHAR"),
                    ("zone_status_label_vi", "VARCHAR"),
                    ("risk_level", "VARCHAR"),
                    ("risk_label_vi", "VARCHAR"),
                    ("risk_reason", "VARCHAR"),
                ]
                analytics_select = ", " + ", ".join(
                    _optional_select(raw_cols, col, sql_type)
                    for col, sql_type in optional_cols
                )

                # vessel_static (Type 5 / 24 runtime) là optional — guard cho DB cũ.
                _has_static = _table_exists(conn, "vessel_static")
                if _has_static:
                    static_select = (
                        ", s.vessel_name AS static_vessel_name,"
                        " s.call_sign AS static_call_sign,"
                        " s.ship_type AS static_ship_type,"
                        " s.destination AS static_destination,"
                        " s.draught AS static_draught"
                    )
                    static_join = "LEFT JOIN vessel_static s ON pos.mmsi = s.mmsi"
                else:
                    static_select = ""
                    static_join = ""
                df = conn.execute(f"""
                    WITH windowed AS (
                        SELECT *,
                            ROW_NUMBER() OVER (
                                PARTITION BY mmsi ORDER BY timestamp DESC
                            ) AS rn
                        FROM raw_vms
                        WHERE timestamp >= ?
                    )
                    SELECT pos.mmsi, pos.lat, pos.lon, pos.speed, pos.timestamp,
                           pos.heading, pos.nav_status, pos.is_violation,
                           pos.is_outside_zone, pos.h3_index,
                           v.vessel_class, v.length_m, v.engine_power_kw,
                           v.tonnage_gt, v.active_hours, v.fishing_hours
                           {analytics_select}{static_select}
                    FROM windowed pos
                    LEFT JOIN vessels_registry v ON pos.mmsi = v.mmsi
                    {static_join}
                    WHERE pos.rn = 1
                """, [cutoff]).fetchdf()

            # Coordinate guard before any aggregation so fleet.total always
            # matches the map marker count built from this dataframe.
            if not df.empty:
                df = df.dropna(subset=["lat", "lon"])
                df = df[
                    df["lat"].between(-90, 90) & df["lon"].between(-180, 180)
                ]

            # ── Normalise columns ──────────────────────────────────────────────
            if not df.empty:
                if "heading"         not in df.columns: df["heading"]         = 511
                if "nav_status"      not in df.columns: df["nav_status"]      = 0
                if "is_violation"    not in df.columns: df["is_violation"]    = False
                if "is_outside_zone" not in df.columns: df["is_outside_zone"] = False
                if "h3_index"        not in df.columns: df["h3_index"]        = None
                for col in ("vessel_class", "length_m", "engine_power_kw",
                            "tonnage_gt", "active_hours", "fishing_hours",
                            "msg_type", "course", "activity_state",
                            "activity_label_vi", "fishing_score",
                            "activity_confidence", "activity_reason",
                            "estimated_lat", "estimated_lon",
                            "location_confidence", "location_method",
                            "position_quality", "position_quality_label_vi",
                            "location_warning", "zone_status",
                            "zone_status_label_vi", "risk_level",
                            "risk_label_vi", "risk_reason"):
                    if col not in df.columns:
                        df[col] = None
                # Runtime static fields (Type 5 / 24) — None khi bảng chưa tồn tại
                for col in ("static_vessel_name", "static_call_sign",
                            "static_ship_type", "static_destination",
                            "static_draught"):
                    if col not in df.columns:
                        df[col] = None
                suspected_fishing = (
                    df["activity_state"].fillna("").astype(str) == "suspected_fishing"
                )
                df["is_fishing"] = (df["nav_status"] == 7) | suspected_fishing

            # ── Fleet summary derived from df (count always matches map) ───────
            def _ts(v) -> str | None:
                s = str(v) if v is not None else ""
                return s[:16].replace("T", " ") if s not in ("", "None", "NaT") else None

            n = len(df)
            fleet: dict = {
                "total":        n,
                "active":       int((df["speed"].fillna(0) > 0.3).sum())            if n else 0,
                "fishing":      int(df["is_fishing"].fillna(False).astype(bool).sum()) if n else 0,
                "violation":    int(df["is_violation"].fillna(False).astype(bool).sum()) if n else 0,
                "outside_zone": int(df["is_outside_zone"].fillna(False).astype(bool).sum()) if n else 0,
                "last_updated": _ts(df["timestamp"].max()) if n else None,
                "window_start": _ts(df["timestamp"].min()) if n else None,
                "window_end":   _ts(max_ts),
                "mode":         "event_time",
            }
            return {"ok": True, "error": None, "vessels": df, "fleet": fleet, "db": db}

        except Exception as exc:
            last_exc = str(exc)
            time.sleep(_RETRY_DELAY)
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

    db["error"] = last_exc or "Unknown DB error"
    return {**_empty, "error": last_exc, "db": db}


def load_recent_alerts(limit: int = 5) -> pd.DataFrame:
    """Vi phạm vừa phát hiện — distinct MMSI trong 3 phút gần nhất, tối đa 5 tàu.

    Kết hợp cả is_violation và is_outside_zone thành một danh sách.
    Trả về DataFrame rỗng khi không có dữ liệu.
    """
    if not os.path.exists(config.DB_PATH):
        return pd.DataFrame()
    lim = max(1, min(int(limit), 10))
    for _ in range(_MAX_RETRIES):
        try:
            conn = _connect()
            df = conn.execute("""
                WITH anchor AS (SELECT MAX(timestamp) AS max_ts FROM raw_vms),
                per_vessel AS (
                    SELECT DISTINCT ON (mmsi)
                           mmsi, lat, lon, speed, trip_id, timestamp,
                           CASE
                             WHEN COALESCE(is_violation, FALSE) AND COALESCE(is_outside_zone, FALSE)
                               THEN 'both'
                             WHEN COALESCE(is_violation, FALSE)    THEN 'violation'
                             ELSE 'outside_zone'
                           END AS alert_type
                    FROM raw_vms, anchor
                    WHERE (COALESCE(is_violation, FALSE) = TRUE OR COALESCE(is_outside_zone, FALSE) = TRUE)
                      AND timestamp >= anchor.max_ts - INTERVAL '3 minutes'
                    ORDER BY mmsi, timestamp DESC
                )
                SELECT mmsi, lat, lon, speed, trip_id, timestamp, alert_type
                FROM per_vessel
                ORDER BY timestamp DESC
                LIMIT ?
            """, [lim]).fetchdf()
            conn.close()
            return df
        except Exception as exc:
            logger.warning("load_recent_alerts failed: %s", exc)
            time.sleep(_RETRY_DELAY)
    return pd.DataFrame()


def load_violation_history(limit: int = 75) -> pd.DataFrame:
    """Lịch sử vi phạm — một bản ghi mới nhất cho mỗi MMSI, tối đa 75 tàu.

    Dùng để hiển thị panel lịch sử phía sidebar — tăng độ uy tín demo.
    Trả về DataFrame rỗng khi không có dữ liệu.
    """
    if not os.path.exists(config.DB_PATH):
        return pd.DataFrame()
    lim = _clamp_int(limit, default=75, min_value=10, max_value=200)
    for _ in range(_MAX_RETRIES):
        try:
            conn = _connect()
            df = conn.execute("""
                WITH per_vessel AS (
                    SELECT DISTINCT ON (mmsi)
                           mmsi, lat, lon, speed, trip_id, timestamp,
                           CASE
                             WHEN COALESCE(is_violation, FALSE) AND COALESCE(is_outside_zone, FALSE)
                               THEN 'both'
                             WHEN COALESCE(is_violation, FALSE) THEN 'violation'
                             ELSE 'outside_zone'
                           END AS alert_type
                    FROM raw_vms
                    WHERE COALESCE(is_violation, FALSE) = TRUE
                       OR COALESCE(is_outside_zone, FALSE) = TRUE
                    ORDER BY mmsi, timestamp DESC
                )
                SELECT mmsi, lat, lon, speed, trip_id, timestamp, alert_type
                FROM per_vessel
                ORDER BY timestamp DESC
                LIMIT ?
            """, [lim]).fetchdf()
            conn.close()
            return df
        except Exception as exc:
            logger.warning("load_violation_history failed: %s", exc)
            time.sleep(_RETRY_DELAY)
    return pd.DataFrame()


def load_live_zone_events(
    limit: int = 20,
    minutes: int = 10,
    mmsi: int | None = None,
) -> pd.DataFrame:
    """Zone events hiện tại, anchored theo MAX(raw_vms.timestamp) như live map.

    Trả DataFrame rỗng khi DB/bảng chưa tồn tại hoặc không có dữ liệu.
    """
    if not os.path.exists(config.DB_PATH):
        return pd.DataFrame()

    mins = _clamp_int(minutes, default=10, min_value=1, max_value=1440)
    lim = _clamp_int(limit, default=20, min_value=1, max_value=200)
    clauses = [
        "(SELECT raw_max_ts FROM anchor) IS NOT NULL",
        "ze.timestamp >= (SELECT raw_max_ts FROM anchor) - (? * INTERVAL '1 minute')",
    ]
    params: list = [mins]
    if mmsi is not None:
        clauses.append("ze.mmsi = ?")
        params.append(int(mmsi))
    params.append(lim)
    where_sql = " AND ".join(clauses)

    for _ in range(_MAX_RETRIES):
        conn = None
        try:
            conn = _connect()
            if not _table_exists(conn, "raw_vms") or not _table_exists(conn, "zone_events"):
                return pd.DataFrame()
            ingest_select = (
                "ze.ingest_time"
                if "ingest_time" in _table_columns(conn, "zone_events")
                else "NULL AS ingest_time"
            )
            df = conn.execute(f"""
                WITH anchor AS (SELECT MAX(timestamp) AS raw_max_ts FROM raw_vms)
                SELECT ze.mmsi, ze.timestamp, ze.lat, ze.lon,
                       ze.event, ze.zone_type, {ingest_select}
                FROM zone_events ze
                WHERE {where_sql}
                ORDER BY ze.timestamp DESC
                LIMIT ?
            """, params).fetchdf()
            return df
        except Exception as exc:
            logger.warning("load_live_zone_events failed: %s", exc)
            time.sleep(_RETRY_DELAY)
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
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
        except Exception as exc:
            logger.warning("load_vessel_trip failed (mmsi=%s): %s", mmsi, exc)
            time.sleep(_RETRY_DELAY)
    return {}


def load_vessel_violations(mmsi: int, limit: int = 50) -> pd.DataFrame:
    """Các sự kiện vi phạm / ngoài vùng gần nhất của một tàu."""
    if not os.path.exists(config.DB_PATH):
        return pd.DataFrame()
    limit = _clamp_int(limit, default=50, min_value=1, max_value=200)
    for _ in range(_MAX_RETRIES):
        conn = None
        try:
            conn = _connect()
            df = conn.execute("""
                SELECT
                    timestamp,
                    lat,
                    lon,
                    speed,
                    trip_id,
                    is_violation,
                    is_outside_zone,
                    CASE
                        WHEN COALESCE(is_violation, FALSE)
                         AND COALESCE(is_outside_zone, FALSE) THEN 'both'
                        WHEN COALESCE(is_violation, FALSE) THEN 'violation'
                        ELSE 'outside_zone'
                    END AS alert_type
                FROM raw_vms
                WHERE mmsi = ?
                  AND (
                      COALESCE(is_violation, FALSE) = TRUE
                      OR COALESCE(is_outside_zone, FALSE) = TRUE
                  )
                ORDER BY timestamp DESC
                LIMIT ?
            """, [mmsi, limit]).fetchdf()
            return df
        except Exception as exc:
            logger.warning("load_vessel_violations failed (mmsi=%s): %s", mmsi, exc)
            time.sleep(_RETRY_DELAY)
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
    return pd.DataFrame()


def load_vessel_trail(mmsi: int, limit: int = 300) -> pd.DataFrame:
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
        except Exception as exc:
            logger.warning("load_vessel_trail failed (mmsi=%s): %s", mmsi, exc)
            time.sleep(_RETRY_DELAY)
    return pd.DataFrame()
