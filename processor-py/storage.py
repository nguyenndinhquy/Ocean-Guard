# =============================================================================
# storage.py — Tầng Load của pipeline ETL
# =============================================================================

import time
from datetime import datetime, timezone

import duckdb
import polars as pl


class DuckDBWriter:
    """Khởi tạo schema và ghi batch dữ liệu vào DuckDB."""

    def __init__(self, db_path: str) -> None:
        self._db_path = db_path
        self.init_schema()

    def _connect_retry(self, attempts: int = 30, delay: float = 0.25) -> duckdb.DuckDBPyConnection:
        """Mở DB read-write, retry khi va chạm lock với reader read_only (dashboard).

        DuckDB không cho reader/writer khác process mở cùng lúc; reader của
        dashboard chỉ giữ file vài chục ms nên retry ngắn là đủ.
        """
        for _ in range(attempts - 1):
            try:
                return duckdb.connect(self._db_path)
            except duckdb.IOException:
                time.sleep(delay)
        return duckdb.connect(self._db_path)

    # ── Schema ────────────────────────────────────────────────────────────────

    def init_schema(self) -> None:
        """
        Tạo bảng raw_vms + vessels_registry + vessel_static + zone_events nếu chưa tồn tại.
        Tự động thêm cột mới nếu bảng cũ thiếu (schema migration).
        """
        conn = duckdb.connect(self._db_path)
        try:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS raw_vms (
                    mmsi         UINTEGER   NOT NULL,
                    msg_type     UTINYINT,
                    timestamp    TIMESTAMP  NOT NULL,
                    lat          DOUBLE     NOT NULL,
                    lon          DOUBLE     NOT NULL,
                    speed        FLOAT,
                    course       FLOAT,
                    heading      USMALLINT,
                    nav_status   UTINYINT,
                    h3_index     VARCHAR,
                    trip_id      VARCHAR,
                    is_violation    BOOLEAN    DEFAULT FALSE,
                    is_outside_zone BOOLEAN    DEFAULT FALSE,
                    activity_state       VARCHAR,
                    activity_label_vi    VARCHAR,
                    fishing_score        FLOAT,
                    activity_confidence  FLOAT,
                    activity_reason      VARCHAR,
                    estimated_lat        DOUBLE,
                    estimated_lon        DOUBLE,
                    location_confidence  FLOAT,
                    location_method      VARCHAR,
                    position_quality     VARCHAR,
                    position_quality_label_vi VARCHAR,
                    location_warning     VARCHAR,
                    zone_status          VARCHAR,
                    zone_status_label_vi VARCHAR,
                    risk_level           VARCHAR,
                    risk_label_vi        VARCHAR,
                    risk_reason          VARCHAR,
                    is_seeded       BOOLEAN    DEFAULT FALSE,
                    ingest_time     TIMESTAMP  DEFAULT CURRENT_TIMESTAMP,
                    sent_at_utc     TIMESTAMP,
                    ingest_time_utc TIMESTAMP
                )
            """)

            # Index để tăng tốc dashboard query (ROW_NUMBER PARTITION BY mmsi ORDER BY timestamp)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_mmsi_ts
                ON raw_vms (mmsi, timestamp DESC)
            """)

            # Bảng tra cứu tĩnh từ Global Fishing Watch vietnam_vessels.csv
            conn.execute("""
                CREATE TABLE IF NOT EXISTS vessels_registry (
                    mmsi             UINTEGER PRIMARY KEY,
                    vessel_class     VARCHAR,
                    length_m         FLOAT,
                    engine_power_kw  FLOAT,
                    tonnage_gt       FLOAT,
                    active_hours     FLOAT,
                    fishing_hours    FLOAT
                )
            """)

            # Hồ sơ static AIS runtime (Type 5 / Type 24) — latest-state theo mmsi.
            # Khác vessels_registry (seed GFW): bảng này do simulator runtime ghi.
            conn.execute("""
                CREATE TABLE IF NOT EXISTS vessel_static (
                    mmsi             UINTEGER PRIMARY KEY,
                    last_static_time TIMESTAMP,
                    vessel_name      VARCHAR,
                    call_sign        VARCHAR,
                    ship_type        UTINYINT,
                    imo              UINTEGER,
                    destination      VARCHAR,
                    draught          FLOAT,
                    source_msg_type  UTINYINT,
                    updated_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Log sự kiện vượt biên giới vùng biển (msg_type=99) — append-only.
            conn.execute("""
                CREATE TABLE IF NOT EXISTS zone_events (
                    mmsi        UINTEGER  NOT NULL,
                    timestamp   TIMESTAMP NOT NULL,
                    lat         DOUBLE    NOT NULL,
                    lon         DOUBLE    NOT NULL,
                    event       VARCHAR   NOT NULL,
                    zone_type   VARCHAR   NOT NULL,
                    ingest_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_zone_mmsi_ts
                ON zone_events (mmsi, timestamp DESC)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_zone_ts
                ON zone_events (timestamp DESC)
            """)

            # Migration: thêm cột nếu schema cũ thiếu
            existing = {r[0] for r in conn.execute("DESCRIBE raw_vms").fetchall()}
            new_cols = [
                ("msg_type",        "UTINYINT"),
                ("course",          "FLOAT"),
                ("heading",         "USMALLINT"),
                ("nav_status",      "UTINYINT"),
                ("h3_index",        "VARCHAR"),
                ("trip_id",         "VARCHAR"),
                ("is_violation",    "BOOLEAN"),
                ("is_outside_zone", "BOOLEAN"),
                ("activity_state",             "VARCHAR"),
                ("activity_label_vi",          "VARCHAR"),
                ("fishing_score",              "FLOAT"),
                ("activity_confidence",        "FLOAT"),
                ("activity_reason",            "VARCHAR"),
                ("estimated_lat",              "DOUBLE"),
                ("estimated_lon",              "DOUBLE"),
                ("location_confidence",        "FLOAT"),
                ("location_method",            "VARCHAR"),
                ("position_quality",           "VARCHAR"),
                ("position_quality_label_vi",  "VARCHAR"),
                ("location_warning",           "VARCHAR"),
                ("zone_status",                "VARCHAR"),
                ("zone_status_label_vi",       "VARCHAR"),
                ("risk_level",                 "VARCHAR"),
                ("risk_label_vi",              "VARCHAR"),
                ("risk_reason",                "VARCHAR"),
                ("is_seeded",                  "BOOLEAN"),
                ("sent_at_utc",                "TIMESTAMP"),
                ("ingest_time_utc",            "TIMESTAMP"),
            ]
            for col, col_type in new_cols:
                if col not in existing:
                    conn.execute(
                        f"ALTER TABLE raw_vms ADD COLUMN IF NOT EXISTS {col} {col_type}"
                    )
        finally:
            conn.close()

    # ── Write ─────────────────────────────────────────────────────────────────

    def write_batch(self, df: pl.DataFrame) -> None:
        """
        Ghi Polars DataFrame vào raw_vms.
        Mở kết nối → INSERT → đóng ngay để nhả lock cho Dashboard.
        """
        if df.is_empty():
            return

        # Chỉ chèn các cột có trong cả DataFrame lẫn schema bảng
        table_cols = {
            "mmsi", "msg_type", "timestamp", "lat", "lon",
            "speed", "course", "heading", "nav_status",
            "h3_index", "trip_id", "is_violation", "is_outside_zone",
            "activity_state", "activity_label_vi", "fishing_score",
            "activity_confidence", "activity_reason",
            "estimated_lat", "estimated_lon", "location_confidence",
            "location_method", "position_quality", "position_quality_label_vi",
            "location_warning", "zone_status", "zone_status_label_vi",
            "risk_level", "risk_label_vi", "risk_reason",
            "sent_at_utc", "ingest_time_utc",
        }
        utc_now = datetime.now(timezone.utc).replace(tzinfo=None)
        df = df.with_columns(pl.lit(utc_now).alias("ingest_time_utc"))
        if "sent_at_utc" in df.columns:
            df = df.with_columns(
                pl.col("sent_at_utc")
                .cast(pl.Utf8, strict=False)
                .str.to_datetime(format="%Y-%m-%dT%H:%M:%SZ", strict=False)
                .fill_null(
                    pl.col("sent_at_utc").cast(pl.Utf8, strict=False).str.to_datetime(
                        format="%Y-%m-%dT%H:%M:%S", strict=False
                    )
                )
                .alias("sent_at_utc")
            )
        cols_to_insert = [c for c in df.columns if c in table_cols]
        df_insert = df.select(cols_to_insert)

        conn = self._connect_retry()
        try:
            conn.register("_batch", df_insert)
            col_list = ", ".join(cols_to_insert)
            conn.execute(
                f"INSERT INTO raw_vms ({col_list}) SELECT {col_list} FROM _batch"
            )
        finally:
            conn.close()

    def write_static_batch(self, records: list[dict]) -> None:
        """
        Merge partial static reports (Type 5 / Type 24 part 0/1) vào vessel_static.

        Mỗi record là dict đã chuẩn hoá từ transformer; field thiếu = None.
        COALESCE giữ lại giá trị cũ khi message mới không mang field đó —
        nhờ vậy Type 24 part 1 không xoá vessel_name đã ghi bởi part 0.
        """
        if not records:
            return

        conn = self._connect_retry()
        try:
            now = datetime.now()
            for r in records:
                conn.execute(
                    """
                    INSERT INTO vessel_static (
                        mmsi, last_static_time, vessel_name, call_sign,
                        ship_type, imo, destination, draught,
                        source_msg_type, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (mmsi) DO UPDATE SET
                        last_static_time = GREATEST(
                            vessel_static.last_static_time, excluded.last_static_time
                        ),
                        vessel_name     = COALESCE(excluded.vessel_name, vessel_static.vessel_name),
                        call_sign       = COALESCE(excluded.call_sign,   vessel_static.call_sign),
                        ship_type       = COALESCE(excluded.ship_type,   vessel_static.ship_type),
                        imo             = COALESCE(excluded.imo,          vessel_static.imo),
                        destination     = COALESCE(excluded.destination, vessel_static.destination),
                        draught         = COALESCE(excluded.draught,     vessel_static.draught),
                        source_msg_type = excluded.source_msg_type,
                        updated_at      = excluded.updated_at
                    """,
                    [
                        r["mmsi"],
                        r.get("last_static_time"),
                        r.get("vessel_name"),
                        r.get("call_sign"),
                        r.get("ship_type"),
                        r.get("imo"),
                        r.get("destination"),
                        r.get("draught"),
                        r.get("source_msg_type"),
                        now,
                    ],
                )
        finally:
            conn.close()

    def write_zone_events(self, records: list[dict]) -> None:
        """Append zone boundary alerts (msg_type=99) vào zone_events."""
        if not records:
            return

        df = pl.DataFrame(
            records,
            schema={
                "mmsi":      pl.UInt32,
                "timestamp": pl.Datetime,
                "lat":       pl.Float64,
                "lon":       pl.Float64,
                "event":     pl.Utf8,
                "zone_type": pl.Utf8,
            },
        )

        conn = self._connect_retry()
        try:
            conn.register("_zone_batch", df)
            conn.execute(
                """
                INSERT INTO zone_events (mmsi, timestamp, lat, lon, event, zone_type)
                SELECT mmsi, timestamp, lat, lon, event, zone_type FROM _zone_batch
                """
            )
        finally:
            conn.close()
