"""Ocean Guard — AIS Vessel Monitoring Dashboard.

Entry point duy nhất. Chỉ chứa logic điều phối (orchestration):
  - Cấu hình trang + CSS
  - Tải dữ liệu
  - Xử lý deferred state
  - Gọi các component: sidebar, vessel_panel, map layers, deck
"""

import html
import logging

import pydeck as pdk
import streamlit as st
from streamlit_autorefresh import st_autorefresh

import config
import layers
import queries
from data_loaders import (
    load_active_violations,
    load_all_boundary_layers,
    load_css,
    load_historical_activity,
    load_historical_top_vessels,
    load_live_bundle,
    load_live_zone_events,
    load_maritime_zone_hexes,
    load_outside_zone_vessels,
    load_recent_alerts,
    load_violation_history,
)
from formatters import (
    clamp_map_zoom,
    fmt_alert_speed,
    fmt_zone_event,
    map_controller_options,
)
from sidebar import render_sidebar
from state import (
    DEFAULT_REGION_KEY,
    MAP_MIN_ZOOM,
    MAP_SOURCE_LIVE_LATEST,
    REGIONS,
    STATUS_FILTER_MAP,
    TIME_WINDOW_MINUTES,
    init_session_state,
)
from vessel_panel import render_map_search, render_selected_vessel_overlay

logger = logging.getLogger(__name__)

# ── Cấu hình trang ────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Ocean Guard - Nền tảng giám sát",
    layout="wide",
    initial_sidebar_state="expanded",
)
load_css("styles.css")

# ── Khởi tạo session state ────────────────────────────────────────────────────
init_session_state()

if st.session_state.get("selected_region") not in REGIONS:
    st.session_state["selected_region"] = DEFAULT_REGION_KEY
if st.session_state.get("selected_region_last") not in REGIONS:
    st.session_state["selected_region_last"] = DEFAULT_REGION_KEY

# ── Auto-refresh (luôn bật, interval điều chỉnh qua sidebar) ─────────────────
_refresh_ms = int(st.session_state.get("autorefresh_secs", 30)) * 1000
st_autorefresh(interval=_refresh_ms, key="ais_refresh")

# ── Tải dữ liệu ───────────────────────────────────────────────────────────────
_bust       = st.session_state.get("_cache_bust", 0)
_tw_minutes = TIME_WINDOW_MINUTES.get(
    st.session_state.get("time_window", "1 giờ gần đây"), 60
)

_live_bundle      = load_live_bundle(_tw_minutes, _bust)
df_raw            = _live_bundle["vessels"]
fleet_summary     = _live_bundle["fleet"]
_db_status_cached = _live_bundle["db"]

alert_data = {
    # Legacy keys (giữ để không break các component khác có thể dùng)
    "violations": [
        {**row, "detail": fmt_alert_speed(row.get("speed"))}
        for row in load_active_violations(_bust)
    ],
    "outside_zone": [
        {**row, "detail": fmt_alert_speed(row.get("speed"))}
        for row in load_outside_zone_vessels(_bust)
    ],
    "zone_events": [
        {**row, "detail": fmt_zone_event(row)}
        for row in load_live_zone_events(_bust)
    ],
    # Cảnh báo mới: vừa phát hiện (3-5 tàu) + lịch sử (50-75 tàu)
    "recent_alerts": [
        {**row, "detail": fmt_alert_speed(row.get("speed"))}
        for row in load_recent_alerts(_bust)
    ],
    "violation_history": [
        {**row, "detail": fmt_alert_speed(row.get("speed"))}
        for row in load_violation_history(_bust)
    ],
}

all_boundary_data = load_all_boundary_layers()
zone_hexes        = load_maritime_zone_hexes("unclos-v2-sea-only")

vessels_all, arrow_data_all = (
    layers.prepare_vessel_data(df_raw) if not df_raw.empty else ([], [])
)

# ── Deferred state (triggered bởi widgets ở cuối script) ─────────────────────
if st.session_state.pop("_request_clear_selection", False):
    st.session_state["selected_mmsi"] = None
    st.session_state["layer_track"]   = False
    st.session_state["track_data"]    = None
    st.session_state["view_override"] = None

if st.session_state.pop("_request_disable_track", False):
    st.session_state["layer_track"] = False
    st.session_state["track_data"]  = None

