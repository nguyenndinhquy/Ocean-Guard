"""
Vietnam maritime fishing zone definitions.
Fills the FULL sea extent (Biển Đông + Vịnh Bắc Bộ + Vịnh Thái Lan)
with H3 resolution-5 hexagons (~53 km edge), then classifies each hex
by which named zone its centroid falls in.

Requires: h3>=3.7.6, shapely
"""

import h3
import pandas as pd
from shapely.geometry import shape, Point

RESOLUTION = 5  # edge ~53 km

# ── Full sea bounding box ────────────────────────────────────────────────────
# Covers: Vịnh Bắc Bộ, Biển Đông, Vịnh Thái Lan, eo Malacca (phần phía Bắc)
# Lat: 3°N – 22.5°N  |  Lon: 99°E – 122°E
SEA_EXTENT = {
    "type": "Polygon",
    "coordinates": [[
        [99.0,  3.0], [122.0,  3.0],
        [122.0, 22.5], [99.0, 22.5],
        [99.0,  3.0],
    ]],
}

# ── Named fishing / exploitation zones ──────────────────────────────────────
# polygon coords: [[lon, lat], ...] — closed ring
# Vietnam EEZ approximate outer boundary (~200 nm from coast)
# Listed LAST so specific zones above take priority during hex classification.
EEZ_POLYGON = [
    [108.0,  21.47],  # Móng Cái – China border (Gulf of Tonkin)
    [108.5,  20.5 ],  # Gulf of Tonkin – equidistance line with China
    [108.8,  19.5 ],
    [108.5,  18.3 ],
    [109.2,  17.5 ],  # Pivot east into open East Sea
    [111.5,  16.0 ],
    [113.0,  14.5 ],
    [114.5,  12.5 ],
    [115.0,  11.0 ],  # Easternmost EEZ (~200 nm from central coast)
    [114.0,   9.5 ],
    [112.0,   8.0 ],
    [110.0,   7.5 ],
    [108.0,   7.0 ],
    [106.5,   6.5 ],  # Southernmost point
    # Gulf of Thailand outer boundary
    [104.5,   7.0 ],
    [103.0,   8.0 ],
    [101.5,   9.0 ],
    [101.0,  10.0 ],
    [100.8,  11.0 ],
    [101.5,  11.8 ],
    [103.0,  11.5 ],
    [104.0,  10.8 ],  # Hà Tiên – Cambodia border
    # Vietnam coastline (simplified, northward)
    [104.7,   9.5 ],  # Cà Mau peninsula
    [105.0,  10.5 ],
    [106.0,  12.0 ],
    [107.0,  14.0 ],
    [107.5,  16.0 ],
    [107.0,  18.0 ],
    [107.0,  20.0 ],
    [107.7,  21.0 ],
    [108.0,  21.47],  # close ring
]

ZONES = [
    {
        "name": "Vịnh Bắc Bộ",
        "type": "authorized",
        "color": [0, 230, 118, 120],
        "polygon": [
            [107.0, 21.5], [109.5, 21.5], [109.5, 18.0],
            [108.0, 17.0], [106.5, 17.0], [106.0, 18.5],
            [107.0, 21.5],
        ],
    },
    {
        "name": "Biển Đông - Trung Bộ",
        "type": "authorized",
        "color": [0, 200, 255, 120],
        "polygon": [
            [109.5, 17.0], [116.0, 15.5], [114.5, 11.0],
            [110.5, 10.5], [109.0, 12.5], [109.5, 17.0],
        ],
    },
    {
        "name": "Vùng biển Đông Nam Bộ",
        "type": "exploitation",
        "color": [255, 214, 0, 120],
        "polygon": [
            [107.5, 11.0], [113.5, 9.5], [112.0, 6.5],
            [104.5,  7.5], [105.5, 10.0], [107.5, 11.0],
        ],
    },
    {
        "name": "Vịnh Thái Lan",
        "type": "exploitation",
        "color": [255, 160, 20, 120],
        "polygon": [
            [100.5, 11.5], [104.5, 11.5], [104.0, 8.0],
            [101.0,  8.5], [100.0, 10.0], [100.5, 11.5],
        ],
    },
    {
        "name": "Vùng giáp ranh - Bắc Bộ",
        "type": "restricted",
        "color": [255, 60, 60, 120],
        "polygon": [
            [109.5, 21.5], [110.5, 21.5], [110.5, 20.0],
            [109.5, 20.0], [109.5, 21.5],
        ],
    },
    # EEZ must be last — it is the outer envelope that contains all zones above.
    {
        "name": "Vùng Đặc quyền Kinh tế Việt Nam (EEZ)",
        "type": "eez",
        "color": [30, 144, 255, 80],
        "polygon": EEZ_POLYGON,
    },
]

# Default color for open-sea hexes not inside any named zone
_OPEN_SEA_COLOR = [20, 80, 160, 50]

# ── Legend (for sidebar) ─────────────────────────────────────────────────────
LEGEND = {
    "authorized":   {"label": "Vùng được phép khai thác",       "color": "#00E676"},
    "exploitation": {"label": "Khu vực khai thác trọng điểm",   "color": "#FFD600"},
    "restricted":   {"label": "Vùng hạn chế / giáp ranh",       "color": "#FF3C3C"},
    "eez":          {"label": "Vùng Đặc quyền Kinh tế (EEZ)",   "color": "#1E90FF"},
    "open_sea":     {"label": "Vùng biển quốc tế",              "color": "#1450A0"},
}


def build_zone_hex_df() -> pd.DataFrame:
    """
    1. Polyfill toàn bộ SEA_EXTENT bằng H3 res-5 hexagons.
    2. Với mỗi hex, kiểm tra centroid có nằm trong zone nào không.
    3. Trả về DataFrame gồm: hex_id, zone_name, zone_type, color.
    """
    # Step 1 — generate all hexes inside bounding box
    all_hexes = h3.geo_to_cells(SEA_EXTENT, RESOLUTION)

    # Step 2 — pre-build shapely polygons for fast containment tests
    zone_shapes = [
        (z, shape({"type": "Polygon", "coordinates": [z["polygon"]]}))
        for z in ZONES
    ]

    # Step 3 — classify each hex
    rows = []
    for hx in all_hexes:
        lat, lon = h3.cell_to_latlng(hx)   # centroid of the hex cell
        pt = Point(lon, lat)

        zone_name = "Vùng biển mở"
        zone_type = "open_sea"
        color     = _OPEN_SEA_COLOR

        for zone, poly in zone_shapes:
            if poly.contains(pt):
                zone_name = zone["name"]
                zone_type = zone["type"]
                color     = zone["color"]
                break

        rows.append({
            "hex_id":    hx,
            "zone_name": zone_name,
            "zone_type": zone_type,
            "color":     color,
        })

    return pd.DataFrame(rows)
