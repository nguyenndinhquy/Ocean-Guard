"""
Vietnam maritime zones — UNCLOS distance-based classification.

Các vùng biển theo UNCLOS, tính từ đường cơ sở (baseline) của Việt Nam:
  Nội thủy            — phía trong đường cơ sở
  Lãnh hải            — 0–12 hải lý
  Vùng tiếp giáp      — 12–24 hải lý
  EEZ                 — 12–200 hải lý (Vùng Đặc quyền Kinh tế)
  Vùng biển quốc tế   — ngoài 200 hải lý

Dữ liệu ranh giới: data/geo/eez/*.gpkg (Marine Regions)
Phân loại: H3 resolution-5 (~53 km/edge); centroid của mỗi ô xác định vùng.
"""

import os

import h3
import pandas as pd
from shapely.geometry import Point
from shapely.ops import unary_union

_EEZ_DIR = os.path.join(os.path.dirname(__file__), "..", "data", "geo", "eez")

RESOLUTION = 5  # H3 res-5, edge ~53 km

# Bounding box bao phủ toàn bộ Biển Đông + Vịnh Bắc Bộ + Vịnh Thái Lan
SEA_EXTENT = {
    "type": "Polygon",
    "coordinates": [[
        [99.0,  3.0], [122.0,  3.0],
        [122.0, 22.5], [99.0,  22.5],
        [99.0,  3.0],
    ]],
}

# Thứ tự: nhỏ nhất → lớn nhất  (kiểm tra nhỏ trước, khớp đầu tiên = vùng cụ thể nhất)
_ZONE_FILES = [
    (
        "internal_waters",
        "eez_internal_waters_v4.gpkg",
        "Nội thủy",
        [80, 200, 255, 140],
    ),
    (
        "territorial_sea",
        "eez_12nm_v4.gpkg",
        "Lãnh hải (0–12 hải lý)",
        [0, 220, 255, 110],
    ),
    (
        "contiguous_zone",
        "eez_24nm_v4.gpkg",
        "Vùng tiếp giáp (12–24 hải lý)",
        [100, 230, 150, 100],
    ),
    (
        "eez",
        "eez_v12.gpkg",
        "Vùng Đặc quyền Kinh tế (12–200 hl)",
        [30, 144, 255, 80],
    ),
]

_OPEN_SEA_COLOR = [20, 80, 160, 50]

# ── Legend cho sidebar ────────────────────────────────────────────────────────
LEGEND = {
    "internal_waters": {"label": "Nội thủy",                           "color": "#50C8FF"},
    "territorial_sea": {"label": "Lãnh hải (0–12 hải lý)",             "color": "#00DCFF"},
    "contiguous_zone": {"label": "Vùng tiếp giáp (12–24 hải lý)",      "color": "#64E696"},
    "eez":             {"label": "Vùng Đặc quyền Kinh tế (12–200 hl)", "color": "#1E90FF"},
    # open_sea không render hex overlay — dùng màu nền bản đồ thay thế
}


def _load_vn_shape(filepath: str):
    """Load hình học vùng biển Việt Nam từ geopackage. Trả về None nếu lỗi."""
    try:
        import geopandas as gpd
        gdf = gpd.read_file(filepath)
        # Tìm cột xác định chủ quyền/lãnh thổ
        col = next(
            (c for c in ["SOVEREIGN1", "TERRITORY1", "sovereign1", "territory1"]
             if c in gdf.columns),
            None,
        )
        if col is None:
            return None
        vn = gdf[gdf[col].str.contains("Vietnam", na=False)]
        if vn.empty:
            return None
        return unary_union(list(vn.geometry))
    except Exception as exc:
        print(f"[zones] Cannot load {filepath}: {exc}")
        return None


def build_zone_hex_df() -> pd.DataFrame:
    """
    Phân loại từng H3 res-5 hex theo vùng biển UNCLOS.

    Chiến lược: kiểm tra từ vùng nhỏ nhất (nội thủy) → lớn nhất (EEZ).
    Khớp đầu tiên = vùng cụ thể nhất được gán cho ô đó.
    Ô ngoài tất cả vùng → Vùng biển quốc tế.

    Returns DataFrame: hex_id, zone_name, zone_type, color.
    """
    # Tải hình học một lần, theo thứ tự nhỏ → lớn
    zone_shapes = [
        (
            zone_type,
            label,
            color,
            _load_vn_shape(os.path.join(_EEZ_DIR, fname)),
        )
        for zone_type, fname, label, color in _ZONE_FILES
    ]

    all_hexes = h3.geo_to_cells(SEA_EXTENT, RESOLUTION)

    rows = []
    for hx in all_hexes:
        lat, lon = h3.cell_to_latlng(hx)
        pt = Point(lon, lat)

        matched_type  = None
        matched_name  = None
        matched_color = None

        for zt, zname, zcolor, zshape in zone_shapes:
            if zshape is not None and zshape.contains(pt):
                matched_type  = zt
                matched_name  = zname
                matched_color = zcolor
                break  # vùng nhỏ nhất khớp đầu tiên

        # Chỉ giữ lại hex nằm trong vùng biển UNCLOS của Việt Nam.
        # Hex ngoài EEZ (open_sea) bị bỏ — tránh tô màu lên đất liền nước khác;
        # vùng biển quốc tế được thể hiện qua màu nền bản đồ (không cần hex overlay).
        if matched_type is None:
            continue

        rows.append({
            "hex_id":    hx,
            "zone_name": matched_name,
            "zone_type": matched_type,
            "color":     matched_color,
        })

    return pd.DataFrame(rows)
