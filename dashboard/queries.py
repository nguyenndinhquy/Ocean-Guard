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


def load_historical_activity(
    start_date: str,
    end_date: str,
    vessel_class: str | None = None,
    fishing_only: bool = False,
    max_cells: int = 8000,
) -> pd.DataFrame:
    """Map-ready AIS 2024 cells aggregated by grid coordinate."""
    if not os.path.exists(config.AIS_2024_PARQUET):
        return pd.DataFrame()

    has_vessels = os.path.exists(config.VESSELS_VN_PARQUET)
    if not has_vessels:
        vessel_class = None
    ais_ref = _parquet_ref(config.AIS_2024_PARQUET)
    where_sql, params = _historical_where(
        start_date, end_date, vessel_class, fishing_only
    )
    params.append(int(max_cells))
    join_sql = ""
    cte_sql = ""
    if has_vessels:
        cte_sql = "WITH " + _latest_vessels_cte()
        join_sql = "LEFT JOIN latest_vessels v ON ais.mmsi = v.mmsi"

    conn = duckdb.connect()
    try:
        df = conn.execute(f"""
            {cte_sql}
            SELECT
                ais.cell_ll_lat AS lat,
                ais.cell_ll_lon AS lon,
                COUNT(*) AS records,
                COUNT(DISTINCT ais.mmsi) AS vessel_count,
                SUM(ais.hours) AS hours,
                SUM(ais.fishing_hours) AS fishing_hours
            FROM read_parquet({ais_ref}) ais
            {join_sql}
            WHERE {where_sql}
            GROUP BY ais.cell_ll_lat, ais.cell_ll_lon
            ORDER BY SUM(ais.fishing_hours) DESC, SUM(ais.hours) DESC
            LIMIT ?
        """, params).fetchdf()
    finally:
        conn.close()

    if df.empty:
        return df

    max_hours   = max(float(df["hours"].max()   or 0), 1.0)
    max_fishing = max(float(df["fishing_hours"].max() or 0), 1.0)
    max_records = max(float(df["records"].max() or 1), 1.0)
    start_label = str(start_date)
    end_label = str(end_date)

    def _row_color(row) -> list[int]:
        if float(row.fishing_hours or 0) > 0:
            alpha = int(85 + 145 * min(float(row.fishing_hours) / max_fishing, 1.0))
            return [216, 90, 48, alpha]
        alpha = int(55 + 115 * min(float(row.hours) / max_hours, 1.0))
        return [55, 138, 221, alpha]

    def _row_radius(row) -> int:
        fh = float(row.fishing_hours or 0)
        if fh > 0:
            return int(3500 + 14500 * min((fh / max_fishing) ** 0.5, 1.0))
        h = float(row.hours or 0)
        if h > 0:
            return int(3500 + 14500 * min((h / max_hours) ** 0.5, 1.0))
        return int(3500 + 8000 * min(float(row.records or 0) / max_records, 1.0))

    df["color"]    = [_row_color(row)  for row in df.itertuples(index=False)]
    df["radius_m"] = [_row_radius(row) for row in df.itertuples(index=False)]
    df["tooltip_title"] = [
        f"Ô lưới AIS {lat:.2f}, {lon:.2f}"
        for lat, lon in zip(df["lat"], df["lon"])
    ]
    df["tooltip_line1"] = [
        f"{int(vessels)} tàu - {int(records)} bản ghi"
        for vessels, records in zip(df["vessel_count"], df["records"])
    ]
    df["tooltip_line2"] = [
        f"Đánh bắt {float(fh):,.1f}h - Tổng {float(hours):,.1f}h"
        for fh, hours in zip(df["fishing_hours"], df["hours"])
    ]
    df["tooltip_time"] = f"Từ {start_label} đến {end_label}"
    return df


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
        "total": 0, "active": 0, "fishing": 0, "violation": 0,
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


