# =============================================================================
# config.py — Hằng số cấu hình Dashboard
#
# Nhiệm vụ:
#   Tập trung tất cả hằng số UI, màu sắc, và đường dẫn dữ liệu.
#   Các module khác import từ đây thay vì hardcode rải rác.
#
# Code hiện tại: main.py lines 59–73 (chuyển sang đây)
# =============================================================================

import os

# ── Đường dẫn DuckDB ──────────────────────────────────────────────────────────
DB_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "db", "ocean_guard.db")

# ── Bản đồ ────────────────────────────────────────────────────────────────────
ARROW_LEN_DEG = 0.06        # ~6 km — độ dài mũi tên hướng đi trên bản đồ
AUTO_REFRESH_MS = 5_000     # Tự động refresh dashboard mỗi 5 giây

# ── Màu sắc trạng thái tàu (RGB) ─────────────────────────────────────────────
STATUS_COLOR: dict[str, list[int]] = {
    "Underway":    [55,  138, 221],
    "Fishing":     [216,  90,  48],
    "IUU Suspect": [226,  75,  74],
    "Anchored":    [136, 135, 128],
}

# ── Màu HEX cho sidebar ───────────────────────────────────────────────────────
STATUS_HEX: dict[str, str] = {
    "Underway":    "#3789DD",
    "Fishing":     "#D85A30",
    "IUU Suspect": "#E24B4A",
    "Anchored":    "#888780",
}
