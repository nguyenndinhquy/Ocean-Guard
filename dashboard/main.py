"""Ocean Guard — AIS Vessel Monitoring Dashboard.

Entry point duy nhất. Chỉ chứa logic điều phối (orchestration):
  - Cấu hình trang + CSS
  - Tải dữ liệu
  - Gọi các component: sidebar, vessel_panel, map layers, deck
"""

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
    live_staleness_minutes,
    map_controller_options,
)
from sidebar import render_sidebar
from state import (
    DEFAULT_REGION_KEY,
    MAP_MIN_ZOOM,
    REGIONS,
    STATUS_FILTER_MAP,
    TIME_WINDOW_MINUTES,
    init_session_state,
)
from vessel_panel import (
    render_map_search,
    render_selected_vessel_overlay,
    show_violation_history_modal,
)

logger = logging.getLogger(__name__)


# ── Map section (fragment — chỉ re-run khi click tàu, không re-run toàn trang) ─

@st.fragment
def map_section(
    vessels_all: list[dict],
    arrow_data_all: list[dict],
    df_raw,
    zone_event_points: list[dict],
    zone_hexes,
    all_boundary_data: dict,
) -> None:
    # ── Resolve selected vessel từ query_params ────────────────────────────────
    _mmsi_str = st.query_params.get("mmsi")
    sel_mmsi  = int(_mmsi_str) if _mmsi_str and _mmsi_str.isdigit() else None

    # ── Áp dụng bộ lọc trạng thái ─────────────────────────────────────────────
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

    sel_vessel_data = next((v for v in vessels_all if v["mmsi"] == sel_mmsi), None)
    if sel_mmsi and not sel_vessel_data:
        st.query_params.pop("mmsi", None)
        sel_mmsi = None

    sel_vessel_on_map = (
        sel_vessel_data
        if sel_vessel_data and (
            not _status_filter or sel_vessel_data["status"] in _status_filter
        )
        else None
    )

    # ── Trail từ fragment-local state ─────────────────────────────────────────
    trail_path:   list[dict] = []
    trail_points: list[dict] = []
    _track_df = st.session_state.get("track_data_fragment")
    if (
        st.session_state.get("layer_track_and_events", True)
        and st.session_state.get("layer_track_fragment")
        and _track_df is not None
        and not _track_df.empty
    ):
        trail_path, trail_points = layers.prepare_vessel_trail_data(_track_df)

    # ── Build map layers ───────────────────────────────────────────────────────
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

    if _show_boundaries:
        _BOUNDARY_STYLE_MAP = {
            "eez_200nm":        ("eez_boundary",        "eez"),
            "territorial_12nm": ("territorial_boundary", "territorial"),
            "contiguous_24nm":  ("contiguous_boundary",  "contiguous"),
            "internal_waters":  ("internal_boundary",    "internal"),
        }
        for bkey, (blid, bstyle) in _BOUNDARY_STYLE_MAP.items():
            bpaths = all_boundary_data.get(bkey, [])
            if bpaths:
                blyr = layers.build_geo_line_layer_styled(bpaths, blid, bstyle)
                if blyr:
                    map_layers.append(blyr)

        if all_boundary_data.get("eez_200nm"):
            map_layers.append(pdk.Layer(
                "TextLayer",
                id="eez_label",
                data=[{"text": "EEZ Việt Nam — 200 hải lý", "lon": 112.8, "lat": 14.5}],
                get_position="[lon, lat]",
                get_text="text",
                get_size=11,
                get_color=[200, 150, 0, 200],
                get_angle=0,
                font_family="system-ui, sans-serif",
                font_weight=600,
                pickable=False,
                billboard=True,
            ))

    if zone_event_points:
        ze_lyr = layers.build_zone_events_layer(zone_event_points)
        if ze_lyr:
            map_layers.append(ze_lyr)

    if st.session_state.get("layer_h3", False) and not df_raw.empty:
        lyr = layers.build_h3_density_layer(df_raw)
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

    if vessels:
        map_layers.append(layers.build_vessel_layer(vessels))

    if sel_vessel_on_map:
        map_layers.append(layers.build_selected_ring(sel_vessel_on_map))

    if arrow_data:
        map_layers.append(layers.build_heading_layer(arrow_data))

    # ── Resolve view state ─────────────────────────────────────────────────────
    _view_override = st.session_state.get("view_override_fragment")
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

    # ── Render deck ────────────────────────────────────────────────────────────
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

    # ── Xử lý click tàu trên bản đồ ───────────────────────────────────────────
    sel_objects = chart.selection.objects if chart and chart.selection else {}
    hits = sel_objects.get("vessels", [])
    if hits:
        clicked_mmsi = hits[0].get("mmsi")
        if str(clicked_mmsi) != st.query_params.get("mmsi"):
            st.query_params["mmsi"] = str(clicked_mmsi)
            st.session_state["layer_track_fragment"] = False
            st.session_state["track_data_fragment"]  = None
            st.session_state.pop("view_override_fragment", None)
            st.rerun(scope="fragment")

    # ── Panel chi tiết tàu được chọn ──────────────────────────────────────────
    render_selected_vessel_overlay(sel_vessel_data)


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

_live_bundle        = load_live_bundle(_tw_minutes, _bust)
df_raw              = _live_bundle["vessels"]
fleet_summary       = _live_bundle["fleet"]
_db_status_cached   = _live_bundle["db"]
_zone_events_cached = load_live_zone_events(_bust)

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
        for row in _zone_events_cached
    ],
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

# ── Sidebar ───────────────────────────────────────────────────────────────────
render_sidebar(
    fleet_summary,
    _db_status_cached,
    _live_bundle["ok"],
    alert_data,
)

# ── Violation history modal ───────────────────────────────────────────────────
_modal_mmsi = st.session_state.get("modal_open_mmsi")
if _modal_mmsi is not None:
    show_violation_history_modal(
        init_mmsi=int(_modal_mmsi),
        violation_history=alert_data["violation_history"],
        vessels_all=vessels_all,
    )
    st.session_state["modal_open_mmsi"] = None

# ── Zone alert points (tính ngoài fragment — layer_track_and_events trigger full rerun) ─
zone_event_points: list[dict] = []
if st.session_state.get("layer_track_and_events", True) and _zone_events_cached:
    zone_event_points = layers.prepare_zone_events_data(_zone_events_cached)

# ── Thanh tìm kiếm nổi trên bản đồ ──────────────────────────────────────────
render_map_search(vessels_all)

# ── Staleness banner (hiện khi dữ liệu live > 5 phút không cập nhật) ─────────
_stale = live_staleness_minutes(_db_status_cached)
if _stale is not None and _stale > 5:
    st.warning(f"⚠️ Dữ liệu live đã cũ {_stale} phút — hệ thống có thể mất kết nối.")

# ── Map (fragment) ────────────────────────────────────────────────────────────
map_section(
    vessels_all=vessels_all,
    arrow_data_all=arrow_data_all,
    df_raw=df_raw,
    zone_event_points=zone_event_points,
    zone_hexes=zone_hexes,
    all_boundary_data=all_boundary_data,
)
