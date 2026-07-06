"""
init_vessels_registry.py — Import vietnam_vessels.csv vào bảng vessels_registry.

Dữ liệu nguồn: Global Fishing Watch — 8,491 tàu Việt Nam (2014–2024).
Chạy 1 lần sau khi khởi tạo DB, hoặc sau reset_db.py.

Usage:
    cd processor-py && python init_vessels_registry.py
"""

import logging
import duckdb
import polars as pl
import sys
import os

# ── Standalone logging ────────────────────────────────────────────────────────
# Must be configured BEFORE importing config: config.py calls logger.info /
# logger.warning at import time while loading H3 seed files.
if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        stream=sys.stdout,
    )

sys.path.insert(0, os.path.dirname(__file__))
from config import DB_PATH, VESSELS_CSV

logger = logging.getLogger(__name__)


def load_vessels_registry() -> None:
    if not os.path.exists(VESSELS_CSV):
        logger.error("Vessels CSV not found: %s", VESSELS_CSV)
        return

    # Đọc CSV, chọn cột cần thiết, lấy bản ghi mới nhất theo year mỗi MMSI
    raw = pl.read_csv(VESSELS_CSV, infer_schema_length=500)
    raw = raw.rename({col: col.strip() for col in raw.columns})
    df = (
        raw
        .select([
            "mmsi",
            "year",
            pl.col("vessel_class_gfw").alias("vessel_class"),
            pl.col("length_m_inferred").alias("length_m"),
            pl.col("engine_power_kw_inferred").alias("engine_power_kw"),
            pl.col("tonnage_gt_inferred").alias("tonnage_gt"),
            "active_hours",
            "fishing_hours",
        ])
        # Lấy bản ghi năm mới nhất cho mỗi MMSI
        .sort("year", descending=True)
        .unique(subset=["mmsi"], keep="first")
        .drop("year")
        .with_columns([
            pl.col("vessel_class").fill_null("unknown"),
        ])
    )

    conn = duckdb.connect(DB_PATH)
    try:
        conn.execute("DELETE FROM vessels_registry")
        conn.register("_vessels", df)
        conn.execute("""
            INSERT INTO vessels_registry
            SELECT mmsi, vessel_class, length_m, engine_power_kw,
                   tonnage_gt, active_hours, fishing_hours
            FROM _vessels
        """)
        row = conn.execute("SELECT COUNT(*) FROM vessels_registry").fetchone()
        count = row[0] if row else 0
        logger.info("vessels_registry: %s vessels loaded", f"{count:,}")

        # Kiểm tra violator vessel từ sim-rust
        row = conn.execute(
            "SELECT mmsi, vessel_class, length_m FROM vessels_registry WHERE mmsi = 574000099"
        ).fetchone()
        if row:
            logger.info("Violator MMSI 574000099 found: class=%s, length=%sm", row[1], row[2])
        else:
            logger.info("Violator MMSI 574000099 not in registry (sim-only vessel)")
    finally:
        conn.close()


def ensure_vessels_registry() -> None:
    """Idempotent: chỉ load CSV nếu bảng vessels_registry đang rỗng."""
    conn = duckdb.connect(DB_PATH)
    try:
        row = conn.execute("SELECT COUNT(*) FROM vessels_registry").fetchone()
        count = row[0] if row else 0
    finally:
        conn.close()  # đóng trước để tránh DuckDB write-lock conflict

    if count == 0:
        logger.info("vessels_registry rỗng — đang load từ CSV...")
        load_vessels_registry()
    else:
        logger.info("vessels_registry đã có %s tàu — bỏ qua", f"{count:,}")


if __name__ == "__main__":
    load_vessels_registry()
