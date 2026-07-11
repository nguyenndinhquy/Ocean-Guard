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

import h3

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ── Đường dẫn DuckDB ──────────────────────────────────────────────────────────
DB_PATH    = os.path.join(_ROOT, "data", "db", "ocean_guard.db")
ZONES_JSON = os.path.join(_ROOT, "data", "seeds", "restricted_zones_h3.json")

# ── Dữ liệu AIS lịch sử 2024 ─────────────────────────────────────────────────
AIS_2024_PARQUET     = os.path.join(_ROOT, "data", "seeds", "Data_AIS_VN_2024_Filtered.parquet")
VESSELS_VN_PARQUET   = os.path.join(_ROOT, "data", "seeds", "Data_Vessels_VN_Filtered.parquet")

# ── Bản đồ — marker / heading render ─────────────────────────────────────────
ARROW_LEN_DEG = 0.06        # ~6 km — độ dài mũi tên hướng đi trên bản đồ

# Marker tàu live (ScatterplotLayer radius tính bằng mét + clamp pixel)
VESSEL_MARKER_RADIUS_M = 3000
VESSEL_MARKER_MIN_PX   = 4
VESSEL_MARKER_MAX_PX   = 9

# Ring quanh tàu đang chọn
SELECTED_RING_RADIUS_M = 5000
SELECTED_RING_MIN_PX   = 7
SELECTED_RING_MAX_PX   = 13

# Điểm trail (lịch sử tàu đang chọn) và điểm timeline (map source)
TRAIL_POINT_RADIUS_M   = 2200
TRAIL_POINT_MIN_PX     = 3
TRAIL_POINT_MAX_PX     = 8
# Điểm cảnh báo vùng (zone_events, msg_type=99)
ZONE_EVENT_RADIUS_M = 2800
ZONE_EVENT_MIN_PX   = 4
ZONE_EVENT_MAX_PX   = 10

# ── Overlap / jitter (chỉ tách marker ở tầng render, không sửa lat/lon thật) ──
OVERLAP_DECIMAL_PRECISION = 4       # gom marker trùng theo lat/lon làm tròn 4 chữ số
OVERLAP_JITTER_BASE_DEG   = 0.004   # bán kính jitter tối thiểu (~440 m)
OVERLAP_JITTER_STEP_DEG   = 0.002   # bước tăng bán kính theo số tàu trùng
OVERLAP_JITTER_GOLDEN_ANGLE = 137.508  # góc vàng — phân bố marker đều quanh tâm

# ── Trail / timeline visual ───────────────────────────────────────────────────
TRAIL_ALPHA_MIN      = 45           # độ mờ điểm trail cũ nhất
TRAIL_ALPHA_MAX      = 185          # độ mờ điểm trail mới nhất
TRAIL_PATH_WIDTH_M   = 900
TRAIL_PATH_MIN_PX    = 2
TRAIL_PATH_MAX_PX    = 4
TRAIL_LABEL_MAX      = 24           # số nhãn thời gian tối đa trên map (subsample)
TRAIL_LABEL_SIZE     = 11           # px
TRAIL_LABEL_COLOR    = [20, 40, 70, 220]
TRAIL_LABEL_OFFSET_Y = -12          # pixel offset nhãn (lên trên chấm)
# ── Status behavior (priority + threshold cho phân loại trạng thái) ───────────
STATUS_PRIORITY: tuple[str, ...] = (
    "Outside Zone",
    "IUU Suspect",
    "Fishing",
    "Anchored",
    "Underway",
)
ANCHOR_SPEED_THRESHOLD_KN = 0.5     # dưới ngưỡng này coi như neo đậu
ACTIVE_SPEED_THRESHOLD_KN = 0.3     # ngưỡng "đang hoạt động" (đồng bộ live summary)
STATUS_FALLBACK = "Underway"        # status mặc định nếu không khớp config

# ── Màu sắc trạng thái tàu (RGB) ─────────────────────────────────────────────
STATUS_COLOR: dict[str, list[int]] = {
    "Underway":     [55,  138, 221],
    "Fishing":      [216,  90,  48],
    "IUU Suspect":  [226,  75,  74],
    "Anchored":     [136, 135, 128],
    "Outside Zone": [149,  74, 214],   # tím — ngoài vùng giám sát VN
}

# ── Nhãn trạng thái tiếng Việt (key nội bộ giữ tiếng Anh để lọc/màu) ─────────
STATUS_LABEL_VI: dict[str, str] = {
    "Underway":     "Đang di chuyển",
    "Fishing":      "Đang đánh bắt",
    "IUU Suspect":  "Nghi vấn IUU",
    "Anchored":     "Neo đậu",
    "Outside Zone": "Ngoài vùng",
}

