# =============================================================================
# storage.py — Tầng Load của pipeline ELT
#
# Nhiệm vụ:
#   Quản lý toàn bộ tương tác với DuckDB:
#
#   1. init_schema() — Tạo bảng raw_vms nếu chưa tồn tại (bao gồm các cột derived)
#   2. write_batch() — Nhận Polars DataFrame, ghi vào DuckDB
#
# Chiến lược file lock:
#   Mở kết nối → ghi → đóng ngay sau mỗi batch
#   để Dashboard (read_only) không bị block lâu.
#
# Input:  polars.DataFrame (từ VmsTransformer)
# Output: ghi vào data/db/ocean_guard.db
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
        Tạo bảng raw_vms với đầy đủ cột nếu chưa tồn tại.

        Schema (system_spec.md § Tables):
          mmsi         UINTEGER
          timestamp    TIMESTAMP
          lat          DOUBLE
          lon          DOUBLE
          speed        FLOAT
          h3_index     VARCHAR      ← derived
          trip_id      VARCHAR      ← derived
          is_violation BOOLEAN      ← derived
          ingest_time  TIMESTAMP    ← thời điểm processor nhận được record

        TODO: Implement CREATE TABLE IF NOT EXISTS ở đây
        """
        raise NotImplementedError

    # ── Write ─────────────────────────────────────────────────────────────────

    def write_batch(self, df: pl.DataFrame) -> None:
        """
        Ghi một Polars DataFrame vào bảng raw_vms.

        Chiến lược: mở kết nối mới → INSERT → đóng ngay
        để nhả file lock cho Dashboard đọc giữa các batch.

        Gợi ý: DuckDB có thể đọc trực tiếp từ Polars DataFrame
        thông qua con/register hoặc INSERT INTO ... SELECT * FROM df

        TODO: Implement ở đây
        """
        raise NotImplementedError