# ── Resolve selected vessel ───────────────────────────────────────────────────
_sel_mmsi: int | None = st.session_state.get("selected_mmsi")
sel_vessel_data: dict | None = next(
    (v for v in vessels_all if v["mmsi"] == _sel_mmsi), None
)

# Xoá selection khi tàu ra ngoài cửa sổ thời gian
if _sel_mmsi is not None and sel_vessel_data is None:
    st.session_state["selected_mmsi"] = None
    st.session_state["layer_track"]   = False
    st.session_state["track_data"]    = None
    _sel_mmsi = None

# ── Deferred track load (từ nút "Hiện lộ trình") ─────────────────────────────
if st.session_state.pop("_request_track", False) and _sel_mmsi:
    _df_trail = queries.load_vessel_trail(_sel_mmsi, limit=300)
    st.session_state["track_data"]  = _df_trail
    st.session_state["layer_track"] = True

# ── Sidebar ───────────────────────────────────────────────────────────────────
render_sidebar(
    fleet_summary,
    vessels_all,
    sel_vessel_data,
    _db_status_cached,
    _live_bundle["ok"],
    alert_data,
    zone_hexes,
    all_boundary_data,
)

# ── Overlay lịch sử AIS 2024 (đọc state được set bởi sidebar) ────────────────
historical_activity: list[dict] = []
if st.session_state.get("layer_historical"):
    _hist_start = st.session_state.get("hist_effective_start")
    _hist_end   = st.session_state.get("hist_effective_end")
    if _hist_start and _hist_end:
        _hist_class       = st.session_state.get("hist_vessel_class", "All")
        _hist_fishing     = bool(st.session_state.get("hist_fishing_only", True))
        _hist_max_cells   = int(st.session_state.get("hist_max_cells", 8000))
        historical_activity = load_historical_activity(
            _hist_start, _hist_end, _hist_class, _hist_fishing, _hist_max_cells
        )
        top_vessels = load_historical_top_vessels(
            _hist_start, _hist_end, _hist_class, _hist_fishing
        )
        if top_vessels:
            with st.sidebar.expander("AIS 2024 — TÀU NỔI BẬT", expanded=False):
                for item in top_vessels:
                    vessel_class = item.get("vessel_class") or "unknown"
                    st.markdown(
                        f"<div class='og-violation-item'>"
                        f"<span><b>{int(item['mmsi'])}</b></span>"
                        f"<span>{html.escape(str(vessel_class))}</span>"
                        f"<span>{float(item['fishing_hours'] or 0):,.0f}h</span>"
                        f"</div>",
                        unsafe_allow_html=True,
                    )

# ── Áp dụng bộ lọc trạng thái ────────────────────────────────────────────────
_status_filter: list[str] = STATUS_FILTER_MAP.get(
    st.session_state.get("status_filter", "Tất cả"), []
)

if _status_filter:
    _filtered  = [
        (v, a) for v, a in zip(vessels_all, arrow_data_all)
        if v["status"] in _status_filter
    ]
    vessels    = [v for v, _ in _filtered]
    arrow_data = [a for _, a in _filtered]
else:
    vessels    = vessels_all
    arrow_data = arrow_data_all

sel_vessel_on_map = (
    sel_vessel_data
    if sel_vessel_data and (
        not _status_filter or sel_vessel_data["status"] in _status_filter
    )
    else None
)

# ── Dữ liệu trail của tàu được chọn ──────────────────────────────────────────
trail_path:   list[dict] = []
trail_points: list[dict] = []
_track_df = st.session_state.get("track_data")
if (
    st.session_state.get("layer_track_and_events", True)
    and st.session_state.get("layer_track")
    and _track_df is not None
    and not _track_df.empty
):
    trail_path, trail_points = layers.prepare_vessel_trail_data(_track_df)

# ── Tính toán điểm map-source (timeline / AIS seed) ──────────────────────────
_map_source        = st.session_state.get("map_source", MAP_SOURCE_LIVE_LATEST)
_map_source_loaded = st.session_state.get("map_source_loaded", MAP_SOURCE_LIVE_LATEST)
_ms_df_raw         = st.session_state.get("map_source_data")
map_source_points: list[dict] = []
map_source_path:   list[dict] = []