def load_active_violations() -> pd.DataFrame:
    """Tàu vi phạm trong 10 phút gần nhất (anchored to MAX timestamp), tối đa 20 bản ghi."""
    if not os.path.exists(config.DB_PATH):
        return pd.DataFrame()
    for _ in range(_MAX_RETRIES):
        try:
            conn = _connect()
            df = conn.execute("""
                WITH anchor AS (SELECT MAX(timestamp) AS max_ts FROM raw_vms)
                SELECT mmsi, lat, lon, speed, trip_id, timestamp
                FROM raw_vms
                WHERE is_violation = TRUE
                  AND timestamp >= (SELECT max_ts FROM anchor) - INTERVAL '10 minutes'
                ORDER BY timestamp DESC
                LIMIT 20
            """).fetchdf()
            conn.close()
            return df
        except Exception as exc:
            logger.warning("load_active_violations failed: %s", exc)
            time.sleep(_RETRY_DELAY)
    return pd.DataFrame()


def load_outside_zone_vessels() -> pd.DataFrame:
    """Tàu ngoài vùng giám sát trong 10 phút gần nhất (anchored to MAX timestamp), tối đa 20 bản ghi."""
    if not os.path.exists(config.DB_PATH):
        return pd.DataFrame()
    for _ in range(_MAX_RETRIES):
        try:
            conn = _connect()
            df = conn.execute("""
                WITH anchor AS (SELECT MAX(timestamp) AS max_ts FROM raw_vms)
                SELECT mmsi, lat, lon, speed, timestamp
                FROM raw_vms
                WHERE is_outside_zone = TRUE
                  AND timestamp >= (SELECT max_ts FROM anchor) - INTERVAL '10 minutes'
                ORDER BY timestamp DESC
                LIMIT 20
            """).fetchdf()
            conn.close()
            return df
        except Exception as exc:
            logger.warning("load_outside_zone_vessels failed: %s", exc)
            time.sleep(_RETRY_DELAY)
    return pd.DataFrame()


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


def load_zone_event_history(
    limit: int = 20,
    mmsi: int | None = None,
) -> pd.DataFrame:
    """Lịch sử zone events gần nhất, không đại diện cho cảnh báo live hiện tại."""
    if not os.path.exists(config.DB_PATH):
        return pd.DataFrame()

    lim = _clamp_int(limit, default=20, min_value=1, max_value=200)
    clauses: list[str] = []
    params: list = []
    if mmsi is not None:
        clauses.append("mmsi = ?")
        params.append(int(mmsi))
    params.append(lim)
    where_sql = "WHERE " + " AND ".join(clauses) if clauses else ""

    for _ in range(_MAX_RETRIES):
        conn = None
        try:
            conn = _connect()
            if not _table_exists(conn, "zone_events"):
                return pd.DataFrame()
            ingest_select = (
                "ingest_time"
                if "ingest_time" in _table_columns(conn, "zone_events")
                else "NULL AS ingest_time"
            )
            df = conn.execute(f"""
                SELECT mmsi, timestamp, lat, lon, event, zone_type, {ingest_select}
                FROM zone_events
                {where_sql}
                ORDER BY timestamp DESC
                LIMIT ?
            """, params).fetchdf()
            return df
        except Exception as exc:
            logger.warning("load_zone_event_history failed: %s", exc)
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


def load_db_status() -> dict:
    """Trạng thái DB: tồn tại, lần ghi cuối, số bản ghi, kích thước file.

    Trả thêm ok (bool) và error (str|None) để caller phân biệt DB tồn tại
    nhưng bị lock/schema lỗi với DB thực sự rỗng.
    """
    result: dict = {
        "exists":       os.path.exists(config.DB_PATH),
        "ok":           False,
        "error":        None,
        "last_update":  None,
        "record_count": None,
        "size_mb":      0.0,
    }
    if not result["exists"]:
        return result
    try:
        result["size_mb"] = round(os.path.getsize(config.DB_PATH) / 1024 / 1024, 2)
    except OSError:
        pass
    last_exc: str = ""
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
            result["ok"] = True
            return result
        except Exception as exc:
            last_exc = str(exc)
            time.sleep(_RETRY_DELAY)
    result["error"] = last_exc or "Unknown DB error"
    return result


