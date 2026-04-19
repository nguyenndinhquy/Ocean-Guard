# =============================================================================
# transformer.py — Tầng Transform của pipeline ELT
#
# Nhiệm vụ:
#   Nhận một batch raw records (list of dict) từ TcpIngestor,
#   thực hiện toàn bộ bước biến đổi dữ liệu trước khi ghi vào DuckDB:
#
#   1. validate()        — Lọc bỏ record thiếu field hoặc giá trị ngoài ngưỡng
#   2. _compute_h3()     — Tính H3 index (resolution 9) từ lat/lon
#   3. _check_violation()— Đánh dấu is_violation nếu H3 cell nằm trong vùng cấm
#   4. _assign_trip_id() — Gán trip_id dựa theo logic khoảng cách thời gian 6h
#
# Input:  list[dict]      (raw JSON records từ simulator)
# Output: polars.DataFrame (đã có đủ cột để INSERT vào raw_vms)
#
# Coding rules:
#   - Bắt buộc dùng Polars, KHÔNG dùng pandas
#   - Không dùng vòng lặp Python để xử lý từng row — dùng Polars expressions
# =============================================================================

from datetime import datetime, timezone, timedelta
from typing import Any
import polars as pl
import h3

import config


class VmsTransformer:
    """Validate và transform một batch VMS records thành Polars DataFrame."""

    def __init__(self, restricted_zones: set[str]) -> None:
        # Dict lưu trạng thái chuyến đi của từng tàu giữa các batch
        # {mmsi: {"last_ts": datetime, "trip_id": str}}
        self._vessel_state: dict[int, dict[str, Any]] = {}
        self._restricted_zones = restricted_zones

    # ── Public API ────────────────────────────────────────────────────────────

    def process(self, records: list[dict]) -> pl.DataFrame | None:
        """
        Xử lý toàn bộ một batch records.
        Trả về DataFrame sẵn sàng để ghi, hoặc None nếu batch rỗng sau validate.
        """
        df = self._validate(records)
        if df.is_empty():
            return None

        df = self._compute_h3(df)
        df = self._check_violation(df)
        df = self._assign_trip_id(df)
        return df

    # ── Bước 1: Validate ──────────────────────────────────────────────────────

    def _validate(self, records: list[dict]) -> pl.DataFrame:
        """
        Chuyển list[dict] thành DataFrame, lọc bỏ các record không hợp lệ.

        Quy tắc (wire-protocol.md § Validation Rules):
          - Các field bắt buộc phải có: mmsi, timestamp, lat, lon, speed
          - lat trong [-90, 90], lon trong [-180, 180]
          - speed trong [0, 50] knots
          - timestamp phải parse được sang datetime

        TODO: Implement validation logic ở đây
        """
        raise NotImplementedError

    # ── Bước 2: Tính H3 index ─────────────────────────────────────────────────

    def _compute_h3(self, df: pl.DataFrame) -> pl.DataFrame:
        """
        Thêm cột h3_index (VARCHAR) vào DataFrame.
        Dùng h3.latlng_to_cell(lat, lon, resolution) cho mỗi row.

        Gợi ý: Dùng pl.Series từ list comprehension hoặc map_elements,
        sau đó df.with_columns(...)

        TODO: Implement ở đây
        """
        raise NotImplementedError

    # ── Bước 3: Kiểm tra vùng cấm ────────────────────────────────────────────

    def _check_violation(self, df: pl.DataFrame) -> pl.DataFrame:
        """
        Thêm cột is_violation (BOOLEAN).
        True nếu h3_index của row nằm trong self._restricted_zones.

        Gợi ý: pl.col("h3_index").is_in([...])

        TODO: Implement ở đây
        """
        raise NotImplementedError

    # ── Bước 4: Gán trip_id ───────────────────────────────────────────────────

    def _assign_trip_id(self, df: pl.DataFrame) -> pl.DataFrame:
        """
        Thêm cột trip_id (VARCHAR) cho từng row.

        Logic:
          - Với mỗi mmsi, so sánh timestamp hiện tại với last_timestamp đã lưu
          - Nếu chênh lệch > TRIP_GAP_HOURS (6h) hoặc tàu chưa có record:
              → Tạo trip_id mới (gợi ý: f"{mmsi}_{timestamp_unix}")
          - Ngược lại: giữ nguyên trip_id cũ
          - Cập nhật self._vessel_state sau mỗi row

        Lưu ý: Batch có thể chứa nhiều row của cùng 1 tàu theo thứ tự thời gian.
        Cần xử lý từng mmsi theo đúng thứ tự timestamp.

        TODO: Implement ở đây
        """
        raise NotImplementedError
