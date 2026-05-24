"""layers.py — Xây dựng các pydeck Layer cho bản đồ."""

import math

import pandas as pd
import pydeck as pdk

import config
import queries


def _b(v) -> bool:
    """Chuyển giá trị có thể là pandas.NA/None sang bool an toàn."""
    try:
        return bool(v)
    except (TypeError, ValueError):
        return False


def _na(v):
    """Chuyển NaN/NA (từ LEFT JOIN miss) sang None để dict không chứa float nan."""
    try:
        return None if pd.isna(v) else v
    except (TypeError, ValueError):
        return v


def _arrow_end(lat: float, lon: float, heading: int) -> list[float]:
    """Tính điểm đầu mũi tên từ heading; trả về gốc nếu heading=511."""
    if heading == 511:
        return [lon, lat]
    rad = math.radians(heading)
    return [
        lon + config.ARROW_LEN_DEG * math.sin(rad),
        lat + config.ARROW_LEN_DEG * math.cos(rad),
    ]


def prepare_vessel_data(df_raw: pd.DataFrame) -> tuple[list[dict], list[dict]]:
    """Chuyển DataFrame sang vessels list và arrow_data list."""
    vessels: list[dict] = []
    arrow_data: list[dict] = []
    seen_positions: dict[tuple[float, float], int] = {}
    for _, row in df_raw.iterrows():
        lat = float(row["lat"])
        lon = float(row["lon"])
        heading = int(row["heading"]) if pd.notna(row["heading"]) else 511
        h3_index = row.get("h3_index")
        h3_text = str(h3_index) if pd.notna(h3_index) and str(h3_index) else "N/A"
        status  = queries._resolve_status({
            "is_outside_zone": _b(row.get("is_outside_zone")),
            "is_violation":    _b(row.get("is_violation")),
            "is_fishing":      _b(row.get("is_fishing")),
            "nav_status":      int(row.get("nav_status", 0)),
            "speed":           float(row.get("speed") or 0),
        })
        pos_key = (round(lat, 4), round(lon, 4))
        pos_idx = seen_positions.get(pos_key, 0)
        seen_positions[pos_key] = pos_idx + 1

        # Nhiều tàu demo bắt đầu cùng một cảng nên chồng đúng một pixel.
        # Chỉ tách vị trí render, không thay đổi lat/lon thật trong DB/tooltip.
        if pos_idx:
            angle = (pos_idx * 137.508) % 360.0
            radius = 0.004 + 0.002 * (pos_idx % 4)
            display_lat = lat + radius * math.cos(math.radians(angle))
            display_lon = lon + radius * math.sin(math.radians(angle))
        else:
            display_lat = lat
            display_lon = lon

        vessels.append({
            "mmsi":            int(row["mmsi"]),
            "lat":             lat,
            "lon":             lon,
            "display_lat":     display_lat,
            "display_lon":     display_lon,
            "speed":           round(float(row["speed"]), 1),
            "heading":         heading,
            "nav_status":      int(row.get("nav_status", 0)),
            "is_fishing":      _b(row.get("is_fishing")),
            "is_violation":    _b(row.get("is_violation")),
            "is_outside_zone": _b(row.get("is_outside_zone")),
            "h3_index":        h3_text,
            "timestamp":       str(row["timestamp"])[:19].replace("T", " "),
            "status":          status,
            "color":           config.STATUS_COLOR[status],
            # registry fields — _na() converts LEFT JOIN NaN miss → None
            "vessel_class":    _na(row.get("vessel_class")),
            "length_m":        _na(row.get("length_m")),
            "engine_power_kw": _na(row.get("engine_power_kw")),
            "tonnage_gt":      _na(row.get("tonnage_gt")),
            "active_hours":    _na(row.get("active_hours")),
            "fishing_hours":   _na(row.get("fishing_hours")),
        })
        arrow_data.append({
            "src": [display_lon, display_lat],
            "dst": _arrow_end(display_lat, display_lon, heading),
        })
    return vessels, arrow_data


def build_vessel_layer(vessels: list[dict]) -> pdk.Layer:
    return pdk.Layer(
        "ScatterplotLayer",
        id="vessels",
        data=vessels,
        get_position="[display_lon, display_lat]",
        get_fill_color="color",
        get_line_color=[20, 30, 45, 200],
        get_radius=3000,
        radius_min_pixels=4,
        radius_max_pixels=9,
        line_width_min_pixels=1,
        pickable=True,
        stroked=True,
        filled=True,
        auto_highlight=True,
        highlight_color=[255, 230, 100, 200],
    )


def build_selected_ring(sel_vessel: dict) -> pdk.Layer:
    return pdk.Layer(
        "ScatterplotLayer",
        id="vessel_ring",
        data=[sel_vessel],
        get_position="[display_lon, display_lat]",
        get_fill_color=[0, 0, 0, 0],
        get_line_color=[30, 30, 30, 200],
        get_radius=5000,
        radius_min_pixels=7,
        radius_max_pixels=13,
        pickable=False,
        stroked=True,
        filled=True,
        line_width_min_pixels=2,
    )