def load_live_range_summary(
    start_ts: str | None = None,
    end_ts: str | None = None,
    mmsi: int | None = None,
) -> dict:
    """Summary for raw_vms, optionally constrained by time range and MMSI."""
    empty = {
        "exists": os.path.exists(config.DB_PATH),
        "ok": False,
        "error": None,
        "records": 0,
        "vessels": 0,
        "min_time": None,
        "max_time": None,
    }
    if not empty["exists"]:
        return empty

    clauses: list[str] = []
    params: list = []
    if start_ts and end_ts:
        clauses.append("timestamp BETWEEN ? AND ?")
        params.extend([start_ts, end_ts])
    if mmsi is not None:
        clauses.append("mmsi = ?")
        params.append(mmsi)
    where_sql = "WHERE " + " AND ".join(clauses) if clauses else ""

    last_exc = ""
    for _ in range(_MAX_RETRIES):
        try:
            conn = _connect()
            row = conn.execute(f"""
                SELECT
                    COUNT(*) AS records,
                    COUNT(DISTINCT mmsi) AS vessels,
                    MIN(timestamp) AS min_time,
                    MAX(timestamp) AS max_time
                FROM raw_vms
                {where_sql}
            """, params).fetchone()
            conn.close()
            if row:
                empty.update({
                    "ok": True,
                    "records": int(row[0] or 0),
                    "vessels": int(row[1] or 0),
                    "min_time": str(row[2])[:19] if row[2] else None,
                    "max_time": str(row[3])[:19] if row[3] else None,
                })
            return empty
        except Exception as exc:
            last_exc = str(exc)
            time.sleep(_RETRY_DELAY)
    empty["error"] = last_exc or "Unknown DB error"
    return empty


def load_seed_range_summary(
    start_date: str,
    end_date: str,
    mmsi: int | None = None,
) -> dict:
    """Summary for AIS 2024 Parquet over a date range and optional MMSI."""
    result = {
        "exists": os.path.exists(config.AIS_2024_PARQUET),
        "ok": False,
        "error": None,
        "records": 0,
        "vessels": 0,
        "min_time": None,
        "max_time": None,
    }
    if not result["exists"]:
        return result

    ais_ref = _parquet_ref(config.AIS_2024_PARQUET)
    clauses = ["CAST(date AS DATE) BETWEEN ? AND ?"]
    params: list = [start_date, end_date]
    if mmsi is not None:
        clauses.append("mmsi = ?")
        params.append(mmsi)
    where_sql = " AND ".join(clauses)

    try:
        conn = duckdb.connect()
        row = conn.execute(f"""
            SELECT
                COUNT(*) AS records,
                COUNT(DISTINCT mmsi) AS vessels,
                MIN(CAST(date AS DATE)) AS min_time,
                MAX(CAST(date AS DATE)) AS max_time
            FROM read_parquet({ais_ref})
            WHERE {where_sql}
        """, params).fetchone()
        conn.close()
        if row:
            result.update({
                "ok": True,
                "records": int(row[0] or 0),
                "vessels": int(row[1] or 0),
                "min_time": str(row[2]) if row[2] else None,
                "max_time": str(row[3]) if row[3] else None,
            })
        return result
    except Exception as exc:
        result["error"] = str(exc)
        return result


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


