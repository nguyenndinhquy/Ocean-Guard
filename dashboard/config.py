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
import json

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ── Đường dẫn DuckDB ──────────────────────────────────────────────────────────
DB_PATH    = os.path.join(_ROOT, "data", "db", "ocean_guard.db")
ZONES_JSON = os.path.join(_ROOT, "data", "seeds", "restricted_zones_h3.json")

# ── Bản đồ ────────────────────────────────────────────────────────────────────
ARROW_LEN_DEG = 0.06        # ~6 km — độ dài mũi tên hướng đi trên bản đồ
AUTO_REFRESH_MS = 5_000     # Tự động refresh dashboard mỗi 5 giây

# ── Màu sắc trạng thái tàu (RGB) ─────────────────────────────────────────────
STATUS_COLOR: dict[str, list[int]] = {
    "Underway":     [55,  138, 221],
    "Fishing":      [216,  90,  48],
    "IUU Suspect":  [226,  75,  74],
    "Anchored":     [136, 135, 128],
    "Outside Zone": [149,  74, 214],   # tím — ngoài vùng giám sát VN
}

# ── Màu HEX cho sidebar ───────────────────────────────────────────────────────
STATUS_HEX: dict[str, str] = {
    "Underway":     "#3789DD",
    "Fishing":      "#D85A30",
    "IUU Suspect":  "#E24B4A",
    "Anchored":     "#888780",
    "Outside Zone": "#9550D6",
}

# ── Màu nền badge ─────────────────────────────────────────────────────────────
STATUS_BG: dict[str, str] = {
    "Underway":     "#EBF3FD",
    "Fishing":      "#FDF0EB",
    "IUU Suspect":  "#FCEAEA",
    "Anchored":     "#F2F2F3",
    "Outside Zone": "#F3EEFA",
}

# ── Vùng cấm H3 (res-7, ~5km hex) ───────────────────────────────────────────
# 3 vùng: Vịnh Bắc Bộ + Hoàng Sa + Trường Sa
def _load_zones() -> set[str]:
    try:
        with open(ZONES_JSON, encoding="utf-8") as f:
            return set(json.load(f)["all_cells"])
    except FileNotFoundError:
        return set()

RESTRICTED_ZONES: set[str] = _load_zones()
