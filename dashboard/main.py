"""Ocean Guard — AIS Vessel Monitoring Dashboard."""

import pydeck as pdk
import streamlit as st
from streamlit_autorefresh import st_autorefresh

import config
import layers
import queries
from geo_layers import build_geo_boundary_layers
from zones import build_zone_hex_df, LEGEND

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Ocean Guard",
    page_icon="⚓",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── CSS — minimal light theme ─────────────────────────────────────────────────
st.markdown("""
<style>
#MainMenu, footer, header { visibility: hidden; }
[data-testid="stAppViewContainer"] { background: #f5f6f8; }
[data-testid="stMain"] { background: #f5f6f8; }

/* ── Remove bottom gray gap ── */
[data-testid="stBottom"] { display: none !important; }
[data-testid="stMainBlockContainer"] { padding-bottom: 0 !important; }
.stMainBlockContainer { padding-bottom: 0 !important; }

section[data-testid="stSidebar"] {
    background: #ffffff;
    min-width: 240px !important;
    max-width: 240px !important;
    border-right: 1px solid #e9eaec;
    box-shadow: 2px 0 8px rgba(0,0,0,0.04);
    color: #3d4148;
}
section[data-testid="stSidebar"] > div:first-child {
    padding: 24px 18px 18px;
}

/* ── Fix Streamlit widget labels in sidebar ── */
section[data-testid="stSidebar"] label,
section[data-testid="stSidebar"] label p,
section[data-testid="stSidebar"] label span,
section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
section[data-testid="stSidebar"] .stSelectbox label,
section[data-testid="stSidebar"] .stSelectbox label p {
    color: #3d4148 !important;
    opacity: 1 !important;
    visibility: visible !important;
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

.og-divider { height: 1px; background: #eeeff1; margin: 14px 0; }

.og-stat-row { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 4px; }
.og-pill {
    display: inline-flex; align-items: center; gap: 5px;
    font-size: 11px; font-weight: 500;
    padding: 3px 9px 3px 7px; border-radius: 20px; border: 1px solid;
    white-space: nowrap;
}
.og-pill-dot { width: 6px; height: 6px; border-radius: 50%; display: inline-block; }

.og-label {
    font-size: 10px; font-weight: 600; letter-spacing: 0.7px;
    text-transform: uppercase; color: #a0a4ae; margin-bottom: 8px;
}

.og-card {
    background: #f8f9fb; border: 1px solid #e9eaec;
    border-radius: 8px; padding: 12px 13px;
}
.og-card-mmsi {
    font-size: 15px; font-weight: 600; color: #0d1117;
    margin-bottom: 10px; letter-spacing: 0.2px;
}
.og-row {
    display: flex; justify-content: space-between; align-items: center;
    padding: 5px 0; border-bottom: 1px solid #eeeff1; font-size: 12px;
}
.og-row:last-child { border-bottom: none; }
.og-row-label { color: #8a8f9e; }
.og-row-value { color: #0d1117; font-weight: 500; }
.og-status-badge {
    display: inline-block; font-size: 11px; font-weight: 600;
    padding: 3px 10px; border-radius: 4px; margin-top: 10px; letter-spacing: 0.2px;
}

.og-violation-item {
    display: flex; align-items: center; gap: 7px;
    padding: 5px 0; border-bottom: 1px solid #eeeff1; font-size: 11px;
}
.og-violation-item:last-child { border-bottom: none; }

[data-testid="stToggle"] label p {
    font-size: 12px !important; font-weight: 400 !important; color: #3d4148 !important;
}
</style>
""", unsafe_allow_html=True)

# ── Predefined regions — 5 vùng kinh tế ven biển Việt Nam ────────────────────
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
        "desc": "Thanh Hóa → Bình Thuận (toàn bộ tỉnh giáp biển)",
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

# ── Auto-refresh every 5 s ────────────────────────────────────────────────────
st_autorefresh(interval=config.AUTO_REFRESH_MS, key="ais_refresh")

# ── Geo data (cached) ─────────────────────────────────────────────────────────
@st.cache_data(show_spinner=False)
def _load_eez_paths() -> list[dict]:
    return build_geo_boundary_layers().get("eez_200nm", [])