def load_timeline_points(
    mmsi: int | None,
    start_ts: str,
    end_ts: str,
    limit: int = 500,
) -> pd.DataFrame:
    """Snapshot raw_vms theo time range cho timeline live.

    Schema trả về: mmsi, lat, lon, speed, heading, timestamp, trip_id,
    is_violation, source='live'. DataFrame rỗng nếu lỗi.
    """
    if not os.path.exists(config.DB_PATH):
        return pd.DataFrame()
    clauses = ["timestamp BETWEEN ? AND ?"]
    params: list = [start_ts, end_ts]
    if mmsi is not None:
        clauses.append("mmsi = ?")
        params.append(mmsi)
    where = " AND ".join(clauses)
    params.append(limit)
    for _ in range(_MAX_RETRIES):
        try:
            conn = _connect()
            df = conn.execute(f"""
                SELECT
                    mmsi, lat, lon, speed, heading,
                    timestamp, trip_id, is_violation,
                    'live' AS source
                FROM raw_vms
                WHERE {where}
                ORDER BY timestamp ASC
                LIMIT ?
            """, params).fetchdf()
            conn.close()
            return df
        except Exception as exc:
            logger.warning("load_timeline_points failed: %s", exc)
            time.sleep(_RETRY_DELAY)
    return pd.DataFrame()


def load_seed_timeline_points(
    mmsi: int | None,
    start_date: str,
    end_date: str,
    limit: int = 500,
) -> pd.DataFrame:
    """Aggregate cells từ AIS 2024 Parquet theo date range.

    Schema trả về: mmsi, lat (=cell_ll_lat), lon (=cell_ll_lon), timestamp
    (date string), hours, fishing_hours, speed=None, heading=None,
    is_violation=False, source='ais_2024'. DataFrame rỗng nếu lỗi.
    Không dùng offset +0.25 — lat/lon là góc SW của cell, thống nhất với
    load_historical_activity.
    """
    if not os.path.exists(config.AIS_2024_PARQUET):
        return pd.DataFrame()
    ais_ref = _parquet_ref(config.AIS_2024_PARQUET)
    clauses = ["CAST(date AS DATE) BETWEEN ? AND ?"]
    params: list = [start_date, end_date]
    if mmsi is not None:
        clauses.append("mmsi = ?")
        params.append(mmsi)
    where = " AND ".join(clauses)
    params.append(limit)
    try:
        conn = duckdb.connect()
        df = conn.execute(f"""
            SELECT
                mmsi,
                CAST(date AS DATE)  AS timestamp,
                cell_ll_lat         AS lat,
                cell_ll_lon         AS lon,
                SUM(hours)          AS hours,
                SUM(fishing_hours)  AS fishing_hours,
                NULL::DOUBLE        AS speed,
                NULL::INTEGER       AS heading,
                false               AS is_violation,
                'ais_2024'          AS source
            FROM read_parquet({ais_ref})
            WHERE {where}
            GROUP BY mmsi, date, cell_ll_lat, cell_ll_lon
            ORDER BY date ASC, mmsi ASC
            LIMIT ?
        """, params).fetchdf()
        conn.close()
        return df
    except Exception as exc:
        logger.warning("load_seed_timeline_points failed: %s", exc)
        return pd.DataFrame()


