# =============================================================================
# storage.py — Tầng Load của pipeline ELT
# =============================================================================

import duckdb
import polars as pl


class DuckDBWriter:
    """Khởi tạo schema và ghi batch dữ liệu vào DuckDB."""

    def __init__(self, db_path: str) -> None:
        self._db_path = db_path
        self.init_schema()

    # ── Schema ────────────────────────────────────────────────────────────────

    def init_schema(self) -> None:
        """
        Tạo bảng raw_vms + vessels_registry nếu chưa tồn tại.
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
                    ingest_time     TIMESTAMP  DEFAULT CURRENT_TIMESTAMP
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
        }
        cols_to_insert = [c for c in df.columns if c in table_cols]
        df_insert = df.select(cols_to_insert)

        conn = duckdb.connect(self._db_path)
        try:
            conn.register("_batch", df_insert)
            col_list = ", ".join(cols_to_insert)
            conn.execute(
                f"INSERT INTO raw_vms ({col_list}) SELECT {col_list} FROM _batch"
            )
        finally:
            conn.close()