def prepare_vessel_trail_data(df_trail: pd.DataFrame) -> tuple[list[dict], list[dict]]:
    """Chuyển lịch sử vị trí thành path và điểm cũ cho tàu đang chọn."""
    if df_trail.empty:
        return [], []

    has_viol_col = "is_violation" in df_trail.columns
    trail_points: list[dict] = []
    any_violation = False
    total = max(len(df_trail) - 1, 1)
    for idx, row in enumerate(df_trail.itertuples(index=False)):
        alpha = int(45 + 140 * idx / total)
        is_viol = _b(getattr(row, "is_violation", False)) if has_viol_col else False
        if is_viol:
            any_violation = True
        base = [200, 40, 40] if is_viol else [25, 95, 170]
        trail_points.append({
            "lon": float(row.lon),
            "lat": float(row.lat),
            "timestamp": str(row.timestamp)[:19].replace("T", " "),
            "speed": round(float(row.speed or 0), 1),
            "color": base + [alpha],
        })

    path = [[p["lon"], p["lat"]] for p in trail_points]
    if len(path) >= 2:
        path_color = [200, 40, 40, 190] if any_violation else [25, 95, 170, 190]
        trail_path = [{"path": path, "color": path_color}]
    else:
        trail_path = []
    return trail_path, trail_points


def build_selected_trail_layer(trail_path: list[dict]) -> pdk.Layer | None:
    if not trail_path:
        return None
    return pdk.Layer(
        "PathLayer",
        id="selected_vessel_trail",
        data=trail_path,
        get_path="path",
        get_color="color",
        get_width=900,
        width_min_pixels=2,
        width_max_pixels=4,
        pickable=False,
        joint_rounded=True,
        cap_rounded=True,
    )


def build_trail_points_layer(trail_points: list[dict]) -> pdk.Layer | None:
    if not trail_points:
        return None
    return pdk.Layer(
        "ScatterplotLayer",
        id="selected_vessel_trail_points",
        data=trail_points,
        get_position="[lon, lat]",
        get_fill_color="color",
        get_line_color=[255, 255, 255, 120],
        get_radius=1600,
        radius_min_pixels=2,
        radius_max_pixels=5,
        pickable=False,
        stroked=True,
        filled=True,
        line_width_min_pixels=1,
    )


def build_eez_layer(eez_paths: list[dict]) -> pdk.Layer:
    return pdk.Layer(
        "PathLayer",
        id="eez",
        data=eez_paths,
        get_path="path",
        get_color=[220, 160, 20, 180],
        get_width=1200,
        width_min_pixels=1,
        width_max_pixels=2,
        pickable=False,
        joint_rounded=True,
        cap_rounded=True,
    )


def build_heading_layer(arrow_data: list[dict]) -> pdk.Layer:
    return pdk.Layer(
        "LineLayer",
        id="headings",
        data=arrow_data,
        get_source_position="src",
        get_target_position="dst",
        get_color=[40, 40, 40, 120],
        get_width=1,
        width_min_pixels=1,
        pickable=False,
    )


def build_h3_density_layer(df_raw: pd.DataFrame) -> pdk.Layer | None:
    """ELT H3 res-7 density cho các tàu đang đánh bắt. None nếu không có data."""
    try:
        if "h3_index" not in df_raw.columns:
            return None
        fishing_rows = df_raw[df_raw["is_fishing"] == True]
        if fishing_rows.empty:
            return None
        counts: dict[str, int] = {}
        for _, r in fishing_rows.iterrows():
            raw_cell = r.get("h3_index")
            if pd.isna(raw_cell) or not str(raw_cell):
                continue
            cell = str(raw_cell)
            counts[cell] = counts.get(cell, 0) + 1
        if not counts:
            return None
        max_cnt = max(counts.values())
        h3_data = [
            {
                "hex_id": cell,
                "color":  [210, 80, 20, int(255 * 0.25 + 255 * 0.35 * cnt / max_cnt)],
            }
            for cell, cnt in counts.items()
        ]
        return pdk.Layer(
            "H3HexagonLayer",
            id="h3_density",
            data=h3_data,
            get_hexagon="hex_id",
            get_fill_color="color",
            extruded=False,
            filled=True,
            stroked=False,
            opacity=0.4,
            pickable=False,
        )
    except Exception:
        return None


def build_restricted_zones_layer(zone_cells: set[str]) -> pdk.Layer | None:
    """H3 overlay đỏ cho các ô vùng cấm. None nếu chưa có zone nào."""
    if not zone_cells:
        return None
    data = [{"hex_id": cell} for cell in zone_cells]
    return pdk.Layer(
        "H3HexagonLayer",
        id="restricted_zones",
        data=data,
        get_hexagon="hex_id",
        get_fill_color=[220, 40, 40, 46],
        get_line_color=[220, 40, 40, 80],
        extruded=False,
        filled=True,
        stroked=False,
        line_width_min_pixels=0,
        opacity=1.0,
        pickable=False,
    )