def load_historical_vessel_track(
    mmsi: int,
    start_date: str,
    end_date: str,
) -> pd.DataFrame:
    """Lấy dữ liệu AIS 2024 cho một tàu trong khoảng ngày và tính centroid đại diện theo ngày (lộ trình gần đúng)."""
    if not os.path.exists(config.AIS_2024_PARQUET):
        return pd.DataFrame()

    ais_ref = _parquet_ref(config.AIS_2024_PARQUET)
    conn = None
    try:
        conn = duckdb.connect()
        # Tính weighted average centroid dựa trên hours. Nếu SUM(hours) = 0 thì fallback trung bình thường.
        df = conn.execute(f"""
            SELECT
                mmsi,
                CAST(date AS DATE) AS timestamp,
                CASE 
                    WHEN SUM(hours) > 0 THEN SUM(cell_ll_lat * hours) / SUM(hours) 
                    ELSE AVG(cell_ll_lat) 
                END AS lat,
                CASE 
                    WHEN SUM(hours) > 0 THEN SUM(cell_ll_lon * hours) / SUM(hours) 
                    ELSE AVG(cell_ll_lon) 
                END AS lon,
                SUM(hours) AS hours,
                SUM(fishing_hours) AS fishing_hours,
                COUNT(*) AS cell_count,
                'ais_2024_track' AS source
            FROM read_parquet({ais_ref})
            WHERE mmsi = ? AND CAST(date AS DATE) BETWEEN ? AND ?
            GROUP BY mmsi, CAST(date AS DATE)
            ORDER BY timestamp ASC
        """, [int(mmsi), start_date, end_date]).fetchdf()
        
        # Đảm bảo cột timestamp là kiểu chuỗi dạng yyyy-mm-dd
        if not df.empty:
            df["timestamp"] = df["timestamp"].astype(str)
            
        return df
    except Exception as exc:
        logger.warning("load_historical_vessel_track failed (mmsi=%s): %s", mmsi, exc)
        return pd.DataFrame()
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def load_historical_fishing_ground_at(
    day: str,
    vessel_class: str | None = None,
    max_cells: int = 8000,
) -> pd.DataFrame:
    """Lấy các ô/ngư trường có hoạt động đánh bắt tại đúng ngày timeline đang chọn (fishing_hours > 0)."""
    if not os.path.exists(config.AIS_2024_PARQUET):
        return pd.DataFrame()

    has_vessels = os.path.exists(config.VESSELS_VN_PARQUET)
    if not has_vessels:
        vessel_class = None

    ais_ref = _parquet_ref(config.AIS_2024_PARQUET)
    
    clauses = ["CAST(ais.date AS DATE) = ?", "ais.fishing_hours > 0"]
    params: list = [day]
    
    join_sql = ""
    cte_sql = ""
    if has_vessels and vessel_class and vessel_class != "All":
        cte_sql = "WITH " + _latest_vessels_cte()
        join_sql = "LEFT JOIN latest_vessels v ON ais.mmsi = v.mmsi"
        clauses.append("v.vessel_class = ?")
        params.append(vessel_class)
        
    where_sql = " AND ".join(clauses)
    params.append(int(max_cells))
    conn = None
    try:
        conn = duckdb.connect()
        df = conn.execute(f"""
            {cte_sql}
            SELECT
                ais.cell_ll_lat AS lat,
                ais.cell_ll_lon AS lon,
                COUNT(*) AS records,
                COUNT(DISTINCT ais.mmsi) AS vessel_count,
                SUM(ais.hours) AS hours,
                SUM(ais.fishing_hours) AS fishing_hours
            FROM read_parquet({ais_ref}) ais
            {join_sql}
            WHERE {where_sql}
            GROUP BY ais.cell_ll_lat, ais.cell_ll_lon
            ORDER BY SUM(ais.fishing_hours) DESC, SUM(ais.hours) DESC
            LIMIT ?
        """, params).fetchdf()
    except Exception as exc:
        logger.warning("load_historical_fishing_ground_at failed (day=%s): %s", day, exc)
        return pd.DataFrame()
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass

    if df.empty:
        return df

    max_fishing = max(float(df["fishing_hours"].max() or 0), 1.0)
    max_hours = max(float(df["hours"].max() or 0), 1.0)

    # Tính visual parameters
    df["color"] = [
        [216, 90, 48, int(85 + 145 * min(float(row.fishing_hours) / max_fishing, 1.0))]
        for row in df.itertuples(index=False)
    ]
    df["radius_m"] = [
        int(3500 + 14500 * min((float(row.fishing_hours) / max_fishing) ** 0.5, 1.0))
        for row in df.itertuples(index=False)
    ]
    
    # Tooltip hoàn toàn tiếng Việt
    df["tooltip_title"] = [
        f"Ngư trường {lat:.2f}, {lon:.2f}"
        for lat, lon in zip(df["lat"], df["lon"])
    ]
    df["tooltip_line1"] = [
        f"{int(vessels)} tàu - {int(records)} bản ghi"
        for vessels, records in zip(df["vessel_count"], df["records"])
    ]
    df["tooltip_line2"] = [
        f"Đánh bắt {float(fh):,.1f}h - Tổng {float(hours):,.1f}h"
        for fh, hours in zip(df["fishing_hours"], df["hours"])
    ]
    df["tooltip_time"] = f"Ngày {day}"
    
    return df