if (
    _map_source in ("Live timeline", "AIS 2024 seed")
    and _map_source_loaded == _map_source
    and _ms_df_raw is not None
    and not _ms_df_raw.empty
):
    _ms_n   = len(_ms_df_raw)
    _ms_idx = st.session_state.get("map_source_until_idx")
    if _ms_idx is None or _ms_idx >= _ms_n:
        _ms_idx = _ms_n - 1
    _ms_until = str(_ms_df_raw.iloc[_ms_idx]["timestamp"])[:19]
    _ms_src   = "ais_2024" if _map_source == "AIS 2024 seed" else "live"
    map_source_points, map_source_path = layers.prepare_timeline_data(
        _ms_df_raw, _ms_src, until_value=_ms_until
    )

# ── Zone alert points ─────────────────────────────────────────────────────────
zone_event_points: list[dict] = []
if st.session_state.get("layer_track_and_events", True):
    _ze_records = load_live_zone_events(_bust)
    if _ze_records:
        zone_event_points = layers.prepare_zone_events_data(_ze_records)

# ── Build map layers ──────────────────────────────────────────────────────────
map_layers: list = []
_show_boundaries = st.session_state.get("layer_boundaries_and_zones", True)

if _show_boundaries and zone_hexes:
    map_layers.append(pdk.Layer(
        "H3HexagonLayer",
        id="maritime_zones",
        data=zone_hexes,
        get_hexagon="hex_id",
        get_fill_color="color",
        extruded=False, filled=True, stroked=True,
        get_line_color=[180, 180, 180, 40],
        line_width_min_pixels=1,
        opacity=1.0,
        pickable=True,
        auto_highlight=True,
        highlight_color=[200, 220, 255, 60],
    ))

if _show_boundaries:
    lyr = layers.build_restricted_zones_layer(config.RESTRICTED_ZONE_RECORDS)
    if lyr:
        map_layers.append(lyr)

if historical_activity:
    lyr = layers.build_historical_activity_layer(historical_activity)
    if lyr:
        map_layers.append(lyr)

if _show_boundaries:
    for bkey, blid in [
        ("eez_200nm",        "eez_boundary"),
        ("territorial_12nm", "territorial_boundary"),
        ("contiguous_24nm",  "contiguous_boundary"),
        ("internal_waters",  "internal_boundary"),
    ]:
        bpaths = all_boundary_data.get(bkey, [])
        if bpaths:
            blyr = layers.build_geo_line_layer(bpaths, blid)
            if blyr:
                map_layers.append(blyr)

if zone_event_points:
    ze_lyr = layers.build_zone_events_layer(zone_event_points)
    if ze_lyr:
        map_layers.append(ze_lyr)

if st.session_state.get("layer_h3", False):
    if _map_source == MAP_SOURCE_LIVE_LATEST and not df_raw.empty:
        lyr = layers.build_h3_density_layer(df_raw)
        if lyr:
            map_layers.append(lyr)
    elif _ms_df_raw is not None and not _ms_df_raw.empty:
        # Timeline / AIS seed mode — density from loaded source data
        lyr = layers.build_h3_density_layer(_ms_df_raw)
        if lyr:
            map_layers.append(lyr)

_show_source_markers = st.session_state.get("layer_vessels", True)

if _show_source_markers and map_source_path:
    lyr = layers.build_timeline_path_layer(map_source_path)
    if lyr:
        map_layers.append(lyr)

if _show_source_markers and map_source_points:
    lyr = layers.build_timeline_points_layer(map_source_points)
    if lyr:
        map_layers.append(lyr)

if trail_path:
    lyr = layers.build_selected_trail_layer(trail_path)
    if lyr:
        map_layers.append(lyr)

if trail_points:
    lyr = layers.build_trail_points_layer(trail_points)
    if lyr:
        map_layers.append(lyr)

if _map_source == MAP_SOURCE_LIVE_LATEST and _show_source_markers and vessels:
    map_layers.append(layers.build_vessel_layer(vessels))

if _map_source == MAP_SOURCE_LIVE_LATEST and sel_vessel_on_map:
    map_layers.append(layers.build_selected_ring(sel_vessel_on_map))

