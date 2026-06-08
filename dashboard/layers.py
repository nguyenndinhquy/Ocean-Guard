"""layers.py — Xây dựng các pydeck Layer cho bản đồ."""

import math

import pandas as pd
import pydeck as pdk

import config
from formatters import mmsi_to_vessel_reg
from status import _safe_float, resolve_status, status_label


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
        activity_state = _na(row.get("activity_state"))
        is_fishing = (
            _b(row.get("is_fishing"))
            or str(activity_state or "") == "suspected_fishing"
        )
        status  = resolve_status({
            "is_outside_zone": _b(row.get("is_outside_zone")),
            "is_violation":    _b(row.get("is_violation")),
            "is_fishing":      is_fishing,
            "nav_status":      int(row.get("nav_status", 0)),
            "speed":           _safe_float(row.get("speed")),
        })
        pos_key = (
            round(lat, config.OVERLAP_DECIMAL_PRECISION),
            round(lon, config.OVERLAP_DECIMAL_PRECISION),
        )
        pos_idx = seen_positions.get(pos_key, 0)
        seen_positions[pos_key] = pos_idx + 1

        # Nhiều tàu demo bắt đầu cùng một cảng nên chồng đúng một pixel.
        # Chỉ tách vị trí render, không thay đổi lat/lon thật trong DB/tooltip.
        if pos_idx:
            angle = (pos_idx * config.OVERLAP_JITTER_GOLDEN_ANGLE) % 360.0
            radius = config.OVERLAP_JITTER_BASE_DEG + config.OVERLAP_JITTER_STEP_DEG * (pos_idx % 4)
            display_lat = lat + radius * math.cos(math.radians(angle))
            display_lon = lon + radius * math.sin(math.radians(angle))
        else:
            display_lat = lat
            display_lon = lon

        is_viol     = _b(row.get("is_violation"))
        is_outside  = _b(row.get("is_outside_zone"))
        spd_rounded = round(_safe_float(row.get("speed")), 1)
        ts_fmt      = str(row["timestamp"])[:19].replace("T", " ")
        flag_parts  = []
        if is_viol:    flag_parts.append("Vi phạm")
        if is_outside: flag_parts.append("Ngoài vùng")
        flag_str   = " · ".join(flag_parts) if flag_parts else "Bình thường"
        vessel_reg = mmsi_to_vessel_reg(int(row["mmsi"]))
        vessels.append({
            "mmsi":            int(row["mmsi"]),
            "vessel_reg":      vessel_reg,
            "lat":             lat,
            "lon":             lon,
            "display_lat":     display_lat,
            "display_lon":     display_lon,
            "speed":           spd_rounded,
            "course":          _na(row.get("course")),
            "msg_type":        _na(row.get("msg_type")),
            "heading":         heading,
            "nav_status":      int(row.get("nav_status", 0)),
            "is_fishing":      is_fishing,
            "is_violation":    is_viol,
            "is_outside_zone": is_outside,
            "h3_index":        h3_text,
            "timestamp":       ts_fmt,
            "status":          status,
            "color":           config.STATUS_COLOR.get(status, config.STATUS_COLOR[config.STATUS_FALLBACK]),
            # registry fields — _na() converts LEFT JOIN NaN miss → None
            "vessel_class":    _na(row.get("vessel_class")),
            "length_m":        _na(row.get("length_m")),
            "engine_power_kw": _na(row.get("engine_power_kw")),
            "tonnage_gt":      _na(row.get("tonnage_gt")),
            "active_hours":    _na(row.get("active_hours")),
            "fishing_hours":   _na(row.get("fishing_hours")),
            # runtime static AIS (Type 5 / 24) — None khi chưa nhận message tĩnh
            "static_vessel_name": _na(row.get("static_vessel_name")),
            "static_call_sign":   _na(row.get("static_call_sign")),
            "static_ship_type":   _na(row.get("static_ship_type")),
            "static_destination": _na(row.get("static_destination")),
            "static_draught":     _na(row.get("static_draught")),
            # realtime analytics from processor-py/raw_vms
            "activity_state":       activity_state,
            "activity_label_vi":    _na(row.get("activity_label_vi")),
            "fishing_score":        _na(row.get("fishing_score")),
            "activity_confidence":  _na(row.get("activity_confidence")),
            "activity_reason":      _na(row.get("activity_reason")),
            "estimated_lat":        _na(row.get("estimated_lat")),
            "estimated_lon":        _na(row.get("estimated_lon")),
            "location_confidence":  _na(row.get("location_confidence")),
            "location_method":      _na(row.get("location_method")),
            "position_quality":     _na(row.get("position_quality")),
            "position_quality_label_vi": _na(row.get("position_quality_label_vi")),
            "location_warning":     _na(row.get("location_warning")),
            "zone_status":          _na(row.get("zone_status")),
            "zone_status_label_vi": _na(row.get("zone_status_label_vi")),
            "risk_level":           _na(row.get("risk_level")),
            "risk_label_vi":        _na(row.get("risk_label_vi")),
            "risk_reason":          _na(row.get("risk_reason")),
            "tooltip_title":   f"{vessel_reg} · {status_label(status)}",
            "tooltip_line1":   f"Tốc độ: {spd_rounded} kn  H3: {h3_text}",
            "tooltip_line2":   str(row.get("risk_label_vi") or flag_str),
            "tooltip_time":    ts_fmt,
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
        get_radius=config.VESSEL_MARKER_RADIUS_M,
        radius_min_pixels=config.VESSEL_MARKER_MIN_PX,
        radius_max_pixels=config.VESSEL_MARKER_MAX_PX,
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
        get_radius=config.SELECTED_RING_RADIUS_M,
        radius_min_pixels=config.SELECTED_RING_MIN_PX,
        radius_max_pixels=config.SELECTED_RING_MAX_PX,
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
    _alpha_span = config.TRAIL_ALPHA_MAX - config.TRAIL_ALPHA_MIN
    for idx, row in enumerate(df_trail.itertuples(index=False)):
        alpha = int(config.TRAIL_ALPHA_MIN + _alpha_span * idx / total)
        is_viol = _b(getattr(row, "is_violation", False)) if has_viol_col else False
        if is_viol:
            any_violation = True
        base = [200, 40, 40] if is_viol else [25, 95, 170]
        ts = str(row.timestamp)[:19].replace("T", " ")
        spd = round(_safe_float(getattr(row, "speed", None)), 1)
        trail_points.append({
            "lon":           float(row.lon),
            "lat":           float(row.lat),
            "timestamp":     ts,
            "speed":         spd,
            "color":         base + [alpha],
            "tooltip_title": "Điểm lộ trình",
            "tooltip_line1": f"Tốc độ: {spd} kn",
            "tooltip_line2": f"{'Vi phạm' if is_viol else 'Bình thường'}",
            "tooltip_time":  ts,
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
        get_width=config.TRAIL_PATH_WIDTH_M,
        width_min_pixels=config.TRAIL_PATH_MIN_PX,
        width_max_pixels=config.TRAIL_PATH_MAX_PX,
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
        get_line_color=[255, 255, 255, 160],
        get_radius=config.TRAIL_POINT_RADIUS_M,
        radius_min_pixels=config.TRAIL_POINT_MIN_PX,
        radius_max_pixels=config.TRAIL_POINT_MAX_PX,
        pickable=True,
        stroked=True,
        filled=True,
        line_width_min_pixels=1,
        auto_highlight=True,
        highlight_color=[255, 235, 150, 230],
    )


def build_geo_line_layer(paths: list[dict], layer_id: str) -> pdk.Layer | None:
    """Generic PathLayer for maritime boundary lines. Records must have 'path' and 'color'."""
    if not paths:
        return None
    return pdk.Layer(
        "PathLayer",
        id=layer_id,
        data=paths,
        get_path="path",
        get_color="color",
        get_width=1200,
        width_min_pixels=1,
        width_max_pixels=3,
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


def build_historical_activity_layer(records: list[dict]) -> pdk.Layer | None:
    if not records:
        return None
    return pdk.Layer(
        "ScatterplotLayer",
        id="historical_activity",
        data=records,
        get_position="[lon, lat]",
        get_fill_color="color",
        get_line_color=[255, 255, 255, 120],
        get_radius="radius_m",
        radius_min_pixels=2,
        radius_max_pixels=18,
        line_width_min_pixels=1,
        pickable=True,
        stroked=True,
        filled=True,
        auto_highlight=True,
        highlight_color=[255, 235, 130, 210],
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


_RESTRICTED_ZONE_VI: dict[str, str] = {
    "Vinh_Bac_Bo": "Vịnh Bắc Bộ",
    "Hoang_Sa":    "Quần đảo Hoàng Sa",
    "Truong_Sa":   "Quần đảo Trường Sa",
}


def build_restricted_zones_layer(zone_records: list[dict]) -> pdk.Layer | None:
    """H3 overlay vùng cấm theo tên vùng, có tooltip. None nếu rỗng."""
    if not zone_records:
        return None
    enriched = [
        {
            **r,
            "tooltip_title": "🚫 Vùng cấm: "
                + _RESTRICTED_ZONE_VI.get(r["zone_name"], r["zone_name"].replace("_", " ")),
            "tooltip_line1": "Đánh bắt trong khu vực này bị phân loại IUU",
            "tooltip_line2": "",
            "tooltip_time":  "",
        }
        for r in zone_records
    ]
    return pdk.Layer(
        "H3HexagonLayer",
        id="restricted_zones",
        data=enriched,
        get_hexagon="hex_id",
        get_fill_color="color",
        get_line_color=[180, 40, 40, 60],
        extruded=False,
        filled=True,
        stroked=False,
        line_width_min_pixels=0,
        opacity=1.0,
        pickable=True,
        auto_highlight=True,
        highlight_color=[255, 200, 180, 120],
    )


# ── Zone boundary alerts (msg_type=99) ───────────────────────────────────────

# Màu theo loại sự kiện vượt biên — vào (xanh) / ra (cam đỏ)
_ZONE_EVENT_COLOR: dict[str, list[int]] = {
    "entered": [40, 170, 90, 220],
    "exited":  [225, 120, 40, 220],
}
_ZONE_EVENT_FALLBACK = [120, 90, 200, 220]


def prepare_zone_events_data(records: list[dict]) -> list[dict]:
    """Chuyển zone_events records (từ load_live_zone_events) sang điểm pydeck."""
    points: list[dict] = []
    for r in records:
        lat = r.get("lat")
        lon = r.get("lon")
        if lat is None or lon is None:
            continue
        event = str(r.get("event") or "").lower()
        zone_type = str(r.get("zone_type") or "N/A")
        ts = str(r.get("timestamp"))[:19].replace("T", " ")
        event_vi = "Vào vùng" if event == "entered" else (
            "Ra khỏi vùng" if event == "exited" else event or "N/A"
        )
        points.append({
            "mmsi":          int(r["mmsi"]) if r.get("mmsi") is not None else 0,
            "lat":           float(lat),
            "lon":           float(lon),
            "event":         event,
            "zone_type":     zone_type,
            "color":         _ZONE_EVENT_COLOR.get(event, _ZONE_EVENT_FALLBACK),
            "tooltip_title": f"Cảnh báo vùng — MMSI {int(r['mmsi'])}"
                             if r.get("mmsi") is not None else "Cảnh báo vùng",
            "tooltip_line1": f"{event_vi} · {zone_type.replace('_', ' ')}",
            "tooltip_line2": "Sự kiện vượt biên vùng biển",
            "tooltip_time":  ts,
        })
    return points


def build_zone_events_layer(points: list[dict]) -> pdk.Layer | None:
    """ScatterplotLayer cho zone alerts. id riêng để không chạm click layer vessels."""
    if not points:
        return None
    return pdk.Layer(
        "ScatterplotLayer",
        id="zone_events",
        data=points,
        get_position="[lon, lat]",
        get_fill_color="color",
        get_line_color=[255, 255, 255, 200],
        get_radius=config.ZONE_EVENT_RADIUS_M,
        radius_min_pixels=config.ZONE_EVENT_MIN_PX,
        radius_max_pixels=config.ZONE_EVENT_MAX_PX,
        line_width_min_pixels=1,
        pickable=True,
        stroked=True,
        filled=True,
        auto_highlight=True,
        highlight_color=[255, 240, 120, 230],
    )


def prepare_timeline_data(
    df: "pd.DataFrame",
    source: str,
    until_value: str | None = None,
) -> tuple[list[dict], list[dict]]:
    """Chuyển timeline DataFrame sang (points, path).

    until_value: ISO string (timestamp hoặc date) — chỉ lấy records <= giá trị này.
    path chỉ được tạo khi df chứa đúng 1 MMSI và source == 'live'.
    """
    if df.empty:
        return [], []

    is_seed = source == "ais_2024"

    # Filter until slider value
    if until_value and "timestamp" in df.columns:
        try:
            df = df[df["timestamp"].astype(str) <= until_value]
        except Exception:
            pass

    if df.empty:
        return [], []

    points: list[dict] = []
    for row in df.itertuples(index=False):
        mmsi  = int(row.mmsi)
        lat   = float(row.lat)
        lon   = float(row.lon)
        if is_seed:
            ts       = str(row.timestamp)[:10]
            _h       = getattr(row, "hours", None)
            _fh      = getattr(row, "fishing_hours", None)
            hours    = 0.0 if (_h is None or pd.isna(_h)) else float(_h)
            fishing  = 0.0 if (_fh is None or pd.isna(_fh)) else float(_fh)
            color   = [80, 130, 200, 170]
            points.append({
                "mmsi":          mmsi,
                "lat":           lat,
                "lon":           lon,
                "timestamp":     ts,
                "source":        "ais_2024",
                "hours":         hours,
                "fishing_hours": fishing,
                "color":         color,
                "tooltip_title": f"AIS 2024 — MMSI {mmsi}",
                "tooltip_line1": f"Đánh bắt: {fishing:.1f}h / Tổng: {hours:.1f}h",
                "tooltip_line2": "Tổng hợp theo ô (theo ngày)",
                "tooltip_time":  ts,
            })
        else:
            ts      = str(row.timestamp)[:19].replace("T", " ")
            _spd    = getattr(row, "speed", None)
            speed   = 0.0 if (_spd is None or pd.isna(_spd)) else round(float(_spd), 1)
            is_viol = _b(getattr(row, "is_violation", False))
            color   = [200, 40, 40, 190] if is_viol else [40, 120, 200, 190]
            points.append({
                "mmsi":          mmsi,
                "lat":           lat,
                "lon":           lon,
                "timestamp":     ts,
                "source":        "live",
                "speed":         speed,
                "is_violation":  is_viol,
                "color":         color,
                "tooltip_title": f"Lộ trình — MMSI {mmsi}",
                "tooltip_line1": f"Tốc độ: {speed} kn",
                "tooltip_line2": f"{'Vi phạm' if is_viol else 'Bình thường'}",
                "tooltip_time":  ts,
            })

    # Build path only for single-MMSI live data with at least 2 points
    path: list[dict] = []
    if not is_seed and len(points) >= 2:
        mmsi_set = {p["mmsi"] for p in points}
        if len(mmsi_set) == 1:
            any_viol = any(p.get("is_violation") for p in points)
            path_color = [200, 40, 40, 190] if any_viol else [40, 120, 200, 190]
            path = [{"path": [[p["lon"], p["lat"]] for p in points], "color": path_color}]

    return points, path


def build_timeline_points_layer(points: list[dict]) -> pdk.Layer | None:
    if not points:
        return None
    return pdk.Layer(
        "ScatterplotLayer",
        id="timeline_points",
        data=points,
        get_position="[lon, lat]",
        get_fill_color="color",
        get_line_color=[255, 255, 255, 150],
        get_radius=config.TIMELINE_POINT_RADIUS_M,
        radius_min_pixels=config.TIMELINE_POINT_MIN_PX,
        radius_max_pixels=config.TIMELINE_POINT_MAX_PX,
        pickable=True,
        stroked=True,
        filled=True,
        line_width_min_pixels=1,
        auto_highlight=True,
        highlight_color=[255, 240, 100, 230],
    )


def build_timeline_path_layer(path: list[dict]) -> pdk.Layer | None:
    if not path:
        return None
    return pdk.Layer(
        "PathLayer",
        id="timeline_path",
        data=path,
        get_path="path",
        get_color="color",
        get_width=config.TIMELINE_PATH_WIDTH_M,
        width_min_pixels=config.TIMELINE_PATH_MIN_PX,
        width_max_pixels=config.TIMELINE_PATH_MAX_PX,
        pickable=False,
        joint_rounded=True,
        cap_rounded=True,
    )


def prepare_historical_vessel_route(
    df: pd.DataFrame,
    until_date: str,
    mmsi: int,
) -> tuple[list[dict], list[dict], dict | None]:
    """Chuyển đổi DataFrame lộ trình lịch sử của một MMSI cụ thể thành (path, points, current_point).
    
    Lọc chính xác theo mmsi và thời gian <= until_date.
    """
    if df.empty:
        return [], [], None

    # Guard: Lọc chính xác theo MMSI để tránh trộn lẫn dữ liệu
    df_filtered = df[df["mmsi"] == int(mmsi)]
    
    # Lọc theo ngày đang kéo timeline
    until_date_str = str(until_date)[:10]
    df_filtered = df_filtered[df_filtered["timestamp"].astype(str).str[:10] <= until_date_str]
    
    if df_filtered.empty:
        return [], [], None

    # Đảm bảo sắp xếp tăng dần theo thời gian
    df_filtered = df_filtered.sort_values("timestamp", ascending=True)

    points: list[dict] = []
    total = max(len(df_filtered) - 1, 1)
    _alpha_span = config.TRAIL_ALPHA_MAX - config.TRAIL_ALPHA_MIN

    for idx, row in enumerate(df_filtered.itertuples(index=False)):
        alpha = int(config.TRAIL_ALPHA_MIN + _alpha_span * idx / total)
        ts = str(row.timestamp)[:10]
        hours = float(row.hours) if pd.notna(row.hours) else 0.0
        fishing_hours = float(row.fishing_hours) if pd.notna(row.fishing_hours) else 0.0
        cell_count = int(row.cell_count) if pd.notna(row.cell_count) else 0
        
        points.append({
            "mmsi": int(mmsi),
            "lat": float(row.lat),
            "lon": float(row.lon),
            "timestamp": ts,
            "hours": hours,
            "fishing_hours": fishing_hours,
            "cell_count": cell_count,
            "color": [25, 95, 170, alpha],
            "tooltip_title": f"Lộ trình đại diện — MMSI {mmsi}",
            "tooltip_line1": f"Hoạt động: {hours:.1f}h · Đánh bắt: {fishing_hours:.1f}h",
            "tooltip_line2": f"Số ô hoạt động: {cell_count} (Lộ trình gần đúng từ AIS 2024)",
            "tooltip_time": f"Ngày {ts}",
        })

    # Tạo path nếu có >= 2 điểm
    path: list[dict] = []
    if len(points) >= 2:
        path = [{
            "path": [[p["lon"], p["lat"]] for p in points],
            "color": [25, 95, 170, 190],
        }]

    # Điểm hiện tại nổi bật (màu cam đỏ, nét đậm)
    current_pt_raw = points[-1]
    current_point = {
        **current_pt_raw,
        "color": [216, 90, 48, 255],
        "tooltip_title": f"Vị trí ngày {current_pt_raw['timestamp']} (centroid) — MMSI {mmsi}",
        "tooltip_line1": current_pt_raw["tooltip_line1"],
        "tooltip_line2": current_pt_raw["tooltip_line2"],
    }

    return path, points, current_point


def build_historical_route_path_layer(path: list[dict]) -> pdk.Layer | None:
    if not path:
        return None
    return pdk.Layer(
        "PathLayer",
        id="historical_route_path",
        data=path,
        get_path="path",
        get_color="color",
        get_width=config.TRAIL_PATH_WIDTH_M,
        width_min_pixels=config.TRAIL_PATH_MIN_PX,
        width_max_pixels=config.TRAIL_PATH_MAX_PX,
        pickable=False,
        joint_rounded=True,
        cap_rounded=True,
    )


def build_historical_route_points_layer(points: list[dict]) -> pdk.Layer | None:
    if not points:
        return None
    return pdk.Layer(
        "ScatterplotLayer",
        id="historical_route_points",
        data=points,
        get_position="[lon, lat]",
        get_fill_color="color",
        get_line_color=[255, 255, 255, 160],
        get_radius=config.TRAIL_POINT_RADIUS_M,
        radius_min_pixels=config.TRAIL_POINT_MIN_PX,
        radius_max_pixels=config.TRAIL_POINT_MAX_PX,
        pickable=True,
        stroked=True,
        filled=True,
        line_width_min_pixels=1,
        auto_highlight=True,
        highlight_color=[255, 235, 150, 230],
    )


def build_historical_current_point_layer(point: dict | None) -> pdk.Layer | None:
    if not point:
        return None
    return pdk.Layer(
        "ScatterplotLayer",
        id="historical_current_point",
        data=[point],
        get_position="[lon, lat]",
        get_fill_color="color",
        get_line_color=[255, 255, 255, 225],
        get_radius=config.VESSEL_MARKER_RADIUS_M,
        radius_min_pixels=config.VESSEL_MARKER_MIN_PX + 2,
        radius_max_pixels=config.VESSEL_MARKER_MAX_PX + 2,
        pickable=True,
        stroked=True,
        filled=True,
        line_width_min_pixels=2,
        auto_highlight=True,
        highlight_color=[255, 235, 150, 230],
    )


def build_historical_fishing_ground_layer(records: list[dict]) -> pdk.Layer | None:
    """Tái sử dụng scatterplot layer để vẽ các ô ngư trường của ngày đang chọn."""
    return build_historical_activity_layer(records)
