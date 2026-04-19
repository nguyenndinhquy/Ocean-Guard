# =============================================================================
# queries.py — Truy vấn DuckDB cho Dashboard
#
# Nhiệm vụ:
#   Tập trung toàn bộ SQL query và logic đọc dữ liệu từ DuckDB.
#   Dashboard chỉ gọi các hàm ở đây, không viết SQL trực tiếp trong main.py.
#
#   Chiến lược đọc:
#     - Mở kết nối read_only=True
#     - Retry tối đa 3 lần (DuckDB có thể bị lock bởi processor)
#     - Trả về DataFrame rỗng nếu DB chưa tồn tại hoặc lỗi
#
# Code hiện tại: main.py lines 85–116 (chuyển sang đây)
# =============================================================================

import os
import time

import duckdb
import pandas as pd

import config


def load_latest_vessels() -> pd.DataFrame:
    """
    Truy vấn vị trí mới nhất của tất cả tàu từ bảng raw_vms.

    Query dùng ROW_NUMBER() OVER (PARTITION BY mmsi ORDER BY timestamp DESC)
    để lấy 1 record cuối cùng mỗi tàu.

    Trả về DataFrame với các cột:
      mmsi, lat, lon, speed, timestamp, heading, nav_status, is_violation

    Code hiện tại: main.py lines 85–109 (chuyển sang đây)
    """
    # TODO: Chuyển hàm load_vessels() từ main.py sang đây
    raise NotImplementedError


def _resolve_status(row: dict) -> str:
    """
    Xác định trạng thái hiển thị của tàu từ các field AIS.

    Ưu tiên: IUU Suspect > Fishing > Anchored > Underway

    Code hiện tại: main.py lines 112–116 (chuyển sang đây)
    """
    # TODO: Chuyển hàm _status() từ main.py sang đây
    raise NotImplementedError
