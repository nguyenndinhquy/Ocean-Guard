"""Xóa dữ liệu tàu kịch bản (MMSI 999100001-999100008) khỏi DuckDB.

Chạy SAU mỗi lần demo kịch bản, TRƯỚC khi quay lại demo live 500 tàu hoặc
chạy evaluate_detector_scenarios.py:
  - Kịch bản tick-scale nhỏ dồn nhiều giờ mô phỏng vào vài phút, đẩy
    MAX(timestamp) vượt giờ thực → bản đồ live (neo theo MAX) ẩn tàu live.
  - Evaluator gom TẤT CẢ dòng theo MMSI kịch bản, không phân biệt lần chạy
    → dòng cũ làm sai số liệu accuracy.

Yêu cầu: processor phải TẮT trước khi chạy (DuckDB single-writer).

Usage:
    python scripts/clean_scenario_rows.py [--db data/db/ocean_guard.db]
"""

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

import duckdb

# Console Windows mặc định cp1252 không in được tiếng Việt → ép UTF-8
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except AttributeError:
    pass

SCENARIO_MMSI_MIN = 999100001
SCENARIO_MMSI_MAX = 999100008
DEFAULT_DB = Path(__file__).resolve().parent.parent / "data" / "db" / "ocean_guard.db"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", default=str(DEFAULT_DB), help="Đường dẫn DuckDB")
    args = parser.parse_args()

    try:
        con = duckdb.connect(args.db)
    except duckdb.IOException as exc:
        print(f"[LỖI] Không mở được DB (processor còn chạy?): {exc}")
        return 1

    where = f"mmsi BETWEEN {SCENARIO_MMSI_MIN} AND {SCENARIO_MMSI_MAX}"
    total = 0
    for table in ("raw_vms", "zone_events", "vessel_static"):
        try:
            n = con.sql(f"SELECT COUNT(*) FROM {table} WHERE {where}").fetchone()[0]
            con.execute(f"DELETE FROM {table} WHERE {where}")
            print(f"  {table:<15} xóa {n:>6} dòng")
            total += n
        except duckdb.CatalogException:
            print(f"  {table:<15} (không có bảng — bỏ qua)")

    max_ts = con.sql("SELECT MAX(timestamp) FROM raw_vms").fetchone()[0]
    utc_now = datetime.now(timezone.utc).replace(tzinfo=None)
    con.close()

    print(f"\nTổng: {total} dòng đã xóa")
    print(f"MAX(timestamp) raw_vms : {max_ts}")
    print(f"UTC hiện tại           : {utc_now:%Y-%m-%d %H:%M:%S}")
    if max_ts and max_ts > utc_now:
        print("[CẢNH BÁO] MAX(timestamp) vẫn vượt giờ thực — bản đồ live sẽ ẩn tàu live.")
        return 1
    print("OK — bản đồ live sẽ neo đúng thực tại.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
