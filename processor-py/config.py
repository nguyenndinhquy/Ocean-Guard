# =============================================================================
# config.py — Cấu hình toàn bộ processor
#
# Nhiệm vụ:
#   Tập trung tất cả hằng số và tham số cấu hình vào 1 chỗ duy nhất.
#   Các module khác import từ đây, không hardcode giá trị rải rác.
# =============================================================================

import os

# ── Kết nối TCP ───────────────────────────────────────────────────────────────
HOST = "0.0.0.0"
PORT = 5000

# ── DuckDB ────────────────────────────────────────────────────────────────────
# Đường dẫn tương đối từ thư mục processor-py/
DB_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "db", "ocean_guard.db")

# ── Batching ──────────────────────────────────────────────────────────────────
# Ghi vào DB khi đủ BATCH_SIZE bản ghi HOẶC hết BATCH_TIMEOUT_SECS giây
BATCH_SIZE         = 100
BATCH_TIMEOUT_SECS = 5

# ── H3 Geofencing ─────────────────────────────────────────────────────────────
H3_RESOLUTION = 9

# Tập hợp H3 index (resolution 9) được coi là vùng cấm.
# TODO: Thêm các H3 cell thực tế tương ứng với vùng biển cấm (Hoàng Sa, Trường Sa...)
# Ví dụ cách tính: import h3; h3.geo_to_h3(lat, lon, 9)
RESTRICTED_ZONES: set[str] = set()

# ── Trip Logic ────────────────────────────────────────────────────────────────
# Nếu tàu không có tín hiệu quá TRIP_GAP_HOURS → bắt đầu chuyến đi mới
TRIP_GAP_HOURS = 6
