"""Ocean Guard — AIS Vessel Monitoring Dashboard."""

import html
import logging

import pydeck as pdk
import streamlit as st
from streamlit_autorefresh import st_autorefresh

import config
import layers
import queries
from geo_layers import build_geo_boundary_layers
from zones import build_zone_hex_df

logger = logging.getLogger(__name__)

# ── Page config ────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Ocean Guard- Nền tảng giám sát ",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── CSS ────────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
#MainMenu, footer { visibility: hidden; }
header[data-testid="stHeader"] {
    background: transparent !important;
    box-shadow: none !important;
}
header[data-testid="stHeader"] [data-testid="stToolbar"],
header[data-testid="stHeader"] [data-testid="stDecoration"],
header[data-testid="stHeader"] [data-testid="stStatusWidget"] {
    visibility: hidden !important;
}
[data-testid="collapsedControl"] {
    visibility: visible !important;
    z-index: 1000 !important;
}
[data-testid="stAppViewContainer"] { background: #f5f6f8; }
[data-testid="stMain"]             { background: #f5f6f8; }
[data-testid="stBottom"]           { display: none !important; }
[data-testid="stMainBlockContainer"] { padding-bottom: 0 !important; }
.stMainBlockContainer              { padding-bottom: 0 !important; }

/* ── Sidebar ── */
section[data-testid="stSidebar"] {
    background: #ffffff !important;
    width: 320px !important;
    min-width: 320px !important;
    max-width: 320px !important;
    border-right: 1px solid #d9dee7;
    box-shadow: 4px 0 18px rgba(15, 23, 42, 0.10);
    color: #111827;
    z-index: 5;
}
section[data-testid="stSidebar"][aria-expanded="false"] {
    width: 0 !important;
    min-width: 0 !important;
    max-width: 0 !important;
    border-right: 0 !important;
    box-shadow: none !important;
}
section[data-testid="stSidebar"] [data-testid="stSidebarContent"],
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {
    background: #ffffff !important;
    width: 320px !important;
    min-width: 320px !important;
    max-width: 320px !important;
    opacity: 1 !important;
    visibility: visible !important;
    transform: none !important;
}
section[data-testid="stSidebar"] > div:first-child {
    padding: 20px 18px 80px;
}
section[data-testid="stSidebar"] * {
    color: inherit;
}
section[data-testid="stSidebar"] label,
section[data-testid="stSidebar"] label p,
section[data-testid="stSidebar"] label span,
section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
section[data-testid="stSidebar"] .stSelectbox label p {
    color: #3d4148 !important;
    opacity: 1 !important;
    visibility: visible !important;
}

/* ── Expander in sidebar ── */
section[data-testid="stSidebar"] [data-testid="stExpander"] {
    border: 1px solid #dfe3ea !important;
    border-radius: 8px !important;
    margin-bottom: 8px !important;
    background: #ffffff !important;
}
section[data-testid="stSidebar"] [data-testid="stExpander"] details {
    background: #ffffff !important;
    border-radius: 8px !important;
}
section[data-testid="stSidebar"] details summary {
    font-size: 14px !important;
    font-weight: 700 !important;
    color: #111827 !important;
    background: #ffffff !important;
    padding: 10px 12px !important;
}
section[data-testid="stSidebar"] details summary *,
section[data-testid="stSidebar"] details summary svg {
    color: #111827 !important;
    fill: #111827 !important;
    opacity: 1 !important;
}
section[data-testid="stSidebar"] details summary:hover {
    background: #f3f6fa !important;
    border-radius: 7px !important;
}
section[data-testid="stSidebar"] details > div > div {
    padding: 8px 12px 12px !important;
}

/* ── Sidebar widgets: force light controls even when Streamlit theme is dark ── */
section[data-testid="stSidebar"] [data-testid="stTextInput"] input,
section[data-testid="stSidebar"] [data-testid="stTextInput"] input:focus {
    background: #ffffff !important;
    color: #111827 !important;
    border: 1px solid #d8dee8 !important;
    box-shadow: none !important;
    caret-color: #111827 !important;
}
section[data-testid="stSidebar"] [data-testid="stTextInput"] input::placeholder {
    color: #9aa3b2 !important;
    opacity: 1 !important;
}
section[data-testid="stSidebar"] div[data-baseweb="input"],
section[data-testid="stSidebar"] div[data-baseweb="input"] > div,
section[data-testid="stSidebar"] div[data-baseweb="select"] > div {
    background: #ffffff !important;
    color: #111827 !important;
    border-color: #d8dee8 !important;
}
section[data-testid="stSidebar"] div[data-baseweb="select"] span,
section[data-testid="stSidebar"] div[data-baseweb="select"] input {
    color: #111827 !important;
}
section[data-testid="stSidebar"] div[data-baseweb="select"] svg {
    color: #667085 !important;
    fill: #667085 !important;
}
section[data-testid="stSidebar"] [data-testid="stFormSubmitButton"] button {
    background: #eef5ff !important;
    border: 1px solid #b8d4f0 !important;
    color: #1f6fbe !important;
    font-weight: 700 !important;
}
section[data-testid="stSidebar"] [data-testid="stFormSubmitButton"] button:hover {
    background: #dfeeff !important;
    border-color: #8fbee9 !important;
    color: #155ea8 !important;
}

/* ── Map fills full viewport ── */
.block-container { padding: 0 !important; max-width: 100% !important; }
[data-testid="stDeckGlJsonChart"],
[data-testid="stDeckGlJsonChart"] > div,
[data-testid="stDeckGlJsonChart"] iframe,
iframe[title="pydeck"] {
    height: calc(100vh - 2px) !important;
    min-height: 600px !important;
    display: block;
    border: none;
}

/* ── Form — remove default border ── */
[data-testid="stForm"] { border: none !important; padding: 0 !important; }

/* ── Shared components ── */
.og-divider  { height: 1px; background: #e5e8ef; margin: 12px 0; }
.og-stat-row { display: flex; gap: 7px; flex-wrap: wrap; margin-bottom: 6px; }
.og-pill {
    display: inline-flex; align-items: center; gap: 5px;
    font-size: 12px; font-weight: 700;
    padding: 5px 10px 5px 8px; border-radius: 20px; border: 1px solid;
    white-space: nowrap;
}
.og-pill-dot { width: 6px; height: 6px; border-radius: 50%; display: inline-block; }
.og-label {
    font-size: 11px; font-weight: 800; letter-spacing: 0.6px;
    text-transform: uppercase; color: #6b7280; margin-bottom: 8px;
}
.og-card {
    background: #f8fafc; border: 1px solid #e1e6ef;
    border-radius: 8px; padding: 10px 12px;
}
.og-card-mmsi {
    font-size: 14px; font-weight: 600; color: #0d1117;
    margin-bottom: 8px; letter-spacing: 0.2px;
}
.og-row {
    display: flex; justify-content: space-between; align-items: center;
    padding: 4px 0; border-bottom: 1px solid #eeeff1; font-size: 12px;
}
.og-row:last-child { border-bottom: none; }
.og-row-label { color: #8a8f9e; }
.og-row-value { color: #0d1117; font-weight: 500; }
.og-status-badge {
    display: inline-block; font-size: 11px; font-weight: 600;
    padding: 2px 8px; border-radius: 4px; margin-top: 8px;
}
.og-violation-item {
    display: flex; align-items: center; gap: 7px;
    padding: 4px 0; border-bottom: 1px solid #eeeff1; font-size: 11px;
}
.og-violation-item:last-child { border-bottom: none; }
[data-testid="stToggle"] label p {
    font-size: 13px !important; font-weight: 600 !important; color: #374151 !important;
}
</style>
""", unsafe_allow_html=True)

# ── Predefined regions ─────────────────────────────────────────────────────────
REGIONS: dict[str, dict] = {
    "Biển Đông (toàn cảnh)": {
        "lat": 14.0, "lon": 111.0, "zoom": 5,
        "desc": "Toàn bộ vùng biển Đông Việt Nam",
    },
    "Đồng bằng sông Hồng": {
        "lat": 20.8, "lon": 107.0, "zoom": 8,
        "desc": "Hải Phòng · Quảng Ninh · Thái Bình · Nam Định · Ninh Bình",
    },
    "Trung du & Miền núi phía Bắc": {
        "lat": 20.95, "lon": 107.3, "zoom": 9,
        "desc": "Quảng Ninh — tỉnh duy nhất giáp biển (Vịnh Hạ Long)",
    },
    "Bắc Trung Bộ & Duyên hải miền Trung": {
        "lat": 15.5, "lon": 108.5, "zoom": 6,
        "desc": "Thanh Hóa → Bình Thuận",
    },
    "Đông Nam Bộ": {
        "lat": 10.4, "lon": 107.2, "zoom": 8,
        "desc": "Bà Rịa – Vũng Tàu · TP.HCM (huyện Cần Giờ)",
    },
    "Đồng bằng sông Cửu Long": {
        "lat":  9.2, "lon": 105.3, "zoom": 8,
        "desc": "Tiền Giang · Bến Tre · Trà Vinh · Sóc Trăng · Bạc Liêu · Cà Mau · Kiên Giang",
    },
}

# ── Time-window options ────────────────────────────────────────────────────────
_TIME_WINDOW_MINUTES: dict[str, int] = {
    "Last 5 minutes":  5,
    "Last 30 minutes": 30,
    "Last 1 hour":     60,
    "Last 24 hours":   1440,
}

# Maps sidebar status-filter label → internal vessel status list used for filtering
_STATUS_FILTER_MAP: dict[str, list[str]] = {
    "All":       [],
    "Active":    ["Underway"],
    "Fishing":   ["Fishing"],
    "Violation": ["IUU Suspect"],
}


def init_session_state() -> None:
    """Initialise all session-state keys exactly once per browser session."""
    defaults: dict = {
        "time_window":      "Last 1 hour",
        "status_filter":    "All",
        "search_mmsi":      None,
        "selected_mmsi":    None,
        "layer_vessels":    True,
        "layer_h3":         True,
        "layer_boundaries": True,
        "layer_restricted": True,
        "layer_track":      False,
        "track_data":       None,
        # internal / map state
        "view_override":    None,
        "_vs":              None,
        "_request_track":   False,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value

    # Migrate pre-refactor key name so existing browser sessions don't break
    if "sel_mmsi" in st.session_state:
        st.session_state.setdefault("selected_mmsi", st.session_state.pop("sel_mmsi"))
    for _obsolete in ("quick_filter", "mmsi_text", "map_region"):
        st.session_state.pop(_obsolete, None)


init_session_state()

# ── Auto-refresh ───────────────────────────────────────────────────────────────
st_autorefresh(interval=config.AUTO_REFRESH_MS, key="ais_refresh")

# ── Cached geo data ────────────────────────────────────────────────────────────
@st.cache_data(show_spinner=False)
def _load_eez_paths() -> list[dict]:
    return build_geo_boundary_layers().get("eez_200nm", [])

@st.cache_data(show_spinner=False)
def _load_fishing_grounds(cache_v: str = "unclos-v2-sea-only") -> list[dict]:
    """cache_v làm cache key — đổi giá trị để force re-compute khi zones.py thay đổi."""
    df = build_zone_hex_df()
    return df[["hex_id", "zone_name", "zone_type", "color"]].to_dict("records")

# ── Load live data ─────────────────────────────────────────────────────────────
df_raw     = queries.load_latest_vessels()
eez_paths  = _load_eez_paths()
zone_hexes = _load_fishing_grounds("unclos-v2-sea-only")

vessels_all, arrow_data_all = (
    layers.prepare_vessel_data(df_raw) if not df_raw.empty else ([], [])
)

# ── Sidebar ────────────────────────────────────────────────────────────────────
def render_sidebar(
    fleet_summary: dict,
    vessels_all: list[dict],
    sel_vessel_data: dict | None,
) -> None:
    """Render the sidebar with 5 sections. Writes to st.session_state only — no DuckDB calls."""

    # ── Section 1: LIVE OVERVIEW ──────────────────────────────────────────────
    with st.sidebar.expander("LIVE OVERVIEW", expanded=True):
        col1, col2 = st.columns(2)
        col1.metric("Total vessels",     fleet_summary["total"])
        col2.metric("Active vessels",    fleet_summary["active"])
        col3, col4 = st.columns(2)
        col3.metric("Fishing vessels",   fleet_summary["fishing"])
        col4.metric("Violation vessels", fleet_summary["violation"])
        if fleet_summary["last_updated"]:
            st.caption(f"Last updated: {fleet_summary['last_updated']}")

    # ── Section 2: FILTERS ────────────────────────────────────────────────────
    with st.sidebar.expander("FILTERS", expanded=True):
        st.radio(
            "Vessel Status",
            ["All", "Active", "Fishing", "Violation"],
            key="status_filter",
        )
        st.selectbox(
            "Time Window",
            list(_TIME_WINDOW_MINUTES.keys()),
            key="time_window",
        )
        if st.button("🔄 Refresh", key="btn_refresh", use_container_width=True):
            st.rerun()

    # ── Section 3: SEARCH ─────────────────────────────────────────────────────
    with st.sidebar.expander("SEARCH", expanded=True):
        searched = st.number_input(
            "Search by MMSI",
            min_value=574_000_000,
            max_value=574_999_999,
            step=1,
            value=None,
            key="_mmsi_widget",
            placeholder="574000000",
        )
        col_go, col_clear = st.columns(2)
        with col_go:
            if st.button("Search", key="btn_mmsi_search", use_container_width=True):
                if searched is not None:
                    mmsi_int = int(searched)
                    found = next((v for v in vessels_all if v["mmsi"] == mmsi_int), None)
                    if found:
                        st.session_state["search_mmsi"]  = mmsi_int
                        st.session_state["selected_mmsi"] = mmsi_int
                        st.session_state["view_override"] = {
                            "lat": found["lat"], "lon": found["lon"], "zoom": 11,
                        }
                    else:
                        st.toast(f"MMSI {mmsi_int} not found", icon="⚠️")
        with col_clear:
            if st.button("✕ Clear", key="btn_mmsi_clear", use_container_width=True):
                st.session_state["search_mmsi"]   = None
                st.session_state["selected_mmsi"] = None

    # ── Section 4: MAP LAYERS ─────────────────────────────────────────────────
    with st.sidebar.expander("MAP LAYERS", expanded=False):
        st.checkbox("Vessel markers",      key="layer_vessels")
        st.checkbox("H3 density heatmap",  key="layer_h3")
        st.checkbox("Maritime boundaries", key="layer_boundaries")
        st.checkbox("Restricted zones",    key="layer_restricted")

        no_vessel_selected = st.session_state.get("selected_mmsi") is None
        st.checkbox(
            "Selected vessel track",
            key="layer_track",
            disabled=no_vessel_selected,
        )
        if no_vessel_selected:
            st.caption("Select a vessel first")

    # ── Section 5: SELECTED VESSEL ────────────────────────────────────────────
    with st.sidebar.expander("SELECTED VESSEL", expanded=sel_vessel_data is not None):
        if sel_vessel_data is None:
            st.info("Click a vessel on the map to view details")
        else:
            v = sel_vessel_data
            status  = queries._resolve_status(v)
            hex_c   = config.STATUS_HEX.get(status, "#111827")
            bg_c    = config.STATUS_BG.get(status, "#f0f1f3")

            def _fmt_reg(val, unit: str = "", precision: int = 1) -> str:
                if val is None:
                    return "N/A"
                try:
                    f = float(val)
                    import math
                    return "N/A" if math.isnan(f) else f"{f:.{precision}f}{unit}"
                except (TypeError, ValueError):
                    return "N/A"

            reg_rows = ""
            if v.get("vessel_class"):
                reg_rows = (
                    f"<div class='og-row'><span class='og-row-label'>Type</span>"
                    f"<span class='og-row-value'>{html.escape(str(v['vessel_class']))}</span></div>"
                    f"<div class='og-row'><span class='og-row-label'>Length</span>"
                    f"<span class='og-row-value'>{_fmt_reg(v.get('length_m'), ' m')}</span></div>"
                    f"<div class='og-row'><span class='og-row-label'>Engine</span>"
                    f"<span class='og-row-value'>{_fmt_reg(v.get('engine_power_kw'), ' kW', 0)}</span></div>"
                    f"<div class='og-row'><span class='og-row-label'>Tonnage</span>"
                    f"<span class='og-row-value'>{_fmt_reg(v.get('tonnage_gt'), ' GT', 0)}</span></div>"
                    f"<div class='og-row'><span class='og-row-label'>Active hrs</span>"
                    f"<span class='og-row-value'>{_fmt_reg(v.get('active_hours'), ' h', 0)}</span></div>"
                    f"<div class='og-row'><span class='og-row-label'>Fishing hrs</span>"
                    f"<span class='og-row-value'>{_fmt_reg(v.get('fishing_hours'), ' h', 0)}</span></div>"
                )

            st.markdown(
                f"<div class='og-card'>"
                f"<div class='og-card-mmsi'>MMSI {v['mmsi']}</div>"
                f"<div class='og-row'><span class='og-row-label'>Speed</span>"
                f"<span class='og-row-value'>{v['speed']} kn</span></div>"
                f"<div class='og-row'><span class='og-row-label'>Nav status</span>"
                f"<span class='og-row-value'>{v['nav_status']}</span></div>"
                f"<div class='og-row'><span class='og-row-label'>H3 index</span>"
                f"<span class='og-row-value' style='font-size:10px;'>{v['h3_index']}</span></div>"
                f"<div class='og-row'><span class='og-row-label'>Violation</span>"
                f"<span class='og-row-value'>"
                f"{'Yes' if v.get('is_violation') else 'None'}"
                f"</span></div>"
                f"<div class='og-row'><span class='og-row-label'>Last seen</span>"
                f"<span class='og-row-value' style='font-size:10px;'>{v['timestamp']}</span></div>"
                f"{reg_rows}"
                f"<div class='og-status-badge' style='color:{hex_c};background:{bg_c};'>"
                f"{status}</div>"
                f"</div>",
                unsafe_allow_html=True,
            )

            col_track, col_cls = st.columns(2)
            with col_track:
                if st.button(
                    "🗺 Show track",
                    key="btn_show_track",
                    use_container_width=True,
                ):
                    # Deferred: actual query runs in the main body after this returns
                    st.session_state["_request_track"] = True
                    st.rerun()
            with col_cls:
                if st.button(
                    "✕ Clear selection",
                    key="btn_clear_sel",
                    use_container_width=True,
                ):
                    st.session_state["selected_mmsi"] = None
                    st.session_state["layer_track"]   = False
                    st.session_state["track_data"]    = None
                    st.rerun()


# ── Live data queries (upstream of sidebar so metrics are ready) ───────────────
_tw_minutes: int = _TIME_WINDOW_MINUTES.get(
    st.session_state.get("time_window", "Last 1 hour"), 60
)
fleet_summary: dict = queries.load_fleet_summary(_tw_minutes)

# ── Resolve selected vessel from in-memory list ────────────────────────────────
_sel_mmsi: int | None = st.session_state.get("selected_mmsi")
sel_vessel_data: dict | None = next(
    (v for v in vessels_all if v["mmsi"] == _sel_mmsi), None
)

# ── Deferred track load (triggered by "Show track" button in Section 5) ────────
if st.session_state.pop("_request_track", False) and _sel_mmsi:
    _df_trail = queries.load_vessel_trail(_sel_mmsi, limit=300)
    st.session_state["track_data"]  = _df_trail
    st.session_state["layer_track"] = True

# ── Render sidebar ─────────────────────────────────────────────────────────────
render_sidebar(fleet_summary, vessels_all, sel_vessel_data)

# ── Apply status filter ────────────────────────────────────────────────────────
_status_filter: list[str] = _STATUS_FILTER_MAP.get(
    st.session_state.get("status_filter", "All"), []
)

if _status_filter:
    _filtered = [
        (v, a) for v, a in zip(vessels_all, arrow_data_all)
        if v["status"] in _status_filter
    ]
    vessels    = [v for v, _ in _filtered]
    arrow_data = [a for _, a in _filtered]
else:
    vessels    = vessels_all
    arrow_data = arrow_data_all

# When a vessel is filtered out its dot is gone — suppress ring and trail too.
sel_vessel_on_map = (
    sel_vessel_data
    if sel_vessel_data and (
        not _status_filter or sel_vessel_data["status"] in _status_filter
    )
    else None
)

# ── Trail for selected vessel ─────────────────────────────────────────────────
# Track data is populated by "Show track" button (deferred load above).
trail_path:   list[dict] = []
trail_points: list[dict] = []
_track_df = st.session_state.get("track_data")
if (
    st.session_state.get("layer_track")
    and _track_df is not None
    and not _track_df.empty
):
    trail_path, trail_points = layers.prepare_vessel_trail_data(_track_df)

# ── Build map layers ──────────────────────────────────────────────────────────
map_layers: list = []

_show_boundaries = st.session_state.get("layer_boundaries", True)

if _show_boundaries and zone_hexes:
    map_layers.append(pdk.Layer(
        "H3HexagonLayer",
        id="fishing_grounds",
        data=zone_hexes,
        get_hexagon="hex_id",
        get_fill_color="color",
        extruded=False,
        filled=True,
        stroked=True,
        get_line_color=[180, 180, 180, 40],
        line_width_min_pixels=1,
        opacity=1.0,
        pickable=False,
    ))

if st.session_state.get("layer_restricted", True):
    lyr = layers.build_restricted_zones_layer(config.RESTRICTED_ZONES)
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

if st.session_state.get("layer_vessels", True) and vessels:
    map_layers.append(layers.build_vessel_layer(vessels))

if sel_vessel_on_map:
    map_layers.append(layers.build_selected_ring(sel_vessel_on_map))

if _show_boundaries and eez_paths:
    map_layers.append(layers.build_eez_layer(eez_paths))

if arrow_data:
    map_layers.append(layers.build_heading_layer(arrow_data))

if st.session_state.get("layer_h3", True) and not df_raw.empty:
    lyr = layers.build_h3_density_layer(df_raw)
    if lyr:
        map_layers.append(lyr)

# ── Resolve view state ─────────────────────────────────────────────────────────
# Priority: MMSI search override → cached pan/zoom → region default.
# Caching in session_state preserves map position across auto-refreshes.
_view_override = st.session_state.get("view_override")
if _view_override:
    view_lat  = _view_override["lat"]
    view_lon  = _view_override["lon"]
    view_zoom = _view_override["zoom"]
    st.session_state["_vs"] = (view_lat, view_lon, view_zoom)
elif st.session_state.get("_vs"):
    view_lat, view_lon, view_zoom = st.session_state["_vs"]
else:
    _default = REGIONS["Biển Đông (toàn cảnh)"]
    view_lat, view_lon, view_zoom = _default["lat"], _default["lon"], _default["zoom"]
    st.session_state["_vs"] = (view_lat, view_lon, view_zoom)

# ── Deck ──────────────────────────────────────────────────────────────────────
deck = pdk.Deck(
    map_style="https://basemaps.cartocdn.com/gl/positron-gl-style/style.json",
    initial_view_state=pdk.ViewState(
        latitude=view_lat,
        longitude=view_lon,
        zoom=view_zoom,
        min_zoom=4,
        max_zoom=14,
        pitch=0,
        bearing=0,
    ),
    layers=map_layers,
    tooltip={
        "html": (
            "<div style='font-family:system-ui,sans-serif;font-size:12px;'>"
            "<b style='font-size:13px;color:#0d1117;'>MMSI {mmsi}</b><br/>"
            "Tốc độ: <b>{speed} kn</b><br/>"
            "Trạng thái: <b>{status}</b><br/>"
            "<span style='color:#8a8f9e;font-size:10px;'>{timestamp}</span>"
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
    use_container_width=True,
    on_select="rerun",
    selection_mode="single-object",
)

# ── Handle vessel click ────────────────────────────────────────────────────────
sel_objects = chart.selection.objects if chart and chart.selection else {}
hits = sel_objects.get("vessels", [])
if hits:
    clicked_mmsi = hits[0].get("mmsi")
    if st.session_state.get("selected_mmsi") != clicked_mmsi:
        st.session_state["selected_mmsi"] = clicked_mmsi
        st.session_state["layer_track"]   = False
        st.session_state["track_data"]    = None
        st.session_state.pop("view_override", None)
        st.rerun()
