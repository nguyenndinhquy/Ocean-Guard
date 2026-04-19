"""
Ocean Guard — AIS Vessel Monitoring Dashboard
Single-file Streamlit implementation.
"""

import math
import os

import duckdb
import pandas as pd
import pydeck as pdk
import streamlit as st
from streamlit_autorefresh import st_autorefresh

from geo_layers import build_geo_boundary_layers

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Ocean Guard",
    page_icon="⚓",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── CSS ───────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
#MainMenu, footer, header { visibility: hidden; }

section[data-testid="stSidebar"] {
    background: #ffffff;
    min-width: 220px !important;
    max-width: 220px !important;
    border-right: 0.5px solid #e8e8e8;
}
section[data-testid="stSidebar"] > div:first-child {
    padding: 20px 16px 16px;
}

.block-container {
    padding: 0 !important;
    max-width: 100% !important;
}
iframe[title="pydeck"] {
    height: 100vh !important;
    display: block;
}

/* Toggle label sizing */
[data-testid="stToggle"] label p {
    font-size: 13px !important;
    font-weight: 400 !important;
    color: #1a1a1a !important;
}
</style>
""", unsafe_allow_html=True)

# ── Constants ─────────────────────────────────────────────────────────────────
DB_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "db", "ocean_guard.db")
ARROW_LEN_DEG = 0.06   # ~6 km visual arrow length

STATUS_COLOR = {
    "Underway":    [55,  138, 221],
    "Fishing":     [216,  90,  48],
    "IUU Suspect": [226,  75,  74],
    "Anchored":    [136, 135, 128],
}
STATUS_HEX = {
    "Underway":    "#3789DD",
    "Fishing":     "#D85A30",
    "IUU Suspect": "#E24B4A",
    "Anchored":    "#888780",
}

# ── Auto-refresh every 5 s ────────────────────────────────────────────────────
st_autorefresh(interval=5000, key="ais_refresh")

# ── Cached geo data ───────────────────────────────────────────────────────────
@st.cache_data(show_spinner=False)
def load_eez_paths() -> list[dict]:
    return build_geo_boundary_layers().get("eez_200nm", [])


# ── Live vessel data from DuckDB ──────────────────────────────────────────────
def load_vessels() -> pd.DataFrame:
    if not os.path.exists(DB_PATH):
        return pd.DataFrame()
    for _ in range(3):
        try:
            conn = duckdb.connect(DB_PATH, read_only=True)
            df = conn.execute("""
                SELECT mmsi, lat, lon, speed, timestamp
                FROM (
                    SELECT *,
                        ROW_NUMBER() OVER (PARTITION BY mmsi ORDER BY timestamp DESC) AS rn
                    FROM raw_vms
                )
                WHERE rn = 1
            """).fetchdf()
            conn.close()
            # Fill optional AIS fields with defaults (schema may not have them yet)
            df["heading"]      = df.get("heading",      511)
            df["nav_status"]   = df.get("nav_status",     0)
            df["is_fishing"]   = df.get("is_fishing",  False)
            df["is_violation"] = df.get("is_violation", False)
            return df
        except Exception:
            import time; time.sleep(0.3)
    return pd.DataFrame()


def _status(row: dict) -> str:
    if row["is_violation"]:  return "IUU Suspect"
    if row["is_fishing"] or row["nav_status"] == 7: return "Fishing"
    if row["nav_status"] == 1: return "Anchored"
    return "Underway"


def _arrow_end(lat: float, lon: float, heading: int) -> list[float]:
    if heading == 511:
        return [lon, lat]
    rad = math.radians(heading)
    return [
        lon + ARROW_LEN_DEG * math.sin(rad),
        lat + ARROW_LEN_DEG * math.cos(rad),
    ]


# ── Load data ─────────────────────────────────────────────────────────────────
df_raw     = load_vessels()
eez_paths  = load_eez_paths()

vessels    : list[dict] = []
arrow_data : list[dict] = []

if not df_raw.empty:
    for _, row in df_raw.iterrows():
        heading = int(row["heading"]) if pd.notna(row["heading"]) else 511
        status  = _status({
            "is_violation": bool(row.get("is_violation", False)),
            "is_fishing":   bool(row.get("is_fishing",   False)),
            "nav_status":   int(row.get("nav_status", 0)),
        })
        v = {
            "mmsi":       int(row["mmsi"]),
            "lat":        float(row["lat"]),
            "lon":        float(row["lon"]),
            "speed":      round(float(row["speed"]), 1),
            "heading":    heading,
            "nav_status": int(row.get("nav_status", 0)),
            "is_fishing": bool(row.get("is_fishing", False)),
            "is_violation": bool(row.get("is_violation", False)),
            "timestamp":  str(row["timestamp"])[:19].replace("T", " "),
            "status":     status,
            "color":      STATUS_COLOR[status],
        }
        vessels.append(v)
        arrow_data.append({
            "src": [float(row["lon"]), float(row["lat"])],
            "dst": _arrow_end(float(row["lat"]), float(row["lon"]), heading),
        })

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    # ── Section 1 — Branding ─────────────────────────────────────────────────
    st.markdown(
        "<div style='font-size:17px;font-weight:500;color:#0d1117;letter-spacing:0.2px;'>"
        "⚓&nbsp; Ocean Guard"
        "</div>"
        "<div style='font-size:11px;color:#9a9a9a;margin-top:3px;'>AIS Vessel Monitoring</div>",
        unsafe_allow_html=True,
    )
    st.markdown(
        "<hr style='border:none;border-top:0.5px solid #e8e8e8;margin:14px 0;'/>",
        unsafe_allow_html=True,
    )

    # ── Section 2 — Layer toggles ─────────────────────────────────────────────
    show_eez     = st.toggle("EEZ boundary",        value=True)
    show_heading = st.toggle("Vessel heading",       value=True)
    show_h3      = st.toggle("H3 fishing density",   value=False)
    if show_h3:
        st.markdown(
            "<div style='font-size:10px;color:#aaaaaa;margin-top:-4px;margin-bottom:10px;"
            "line-height:1.5;'>"
            "H3 Resolution 9 · ~0.1 km²/cell · O(1) lookup"
            "</div>",
            unsafe_allow_html=True,
        )

    st.markdown(
        "<hr style='border:none;border-top:0.5px solid #e8e8e8;margin:14px 0;'/>",
        unsafe_allow_html=True,
    )

    # ── Section 3 — Vessel info panel ────────────────────────────────────────
    sel_mmsi   = st.session_state.get("sel_mmsi")
    sel_vessel = next((v for v in vessels if v["mmsi"] == sel_mmsi), None)

    if sel_vessel:
        sc = STATUS_HEX[sel_vessel["status"]]
        st.markdown(
            "<div style='font-size:10px;color:#9a9a9a;font-weight:400;"
            "text-transform:uppercase;letter-spacing:0.5px;'>Vessel</div>"
            f"<div style='font-size:16px;font-weight:500;color:#0d1117;margin:3px 0 12px;'>"
            f"{sel_vessel['mmsi']}</div>",
            unsafe_allow_html=True,
        )

        def _info_row(label: str, value: str) -> None:
            st.markdown(
                f"<div style='display:flex;justify-content:space-between;align-items:center;"
                f"font-size:12px;padding:5px 0;border-bottom:0.5px solid #f2f2f2;'>"
                f"<span style='color:#9a9a9a;'>{label}</span>"
                f"<span style='color:#0d1117;font-weight:500;'>{value}</span>"
                f"</div>",
                unsafe_allow_html=True,
            )

        _info_row("Speed",      f"{sel_vessel['speed']} kn")
        _info_row("Heading",    f"{sel_vessel['heading']}°" if sel_vessel["heading"] != 511 else "N/A")
        _info_row("Last seen",  sel_vessel["timestamp"])
        st.markdown(
            f"<div style='margin-top:10px;'>"
            f"<span style='background:{sc};color:#fff;font-size:11px;"
            f"padding:3px 9px;border-radius:4px;font-weight:500;'>"
            f"{sel_vessel['status']}"
            f"</span></div>",
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            "<div style='font-size:12px;color:#c0c0c0;'>Select a vessel on the map</div>",
            unsafe_allow_html=True,
        )

# ── Map layers ────────────────────────────────────────────────────────────────
layers: list = []

# Layer 1 — Vessel dots (all)
if vessels:
    layers.append(pdk.Layer(
        "ScatterplotLayer",
        id="vessels",
        data=vessels,
        get_position="[lon, lat]",
        get_fill_color="color",
        get_radius=4000,
        radius_min_pixels=4,
        radius_max_pixels=6,
        pickable=True,
        stroked=False,
        filled=True,
        auto_highlight=False,
    ))

# Layer 1b — Selected vessel ring
if sel_vessel:
    layers.append(pdk.Layer(
        "ScatterplotLayer",
        id="vessel_ring",
        data=[sel_vessel],
        get_position="[lon, lat]",
        get_fill_color=[255, 255, 255, 0],
        get_line_color=[255, 255, 255, 180],
        get_radius=6500,
        radius_min_pixels=7,
        radius_max_pixels=10,
        pickable=False,
        stroked=True,
        filled=True,
        line_width_min_pixels=1,
    ))

# Layer 2 — EEZ boundary
if show_eez and eez_paths:
    layers.append(pdk.Layer(
        "PathLayer",
        id="eez",
        data=eez_paths,
        get_path="path",
        get_color=[250, 200, 60, 140],
        get_width=1500,
        width_min_pixels=1,
        width_max_pixels=2,
        pickable=False,
        joint_rounded=True,
        cap_rounded=True,
    ))

# Layer 3 — Heading arrows
if show_heading and arrow_data:
    layers.append(pdk.Layer(
        "LineLayer",
        id="headings",
        data=arrow_data,
        get_source_position="src",
        get_target_position="dst",
        get_color=[255, 255, 255, 100],
        get_width=1,
        width_min_pixels=1,
        pickable=False,
    ))

# Layer 4 — H3 fishing density
if show_h3 and not df_raw.empty and "is_fishing" in df_raw.columns:
    try:
        import h3 as h3lib
        fishing_rows = df_raw[df_raw["is_fishing"] == True]
        if not fishing_rows.empty:
            counts: dict[str, int] = {}
            for _, r in fishing_rows.iterrows():
                cell = h3lib.latlng_to_cell(float(r["lat"]), float(r["lon"]), 9)
                counts[cell] = counts.get(cell, 0) + 1
            max_cnt = max(counts.values())
            h3_data = [
                {
                    "hex_id": cell,
                    "color": [
                        255,
                        max(50, int(140 * (1 - cnt / max_cnt))),
                        0,
                        int(255 * 0.35),
                    ],
                }
                for cell, cnt in counts.items()
            ]
            layers.append(pdk.Layer(
                "H3HexagonLayer",
                id="h3_density",
                data=h3_data,
                get_hexagon="hex_id",
                get_fill_color="color",
                extruded=False,
                filled=True,
                stroked=False,
                opacity=0.35,
                pickable=False,
            ))
    except Exception:
        pass

# ── Deck ──────────────────────────────────────────────────────────────────────
deck = pdk.Deck(
    map_style="https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json",
    initial_view_state=pdk.ViewState(
        latitude=13.0,
        longitude=110.5,
        zoom=4.5,
        pitch=0,
        bearing=0,
    ),
    layers=layers,
    tooltip=False,
)

chart = st.pydeck_chart(
    deck,
    use_container_width=True,
    height=800,
    on_select="rerun",
    selection_mode="single-object",
)

# ── Handle vessel click → session state ───────────────────────────────────────
sel_objects = chart.selection.objects if chart and chart.selection else {}
hits = sel_objects.get("vessels", [])
if hits:
    st.session_state["sel_mmsi"] = hits[0].get("mmsi")
elif not sel_mmsi:
    st.session_state.pop("sel_mmsi", None)