if _map_source == MAP_SOURCE_LIVE_LATEST and arrow_data:
    map_layers.append(layers.build_heading_layer(arrow_data))

# ── Resolve view state ────────────────────────────────────────────────────────
_view_override = st.session_state.get("view_override")
_locked_view   = bool(st.session_state.get("lock_view_state"))

if _locked_view and st.session_state.get("_vs"):
    view_lat, view_lon, view_zoom = st.session_state["_vs"]
    view_zoom = clamp_map_zoom(view_zoom)
elif not _locked_view and _view_override:
    view_lat  = _view_override["lat"]
    view_lon  = _view_override["lon"]
    view_zoom = clamp_map_zoom(_view_override["zoom"])
elif st.session_state.get("_vs"):
    view_lat, view_lon, view_zoom = st.session_state["_vs"]
    view_zoom = clamp_map_zoom(view_zoom)
else:
    _default  = REGIONS[DEFAULT_REGION_KEY]
    view_lat, view_lon, view_zoom = _default["lat"], _default["lon"], _default["zoom"]
    view_zoom = clamp_map_zoom(view_zoom)

st.session_state["_vs"] = (view_lat, view_lon, view_zoom)

# ── Thanh tìm kiếm nổi trên bản đồ ──────────────────────────────────────────
render_map_search(vessels_all)

# ── Deck ──────────────────────────────────────────────────────────────────────
deck = pdk.Deck(
    map_style="https://basemaps.cartocdn.com/gl/positron-gl-style/style.json",
    views=[pdk.View(type="MapView", controller=map_controller_options(_locked_view))],
    initial_view_state=pdk.ViewState(
        latitude=view_lat,
        longitude=view_lon,
        zoom=view_zoom,
        min_zoom=MAP_MIN_ZOOM,
        max_zoom=14,
        pitch=0,
        bearing=0,
    ),
    layers=map_layers,
    tooltip={
        "html": (
            "<div style='font-family:system-ui,sans-serif;font-size:12px;'>"
            "<b style='font-size:13px;color:#0d1117;'>{tooltip_title}</b><br/>"
            "{tooltip_line1}<br/>"
            "{tooltip_line2}<br/>"
            "<span style='color:#8a8f9e;font-size:10px;'>{tooltip_time}</span>"
            "</div>"
        ),
        "style": {
            "background":    "white",
            "border":        "1px solid #e0e0e0",
            "border-radius": "8px",
            "padding":       "10px 12px",
            "box-shadow":    "0 2px 8px rgba(0,0,0,0.10)",
        },
    },
)

chart = st.pydeck_chart(
    deck,
    width="stretch",
    on_select="rerun",
    selection_mode="single-object",
)

# ── Xử lý click tàu trên bản đồ ──────────────────────────────────────────────
sel_objects = chart.selection.objects if chart and chart.selection else {}
hits = sel_objects.get("vessels", [])
if hits:
    clicked_mmsi = hits[0].get("mmsi")
    if st.session_state.get("selected_mmsi") != clicked_mmsi:
        st.session_state["selected_mmsi"] = clicked_mmsi
        st.session_state["_request_disable_track"] = True
        if not st.session_state.get("lock_view_state"):
            st.session_state.pop("view_override", None)
        st.rerun()

# ── Timeline overlay (chỉ hiện khi đang xem lộ trình / AIS seed) ─────────────
if _map_source != MAP_SOURCE_LIVE_LATEST:
    _ms_data = st.session_state.get("map_source_data")
    if _ms_data is not None and not _ms_data.empty:
        _ms_n = len(_ms_data)
        with st.container(key="timeline_overlay"):
            _idx_default = st.session_state.get("map_source_until_idx")
            if _idx_default is None or _idx_default >= _ms_n:
                _idx_default = _ms_n - 1
            st.slider(
                "Thời gian",
                min_value=0,
                max_value=_ms_n - 1,
                value=_idx_default,
                key="map_source_until_idx",
                label_visibility="collapsed",
            )
            _until_ts = str(_ms_data.iloc[st.session_state["map_source_until_idx"]]["timestamp"])[:16]
            st.caption(f"⏱ Hiển thị đến: {_until_ts}")

# ── Panel chi tiết tàu được chọn ─────────────────────────────────────────────
render_selected_vessel_overlay(sel_vessel_data)
