"""Ocean Guard — AIS Vessel Monitoring Dashboard.

Entry point duy nhất. Chỉ chứa logic điều phối (orchestration):
  - Cấu hình trang + CSS
  - Tải dữ liệu
  - Gọi các component: sidebar, vessel_panel, map layers, deck
"""

import logging

import pydeck as pdk
import streamlit as st

import config
import layers
from data_loaders import (
    load_all_boundary_layers,
    load_css,
    load_live_bundle,
    load_live_zone_events,
    load_vessels_prepared,
    load_violation_history,
)
from formatters import (
    clamp_map_zoom,
    fmt_alert_speed,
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


# ── Map section (fragment — tự refresh 60s + tự nạp dữ liệu, không re-run toàn trang) ─

@st.fragment(run_every="60s")
def map_section() -> None:
    # ── Tự nạp dữ liệu live (cached) — tick 60s không chạy lại script cha ──────
    _bust = st.session_state.get("_cache_bust", 0)
    _tw_minutes = TIME_WINDOW_MINUTES.get(
        st.session_state.get("time_window", "1 giờ gần đây"), 60
    )
    _bundle = load_live_bundle(_tw_minutes, _bust)
    _fleet  = _bundle["fleet"]
    vessels_all, arrow_data_all = load_vessels_prepared(
        _fleet.get("window_end"), _tw_minutes, _bust, _bundle["vessels"],
    )
    all_boundary_data = load_all_boundary_layers()

    zone_event_points: list[dict] = []
    if st.session_state.get("layer_zone_alerts", True):
        _zone_events = load_live_zone_events(_bust)
        if _zone_events:
            zone_event_points = layers.prepare_zone_events_data(_zone_events)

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
    trail_labels: list[dict] = []
    _track_df = st.session_state.get("track_data_fragment")
    _track_on = bool(
        st.session_state.get("layer_track_fragment")
        and _track_df is not None
        and not getattr(_track_df, "empty", True)
    )
    if _track_on:
        trail_path, trail_points = layers.prepare_vessel_trail_data(_track_df)
        trail_labels = layers.prepare_trail_time_labels(trail_points)
        # Focus mode: solo vessel + trail; ẩn fleet khác / arrows / zone events.
        # track_mmsi_fragment giữ identity khi live window drop sel_mmsi.
        _focus_mmsi = sel_mmsi
        if _focus_mmsi is None:
            _raw_tm = st.session_state.get("track_mmsi_fragment")
            try:
                _focus_mmsi = int(_raw_tm) if _raw_tm is not None else None
            except (TypeError, ValueError):
                _focus_mmsi = None
        if _focus_mmsi is not None:
            vessels = [v for v in vessels if v.get("mmsi") == _focus_mmsi]
            # Prefer live vessel from unfiltered list if status-filter hid it
            if not vessels and sel_vessel_data:
                vessels = [sel_vessel_data]
            if sel_vessel_data:
                sel_vessel_on_map = sel_vessel_data
        else:
            # Trail still on but no known MMSI — trail-only, no fleet markers
            vessels = []
        arrow_data = []
        zone_event_points = []
        # Fit viewport once when track turns on (vessel_panel sets the flag)
        if st.session_state.pop("track_fit_pending", False) and trail_points:
            _vp = layers.trail_viewport(trail_points)
            if _vp:
                st.session_state["view_override_fragment"] = _vp

    # ── Build map layers ───────────────────────────────────────────────────────
    map_layers: list = []
    _show_boundaries = st.session_state.get("layer_boundaries_and_zones", True)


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

        # Nhãn EEZ trên bản đồ đã bỏ — chú giải sidebar + đường ranh giới vàng đã thể hiện.

    if zone_event_points:
        ze_lyr = layers.build_zone_events_layer(zone_event_points)
        if ze_lyr:
            map_layers.append(ze_lyr)

    if trail_path:
        lyr = layers.build_selected_trail_layer(trail_path)
        if lyr:
            map_layers.append(lyr)

    if trail_points:
        lyr = layers.build_trail_points_layer(trail_points)
        if lyr:
            map_layers.append(lyr)

    if trail_labels:
        lyr = layers.build_trail_time_labels_layer(trail_labels)
        if lyr:
            map_layers.append(lyr)

    if vessels:
        map_layers.append(layers.build_vessel_layer(vessels))

    if sel_vessel_on_map:
        map_layers.append(layers.build_selected_ring(sel_vessel_on_map))

    if arrow_data and not _track_on:
        map_layers.append(layers.build_heading_layer(arrow_data))

    # ── Resolve view state ─────────────────────────────────────────────────────
    _view_override = st.session_state.get("view_override_fragment")
    _locked_view   = True  # dragPan luôn tắt — bản đồ cố định tại vùng biển VN

    if _view_override:
        # Region selector hoặc click tàu luôn được ưu tiên, kể cả khi đang lock.
        # Lock chỉ ngăn người dùng kéo tay — không ngăn điều hướng có chủ đích.
        view_lat  = _view_override["lat"]
        view_lon  = _view_override["lon"]
        view_zoom = clamp_map_zoom(_view_override["zoom"])
        st.session_state.pop("view_override_fragment", None)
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
        key="live_map_deck",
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
            st.session_state.pop("track_mmsi_fragment", None)
            st.session_state.pop("track_fit_pending", None)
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

# ── Tải dữ liệu top-level (cho sidebar filters, modal, thanh tìm kiếm) ────────
# Map + alert feed tự nạp dữ liệu trong fragment riêng (tự refresh 60s), nên
# top-level chỉ giữ những gì cần cho phần render-một-lần mỗi full rerun.
_bust       = st.session_state.get("_cache_bust", 0)
_tw_minutes = TIME_WINDOW_MINUTES.get(
    st.session_state.get("time_window", "1 giờ gần đây"), 60
)

_live_bundle      = load_live_bundle(_tw_minutes, _bust)
fleet_summary     = _live_bundle["fleet"]
_db_status_cached = _live_bundle["db"]

vessels_all, _ = load_vessels_prepared(
    fleet_summary.get("window_end"),
    _tw_minutes,
    _bust,
    _live_bundle["vessels"],
)

violation_history = [
    {**row, "detail": fmt_alert_speed(row.get("speed"))}
    for row in load_violation_history(_bust)
]

# ── Sidebar (overview + alerts là fragment tự refresh bên trong) ─────────────
render_sidebar(fleet_summary)

# ── Violation history modal ───────────────────────────────────────────────────
_modal_mmsi = st.session_state.get("modal_open_mmsi")
if _modal_mmsi is not None:
    show_violation_history_modal(
        init_mmsi=int(_modal_mmsi),
        violation_history=violation_history,
        vessels_all=vessels_all,
    )

# ── Thanh tìm kiếm nổi trên bản đồ ──────────────────────────────────────────
render_map_search(vessels_all)

# ── Staleness banner (hiện khi dữ liệu live > 5 phút không cập nhật) ─────────
_stale = live_staleness_minutes(_db_status_cached)
if _stale is not None and _stale > 5:
    st.warning(f"⚠️ Dữ liệu live đã cũ {_stale} phút — hệ thống có thể mất kết nối.")

# ── Map (fragment — tự nạp dữ liệu + tự refresh 60s) ─────────────────────────
map_section()