@st.cache_data(show_spinner=False)
def _load_fishing_grounds(cache_v: str = "unclos-v2-sea-only") -> list[dict]:
    """cache_v làm cache key — đổi giá trị để force re-compute khi zones.py thay đổi."""
    df = build_zone_hex_df()
    return df[["hex_id", "zone_name", "zone_type", "color"]].to_dict("records")

# ── Load live data ─────────────────────────────────────────────────────────────
df_raw       = queries.load_latest_vessels()
eez_paths    = _load_eez_paths()
zone_hexes   = _load_fishing_grounds("unclos-v2-sea-only")

vessels, arrow_data = (layers.prepare_vessel_data(df_raw)
                       if not df_raw.empty else ([], []))

# ── Summary counts ─────────────────────────────────────────────────────────────
total_v    = len(vessels)
fishing_v  = sum(1 for v in vessels if v["status"] == "Fishing")
iuu_v      = sum(1 for v in vessels if v["status"] == "IUU Suspect")
anchored_v = sum(1 for v in vessels if v["status"] == "Anchored")
underway_v = sum(1 for v in vessels if v["status"] == "Underway")

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:

    # ── Branding ─────────────────────────────────────────────────────────────
    violation_badge = (
        f"<span style='margin-left:6px;background:#FCEAEA;color:#C41C1C;"
        f"font-size:11px;font-weight:700;padding:2px 7px;border-radius:10px;"
        f"border:1px solid #f0b4b4;'>{iuu_v}</span>"
        if iuu_v else ""
    )
    st.markdown(
        "<div style='display:flex;align-items:center;gap:8px;margin-bottom:4px;'>"
        "<span style='font-size:20px;'>⚓</span>"
        "<div>"
        "<div style='font-size:15px;font-weight:600;color:#0d1117;letter-spacing:-0.2px;'>"
        f"Ocean Guard{violation_badge}</div>"
        "<div style='font-size:10px;color:#a0a4ae;margin-top:1px;'>AIS Vessel Monitoring</div>"
        "</div></div>",
        unsafe_allow_html=True,
    )

    st.markdown("<div class='og-divider'></div>", unsafe_allow_html=True)

    # ── Fleet stats ───────────────────────────────────────────────────────────
    st.markdown("<div class='og-label'>Fleet Status</div>", unsafe_allow_html=True)

    def _pill(label: str, count: int, color: str, bg: str, border: str) -> str:
        return (
            f"<span class='og-pill' style='color:{color};background:{bg};border-color:{border};'>"
            f"<span class='og-pill-dot' style='background:{color};'></span>"
            f"{count} {label}</span>"
        )

    pills_html = (
        "<div class='og-stat-row'>"
        + _pill("Total",    total_v,    "#3d4148", "#f0f1f3", "#d8d9dd")
        + _pill("Underway", underway_v, config.STATUS_HEX["Underway"], config.STATUS_BG["Underway"], "#b8d4f0")
        + "</div><div class='og-stat-row'>"
        + _pill("Fishing",  fishing_v,  config.STATUS_HEX["Fishing"],  config.STATUS_BG["Fishing"],  "#f0c8b4")
        + _pill("Anchored", anchored_v, config.STATUS_HEX["Anchored"], config.STATUS_BG["Anchored"], "#d0d0d4")
        + "</div>"
    )
    if iuu_v:
        pills_html += (
            "<div class='og-stat-row'>"
            + _pill("IUU Suspect", iuu_v,
                    config.STATUS_HEX["IUU Suspect"],
                    config.STATUS_BG["IUU Suspect"], "#f0b4b4")
            + "</div>"
        )
    st.markdown(pills_html, unsafe_allow_html=True)

    st.markdown("<div class='og-divider'></div>", unsafe_allow_html=True)

    # ── Active violations ─────────────────────────────────────────────────────
    df_violations = queries.load_active_violations()
    st.markdown("<div class='og-label'>Active Violations</div>", unsafe_allow_html=True)
    if not df_violations.empty:
        rows_html = ""
        for _, vrow in df_violations.iterrows():
            spd = round(float(vrow.get("speed", 0)), 1)
            rows_html += (
                f"<div class='og-violation-item'>"
                f"<span style='color:#C41C1C;font-size:13px;'>●</span>"
                f"<span style='font-weight:600;color:#0d1117;'>{int(vrow['mmsi'])}</span>"
                f"<span style='color:#8a8f9e;margin-left:auto;'>{spd} kn</span>"
                f"</div>"
            )
        st.markdown(f"<div style='margin-bottom:4px;'>{rows_html}</div>",
                    unsafe_allow_html=True)
    else:
        st.markdown(
            "<div style='font-size:11px;color:#b8bcc8;'>No active violations</div>",
            unsafe_allow_html=True,
        )

    st.markdown("<div class='og-divider'></div>", unsafe_allow_html=True)

    # ── Layer toggles ─────────────────────────────────────────────────────────
    st.markdown("<div class='og-label'>Map Layers</div>", unsafe_allow_html=True)
    show_zones      = st.toggle("Fishing grounds",        value=True)
    show_eez        = st.toggle("EEZ boundary (200 nm)",  value=True)
    show_heading    = st.toggle("Heading arrows",          value=True)
    show_h3         = st.toggle("H3 fishing effort",       value=False)
    show_restricted = st.toggle("Restricted zones",        value=True)
    show_trail      = st.toggle("Selected vessel trail",   value=True)
    if show_h3:
        st.markdown(
            "<div style='font-size:10px;color:#b0b4be;margin:-4px 0 4px 2px;line-height:1.5;'>"
            "ELT H3 res-7 · dùng h3_index đã lưu trong DuckDB"
            "</div>",
            unsafe_allow_html=True,
        )

    # ── Jump to region ────────────────────────────────────────────────────────
    st.markdown("<div class='og-divider'></div>", unsafe_allow_html=True)
    st.markdown("<div class='og-label'>Jump To Region</div>", unsafe_allow_html=True)
    region_name = st.selectbox(
        "region",
        list(REGIONS.keys()),
        index=0,
        label_visibility="collapsed",
        key="map_region",
    )
    _rdesc = REGIONS[region_name].get("desc", "")
    if _rdesc:
        st.markdown(
            f"<div style='font-size:10px;color:#a0a4ae;margin:-2px 0 6px 2px;"
            f"line-height:1.5;'>{_rdesc}</div>",
            unsafe_allow_html=True,
        )

    # ── Zone legend ───────────────────────────────────────────────────────────
    if show_zones:
        st.markdown("<div class='og-divider'></div>", unsafe_allow_html=True)
        st.markdown("<div class='og-label'>Zone Legend</div>", unsafe_allow_html=True)
        legend_html = ""
        for zone_type, meta in LEGEND.items():
            legend_html += (
                f"<div style='display:flex;align-items:flex-start;gap:8px;"
                f"padding:4px 0;font-size:11px;'>"
                f"<div style='width:10px;height:10px;border-radius:2px;margin-top:2px;"
                f"flex-shrink:0;background:{meta['color']};'></div>"
                f"<span style='color:#3d4148;line-height:1.4;'>{meta['label']}</span>"
                f"</div>"
            )
        if show_restricted and config.RESTRICTED_ZONES:
            legend_html += (
                "<div style='display:flex;align-items:flex-start;gap:8px;"
                "padding:4px 0;font-size:11px;'>"
                "<div style='width:10px;height:10px;border-radius:2px;margin-top:2px;"
                "flex-shrink:0;background:#DC2828;opacity:0.55;'></div>"
                "<span style='color:#3d4148;line-height:1.4;'>Restricted zone</span>"
                "</div>"
            )
        st.markdown(legend_html, unsafe_allow_html=True)

    st.markdown("<div class='og-divider'></div>", unsafe_allow_html=True)

    # ── Vessel detail ─────────────────────────────────────────────────────────
    sel_mmsi   = st.session_state.get("sel_mmsi")
    sel_vessel = next((v for v in vessels if v["mmsi"] == sel_mmsi), None)

    if sel_vessel:
        st.markdown("<div class='og-label'>Vessel Detail</div>", unsafe_allow_html=True)
        hex_c  = config.STATUS_HEX[sel_vessel["status"]]
        bg_c   = config.STATUS_BG[sel_vessel["status"]]
        nav_labels = {0: "Underway", 1: "Anchored", 5: "Moored", 7: "Fishing"}
        nav_text   = nav_labels.get(sel_vessel["nav_status"], str(sel_vessel["nav_status"]))
        hdg_text   = f"{sel_vessel['heading']}°" if sel_vessel["heading"] != 511 else "N/A"

        trip_info = queries.load_vessel_trip(sel_vessel["mmsi"])
        trip_row  = (
            f"<div class='og-row'>"
            f"<span class='og-row-label'>Trip</span>"
            f"<span class='og-row-value' style='font-size:10px;'>{trip_info['trip_id']}</span></div>"
            f"<div class='og-row'>"
            f"<span class='og-row-label'>Trip pts</span>"
            f"<span class='og-row-value'>{trip_info['points']}</span></div>"
            if trip_info else ""
        )

        st.markdown(
            f"<div class='og-card'>"
            f"<div class='og-card-mmsi'>MMSI {sel_vessel['mmsi']}</div>"
            f"<div class='og-row'><span class='og-row-label'>Speed</span>"
            f"<span class='og-row-value'>{sel_vessel['speed']} kn</span></div>"
            f"<div class='og-row'><span class='og-row-label'>Heading</span>"
            f"<span class='og-row-value'>{hdg_text}</span></div>"
            f"<div class='og-row'><span class='og-row-label'>Nav status</span>"
            f"<span class='og-row-value'>{nav_text}</span></div>"
            f"<div class='og-row'><span class='og-row-label'>Last seen</span>"
            f"<span class='og-row-value'>{sel_vessel['timestamp']}</span></div>"
            f"<div class='og-row'><span class='og-row-label'>H3 cell</span>"
            f"<span class='og-row-value' style='font-size:10px;'>{sel_vessel['h3_index']}</span></div>"
            f"{trip_row}"
            f"<div class='og-status-badge' style='color:{hex_c};background:{bg_c};'>"
            f"{sel_vessel['status']}</div>"
            f"</div>",
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            "<div style='font-size:12px;color:#b8bcc8;line-height:1.6;'>"
            "Click a vessel on the map<br>to view its details."
            "</div>",
            unsafe_allow_html=True,
        )

    # ── Footer ────────────────────────────────────────────────────────────────
    st.markdown(
        "<div style='position:absolute;bottom:18px;left:18px;right:18px;"
        "font-size:10px;color:#c0c4cc;'>"
        "Auto-refresh · 5s · ITU-R M.1371"
        "</div>",
        unsafe_allow_html=True,
    )