# ── Nhãn loại tàu tiếng Việt (dùng format_func trong selectbox) ───────────────
VESSEL_CLASS_LABEL_VI: dict[str, str] = {
    "All":                 "Tất cả",
    "dredge_fishing":      "Đánh bắt cào",
    "drifting_longlines":  "Nghề câu giăng",
    "fishing":             "Đánh bắt cá",
    "fixed_gear":          "Ngư cụ cố định",
    "other_purse_seines":  "Lưới vây",
    "pole_and_line":       "Câu cần",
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

# ── Legend bản đồ: đồng bộ màu với geo_layers + STATUS_HEX ──────────────
# Màu ranh giới khớp chính xác với geo_layers.build_geo_boundary_layers specs
BOUNDARY_LEGEND: dict[str, str] = {
    "EEZ 200 hải lý":           "#F0B400",
    "Lãnh hải 12 hải lý":       "#00A0C8",
    "Vùng tiếp giáp 24 hải lý": "#50C878",
    "Nội thủy":                 "#64B4FF",
}
EXTRA_LEGEND: dict[str, str] = {
    "Vùng cấm đánh bắt": "#DC3C28",
    "Sự kiện vào vùng":  "#28AA5A",
    "Sự kiện ra vùng":   "#E17828",
}

# ── Vùng cấm H3 ──────────────────────────────────────────────────────────────
# Violation checking sử dụng res-9 (~0.5 km) từ RESTRICTED_ZONE_CELLS.
# Map display dùng res-7 (~5.4 km²/hex) để tránh gửi hàng triệu cell qua WebSocket.
_MAP_DISPLAY_RESOLUTION = 6  # ~7× ít cell hơn res-7; đủ mịn ở zoom 5–8 của dashboard

_ZONE_COLORS: dict[str, list[int]] = {
    "Vinh_Bac_Bo": [220, 60, 40, 18],   # alpha 18 = mờ khi zoom out
    "Hoang_Sa":    [200, 80, 20, 18],
    "Truong_Sa":   [180, 40, 60, 18],
}

# Alpha hiển thị vùng cấm trên map. Ghi đè alpha gốc trong JSON metadata
# (thường ~55, quá mờ khi zoom toàn cảnh) để hexagon dễ thấy hơn.
RESTRICTED_ZONE_DISPLAY_ALPHA = 90

def _load_zones() -> tuple[list[dict], set[str]]:
    try:
        with open(ZONES_JSON, encoding="utf-8") as f:
            data = json.load(f)
        zones: dict[str, list[str]] = data.get("zones", {})
        # Metadata từ script generate (có zone_name tiếng Việt + color chính xác).
        # Nếu JSON cũ chưa có zone_metadata thì fallback sang _ZONE_COLORS.
        zone_meta: dict[str, dict] = data.get("zone_metadata", {})
        records: list[dict] = []
        for zone_id, cells in zones.items():
            meta     = zone_meta.get(zone_id, {})
            display  = meta.get("zone_name") or zone_id.replace("_", " ")
            color    = meta.get("color") or _ZONE_COLORS.get(zone_id, [200, 40, 40, 55])
            # Ép alpha hiển thị (alpha gốc ~55 quá mờ khi zoom toàn cảnh).
            color    = [color[0], color[1], color[2], RESTRICTED_ZONE_DISPLAY_ALPHA]
            # Coarsen res-9 cells → _MAP_DISPLAY_RESOLUTION để tránh gửi hàng triệu
            # hex qua WebSocket (Trường Sa ở res-9 ≈ 1.5 M cell → 352 MB; res-7 → 38 K cell → 7 MB).
            # Violation check vẫn dùng cell_set res-9 bên dưới — không ảnh hưởng.
            seen: set[str] = set()
            for hex_id in cells:
                display_cell = h3.cell_to_parent(hex_id, _MAP_DISPLAY_RESOLUTION)
                if display_cell in seen:
                    continue
                seen.add(display_cell)
                records.append({
                    "hex_id":        display_cell,
                    "zone_name":     zone_id,
                    "zone_display":  display,
                    "zone_type":     "restricted",
                    "color":         color,
                    "tooltip_title": display,
                    "tooltip_line1": "Vùng cấm đánh bắt",
                    "tooltip_line2": "",
                    "tooltip_time":  "",
                })
        cell_set = set(data.get("all_cells", []))  # res-9, dùng cho violation check
        return records, cell_set
    except FileNotFoundError:
        return [], set()

RESTRICTED_ZONE_RECORDS: list[dict]
RESTRICTED_ZONE_CELLS:   set[str]
RESTRICTED_ZONE_RECORDS, RESTRICTED_ZONE_CELLS = _load_zones()
