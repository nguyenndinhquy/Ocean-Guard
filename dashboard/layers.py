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
    """Chuyển NaN/NA (từ LEFT JOIN miss) sang None; ép numpy scalar (uint8/int64/bool_)
    về kiểu Python thuần — pydeck's JSON serializer crash trên numpy scalar (không có __dict__)."""
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        return v
    return v.item() if hasattr(v, "item") else v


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
    for row in df_raw.itertuples(index=False):
        lat = float(row.lat)
        lon = float(row.lon)
        heading = int(row.heading) if pd.notna(row.heading) else 511
        h3_index = getattr(row, "h3_index", None)
        h3_text = str(h3_index) if pd.notna(h3_index) and str(h3_index) else "N/A"
        activity_state = _na(getattr(row, "activity_state", None))
        is_fishing = (
            _b(getattr(row, "is_fishing", False))
            or str(activity_state or "") == "suspected_fishing"
        )
        status = resolve_status({
            "is_outside_zone": _b(getattr(row, "is_outside_zone", False)),
            "is_violation":    _b(getattr(row, "is_violation", False)),
            "is_fishing":      is_fishing,
            "nav_status":      int(getattr(row, "nav_status", 0) or 0),
            "speed":           _safe_float(getattr(row, "speed", None)),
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

        is_viol     = _b(getattr(row, "is_violation", False))
        is_outside  = _b(getattr(row, "is_outside_zone", False))
        spd_rounded = round(_safe_float(getattr(row, "speed", None)), 1)
        ts_fmt      = str(row.timestamp)[:19].replace("T", " ")
        flag_parts  = []
        if is_viol:    flag_parts.append("Vi phạm")
        if is_outside: flag_parts.append("Ngoài vùng")
        flag_str   = " · ".join(flag_parts) if flag_parts else "Bình thường"
        vessel_reg = mmsi_to_vessel_reg(int(row.mmsi))
        vessels.append({
            "mmsi":            int(row.mmsi),
            "vessel_reg":      vessel_reg,
            "lat":             lat,
            "lon":             lon,
            "display_lat":     display_lat,
            "display_lon":     display_lon,
            "speed":           spd_rounded,
            "course":          _na(getattr(row, "course", None)),
            "msg_type":        _na(getattr(row, "msg_type", None)),
            "heading":         heading,
            "nav_status":      int(getattr(row, "nav_status", 0) or 0),
            "is_fishing":      is_fishing,
            "is_violation":    is_viol,
            "is_outside_zone": is_outside,
            "h3_index":        h3_text,
            "timestamp":       ts_fmt,
            "status":          status,
            "color":           config.STATUS_COLOR.get(status, config.STATUS_COLOR[config.STATUS_FALLBACK]),
            "vessel_class":    _na(getattr(row, "vessel_class", None)),
            "length_m":        _na(getattr(row, "length_m", None)),
            "engine_power_kw": _na(getattr(row, "engine_power_kw", None)),
            "tonnage_gt":      _na(getattr(row, "tonnage_gt", None)),
            "active_hours":    _na(getattr(row, "active_hours", None)),
            "fishing_hours":   _na(getattr(row, "fishing_hours", None)),
            "static_vessel_name": _na(getattr(row, "static_vessel_name", None)),
            "static_call_sign":   _na(getattr(row, "static_call_sign", None)),
            "static_ship_type":   _na(getattr(row, "static_ship_type", None)),
            "static_destination": _na(getattr(row, "static_destination", None)),
            "static_draught":     _na(getattr(row, "static_draught", None)),
            "activity_state":       activity_state,
            "activity_label_vi":    _na(getattr(row, "activity_label_vi", None)),
            "fishing_score":        _na(getattr(row, "fishing_score", None)),
            "activity_confidence":  _na(getattr(row, "activity_confidence", None)),
            "activity_reason":      _na(getattr(row, "activity_reason", None)),
            "estimated_lat":        _na(getattr(row, "estimated_lat", None)),
            "estimated_lon":        _na(getattr(row, "estimated_lon", None)),
            "location_confidence":  _na(getattr(row, "location_confidence", None)),
            "location_method":      _na(getattr(row, "location_method", None)),
            "position_quality":     _na(getattr(row, "position_quality", None)),
            "position_quality_label_vi": _na(getattr(row, "position_quality_label_vi", None)),
            "location_warning":     _na(getattr(row, "location_warning", None)),
            "zone_status":          _na(getattr(row, "zone_status", None)),
            "zone_status_label_vi": _na(getattr(row, "zone_status_label_vi", None)),
            "risk_level":           _na(getattr(row, "risk_level", None)),
            "risk_label_vi":        _na(getattr(row, "risk_label_vi", None)),
            "risk_reason":          _na(getattr(row, "risk_reason", None)),
            "tooltip_title":   f"{vessel_reg} · {status_label(status)}",
            "tooltip_line1":   f"Tốc độ: {spd_rounded} kn  H3: {h3_text}",
            "tooltip_line2":   str(getattr(row, "risk_label_vi", None) or flag_str),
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


def _format_trail_label_text(timestamp: str, show_date: bool) -> str:
    """Rút gọn timestamp thành HH:MM hoặc DD/MM HH:MM cho nhãn map.

    Dùng ASCII only — TextLayer characterSet mặc định không render em-dash.
    Input đã được prepare_vessel_trail_data normalize (space, không còn 'T').
    """
    ts = str(timestamp or "").strip()
    if len(ts) < 16:
        return ts or "-"
    # "YYYY-MM-DD HH:MM:SS" → date "YYYY-MM-DD", time "HH:MM"
    date_part = ts[:10]
    time_part = ts[11:16]
    if not show_date:
        return time_part
    # YYYY-MM-DD → DD/MM
    try:
        y, m, d = date_part.split("-")
        return f"{d}/{m} {time_part}"
    except ValueError:
        return f"{date_part[5:]} {time_part}"


def prepare_trail_time_labels(
    trail_points: list[dict],
    max_labels: int | None = None,
) -> list[dict]:
    """Subsample điểm lộ trình thành nhãn thời gian (luôn gồm đầu + cuối)."""
    if not trail_points:
        return []

    n = len(trail_points)
    cap = max_labels if max_labels is not None else config.TRAIL_LABEL_MAX
    cap = max(1, int(cap))

    if n <= cap:
        indices = list(range(n))
    else:
        # First + last + evenly spaced interior indices
        indices_set: set[int] = {0, n - 1}
        # Need cap total; reserve ends, fill interior
        interior = cap - 2
        if interior > 0:
            for i in range(1, interior + 1):
                idx = round(i * (n - 1) / (interior + 1))
                indices_set.add(min(max(idx, 0), n - 1))
        # If collisions reduced count, pad with more even steps
        step = max(1, (n - 1) // (cap - 1))
        k = 0
        while len(indices_set) < cap and k < n:
            indices_set.add(min(k, n - 1))
            k += step
        indices = sorted(indices_set)

    # Cross-day trail → show DD/MM on labels
    days = {str(trail_points[i].get("timestamp", ""))[:10] for i in indices}
    show_date = len(days) > 1

    labels: list[dict] = []
    for i in indices:
        p = trail_points[i]
        ts = str(p.get("timestamp", ""))
        labels.append({
            "lon":  float(p["lon"]),
            "lat":  float(p["lat"]),
            "text": _format_trail_label_text(ts, show_date),
        })
    return labels


def build_trail_time_labels_layer(labels: list[dict]) -> pdk.Layer | None:
    """TextLayer nhãn thời gian trên các điểm lộ trình đã subsample."""
    if not labels:
        return None
    return pdk.Layer(
        "TextLayer",
        id="selected_vessel_trail_labels",
        data=labels,
        get_position="[lon, lat]",
        get_text="text",
        get_size=config.TRAIL_LABEL_SIZE,
        get_color=config.TRAIL_LABEL_COLOR,
        get_text_anchor="middle",
        get_alignment_baseline="bottom",
        get_pixel_offset=[0, config.TRAIL_LABEL_OFFSET_Y],
        pickable=False,
        billboard=True,
    )


def trail_viewport(trail_points: list[dict], padding: float = 1.35) -> dict | None:
    """Tâm + zoom ước lượng bao quanh bbox lộ trình (1 lần khi bật track)."""
    if not trail_points:
        return None
    lats = [float(p["lat"]) for p in trail_points]
    lons = [float(p["lon"]) for p in trail_points]
    lat_min, lat_max = min(lats), max(lats)
    lon_min, lon_max = min(lons), max(lons)
    mid_lat = (lat_min + lat_max) / 2.0
    mid_lon = (lon_min + lon_max) / 2.0
    # Span degrees (avoid zero for single-point trails)
    span = max(lat_max - lat_min, lon_max - lon_min, 0.02) * padding
    # Rough zoom from span: ~180° → z0, ~0.02° → ~z12
    if span >= 20:
        zoom = 5.5
    elif span >= 8:
        zoom = 6.5
    elif span >= 3:
        zoom = 7.5
    elif span >= 1:
        zoom = 8.5
    elif span >= 0.4:
        zoom = 9.5
    elif span >= 0.15:
        zoom = 10.5
    else:
        zoom = 11.5
    return {"lat": mid_lat, "lon": mid_lon, "zoom": zoom}


_BOUNDARY_STYLES: dict[str, dict] = {
    "eez": {"width": 2000, "min_px": 2, "max_px": 5},
    "territorial": {"width": 1500, "min_px": 2, "max_px": 4},
    "contiguous": {"width": 1000, "min_px": 1, "max_px": 3},
    "internal": {"width": 800, "min_px": 1, "max_px": 2},
}


def build_geo_line_layer_styled(
    paths: list[dict], layer_id: str, style_key: str = "eez"
) -> pdk.Layer | None:
    """PathLayer with boundary-specific width. Colors come from each path record."""
    if not paths:
        return None
    s = _BOUNDARY_STYLES.get(style_key, _BOUNDARY_STYLES["eez"])
    return pdk.Layer(
        "PathLayer",
        id=layer_id,
        data=paths,
        get_path="path",
        get_color="color",
        get_width=s["width"],
        width_min_pixels=s["min_px"],
        width_max_pixels=s["max_px"],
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
            "tooltip_title": f"Cảnh báo vùng — {mmsi_to_vessel_reg(int(r['mmsi']))}"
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