# ── Map layers ────────────────────────────────────────────────────────────────
map_layers: list = []
trail_path: list[dict] = []
trail_points: list[dict] = []

if sel_vessel and show_trail:
    df_trail = queries.load_vessel_trail(sel_vessel["mmsi"], limit=100)
    trail_path, trail_points = layers.prepare_vessel_trail_data(df_trail)

if show_zones and zone_hexes:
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
        pickable=True,
    ))

if show_restricted:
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

if vessels:
    map_layers.append(layers.build_vessel_layer(vessels))

if sel_vessel:
    map_layers.append(layers.build_selected_ring(sel_vessel))

if show_eez and eez_paths:
    map_layers.append(layers.build_eez_layer(eez_paths))

if show_heading and arrow_data:
    map_layers.append(layers.build_heading_layer(arrow_data))

if show_h3 and not df_raw.empty:
    lyr = layers.build_h3_density_layer(df_raw)
    if lyr:
        map_layers.append(lyr)

# ── Deck ──────────────────────────────────────────────────────────────────────
_view = REGIONS[region_name]
deck = pdk.Deck(
    map_style="https://basemaps.cartocdn.com/gl/positron-gl-style/style.json",
    initial_view_state=pdk.ViewState(
        latitude=_view["lat"],
        longitude=_view["lon"],
        zoom=_view["zoom"],
        pitch=0,
        bearing=0,
    ),
    layers=map_layers,
    tooltip=False,
)

chart = st.pydeck_chart(
    deck,
    use_container_width=True,
    on_select="rerun",
    selection_mode="single-object",
)

# ── Handle vessel click ───────────────────────────────────────────────────────
sel_objects = chart.selection.objects if chart and chart.selection else {}
hits = sel_objects.get("vessels", [])
if hits:
    st.session_state["sel_mmsi"] = hits[0].get("mmsi")
elif not sel_mmsi:
    st.session_state.pop("sel_mmsi", None)
