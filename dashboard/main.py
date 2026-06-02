"""Ocean Guard — AIS Vessel Monitoring Dashboard."""

from datetime import date, datetime, timedelta
import html
import logging
import os

import pandas as pd
import pydeck as pdk
import streamlit as st
from streamlit_autorefresh import st_autorefresh

import config
import layers
import queries
from geo_layers import build_geo_boundary_layers, build_fao_zone_paths
from status import resolve_status, status_label
from zones import build_zone_hex_df

logger = logging.getLogger(__name__)

# Nhãn nguồn marker mặc định — dùng làm hằng số để tránh lệch chuỗi (P0).
MAP_SOURCE_LIVE_LATEST = "Live latest"

# ── Page config ────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Ocean Guard- Nền tảng giám sát",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── CSS ────────────────────────────────────────────────────────────────────────
def _load_css(filename: str) -> None:
    css_path = os.path.join(os.path.dirname(__file__), filename)
    try:
        with open(css_path, encoding="utf-8") as _f:
            st.markdown(f"<style>{_f.read()}</style>", unsafe_allow_html=True)
    except FileNotFoundError:
        pass

_load_css("styles.css")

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
    "5 phút gần đây":   5,
    "30 phút gần đây":  30,
    "1 giờ gần đây":    60,
    "24 giờ gần đây":   1440,
}

# Maps sidebar status-filter label → internal vessel status list used for filtering
_STATUS_FILTER_MAP: dict[str, list[str]] = {
    "Tất cả":          [],
    "Đang hoạt động":  ["Underway"],
    "Đánh cá":         ["Fishing"],
    "Vi phạm":         ["IUU Suspect"],
    "Ngoài vùng":      ["Outside Zone"],
}


def init_session_state() -> None:
    """Initialise all session-state keys exactly once per browser session."""
    defaults: dict = {
        "time_window":      "1 giờ gần đây",
        "status_filter":    "Tất cả",
        "search_mmsi":      None,
        "selected_mmsi":    None,
        "layer_vessels":    True,
        "layer_h3":         True,
        "layer_boundaries": True,
        "layer_restricted": True,
        "layer_zone_events": True,
        "layer_fao":        False,
        "layer_track":      False,
        "layer_historical": False,
        "hist_vessel_class":    "All",
        "hist_fishing_only":    True,
        "hist_max_cells":       3000,
        "hist_quarter":         "Tùy chọn",
        "hist_effective_start": None,
        "hist_effective_end":   None,
        "track_data":       None,
        # auto-refresh
        "live_autorefresh": False,
        "autorefresh_secs": 30,
        # map source markers
        "map_source":             "Live latest",
        "map_source_last":        "Live latest",
        "map_source_data":        None,
        "map_source_loaded":      "Live latest",
        "map_source_summary":     None,
        "map_source_until_idx":   None,
        "map_source_mmsi":        None,
        "map_source_ts_range":    "Last 24 hours",
        "map_source_date_range":  None,
        "map_source_max_markers": 1000,
        # region navigation
        "selected_region":      "Biển Đông (toàn cảnh)",
        "selected_region_last": "Biển Đông (toàn cảnh)",
        # internal / map state
        "view_override":    None,
        "_vs":              None,
        "_request_track":   False,
        "_request_clear_selection": False,
        "_request_disable_track":   False,
        "_cache_bust":      0,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value

    # Migrate pre-refactor key name so existing browser sessions don't break
    if "sel_mmsi" in st.session_state:
        st.session_state.setdefault("selected_mmsi", st.session_state.pop("sel_mmsi"))
    for _obsolete in (
        "quick_filter", "mmsi_text", "map_region",
        # timeline keys replaced by map_source_* flow (v2 refactor)
        "timeline_source", "timeline_mmsi", "timeline_date", "timeline_ts_range",
        "timeline_data", "timeline_loaded_source", "timeline_until_idx",
    ):
        st.session_state.pop(_obsolete, None)


init_session_state()

# ── Migration: reset stale auto-refresh from old browser sessions ──────────────
if not st.session_state.get("_refresh_migrated_v2"):
    st.session_state["live_autorefresh"]    = False
    st.session_state["_refresh_migrated_v2"] = True

# ── Auto-refresh (conditional, off by default) ─────────────────────────────────
if st.session_state.get("live_autorefresh"):
    _refresh_ms = int(st.session_state.get("autorefresh_secs", 30)) * 1000
    st_autorefresh(interval=_refresh_ms, key="ais_refresh")

# ── Cached geo data ────────────────────────────────────────────────────────────
@st.cache_data(show_spinner=False)
def _load_all_boundary_layers() -> dict[str, list[dict]]:
    return build_geo_boundary_layers()

@st.cache_data(show_spinner=False)
def _load_maritime_zone_hexes(cache_v: str = "unclos-v2-sea-only") -> list[dict]:
    """Vùng biển UNCLOS (nội thủy/lãnh hải/tiếp giáp/EEZ) phân loại theo H3 hex.

    cache_v làm cache key — đổi giá trị để force re-compute khi zones.py thay đổi.
    """
    df = build_zone_hex_df()
    _required = {"hex_id", "zone_name", "zone_type", "color"}
    if df is None or df.empty or not _required.issubset(df.columns):
        return []
    return df[["hex_id", "zone_name", "zone_type", "color"]].to_dict("records")


@st.cache_data(show_spinner=False)
def _load_fao_zone_paths(cache_v: str = "fao-71-v1") -> list[dict]:
    """Đường biên FAO Zone 71 (Tây Trung Thái Bình Dương). [] nếu thiếu shapefile."""
    return build_fao_zone_paths([71])

@st.cache_data(show_spinner=False)
def _load_historical_metadata(cache_v: str = "ais-2024-v1") -> dict:
    return queries.load_historical_metadata()

@st.cache_data(show_spinner=False)
def _load_historical_summary(
    start_date: str,
    end_date: str,
    vessel_class: str,
    fishing_only: bool,
) -> dict:
    return queries.load_historical_summary(
        start_date, end_date, vessel_class, fishing_only
    )

@st.cache_data(show_spinner=False)
def _load_historical_activity(
    start_date: str,
    end_date: str,
    vessel_class: str,
    fishing_only: bool,
    max_cells: int,
) -> list[dict]:
    df = queries.load_historical_activity(
        start_date, end_date, vessel_class, fishing_only, max_cells
    )
    return df.to_dict("records") if not df.empty else []

@st.cache_data(show_spinner=False)
def _load_historical_top_vessels(
    start_date: str,
    end_date: str,
    vessel_class: str,
    fishing_only: bool,
) -> list[dict]:
    df = queries.load_historical_top_vessels(
        start_date, end_date, vessel_class, fishing_only
    )
    return df.to_dict("records") if not df.empty else []


@st.cache_data(ttl=5, show_spinner=False)
def _load_live_bundle(time_window_minutes: int, _bust: int = 0) -> dict:
    """Vessels + fleet summary + DB status — single connection, single anchor.

    Cached 5 s to absorb rapid reruns (map clicks, sidebar interactions).
    Manual refresh increments _bust to force cache eviction.
    """
    return queries.load_live_dashboard_bundle(time_window_minutes)


@st.cache_data(ttl=5, show_spinner=False)
def _load_active_violations(_bust: int = 0) -> list[dict]:
    df = queries.load_active_violations()
    return df.to_dict("records") if not df.empty else []


@st.cache_data(ttl=5, show_spinner=False)
def _load_outside_zone_vessels(_bust: int = 0) -> list[dict]:
    df = queries.load_outside_zone_vessels()
    return df.to_dict("records") if not df.empty else []


@st.cache_data(ttl=5, show_spinner=False)
def _load_recent_zone_events(_bust: int = 0) -> list[dict]:
    df = queries.load_recent_zone_events(limit=20, minutes=60)
    return df.to_dict("records") if not df.empty else []


def _coerce_date_range(value, min_date: date, max_date: date) -> tuple[date, date]:
    if isinstance(value, (list, tuple)) and len(value) >= 2:
        start, end = value[0], value[1]
    elif isinstance(value, date):
        start = end = value
    else:
        start, end = min_date, max_date
    if start > end:
        start, end = end, start
    return start, end


def _clear_map_source_cache() -> None:
    st.session_state["map_source_data"] = None
    st.session_state["map_source_summary"] = None
    st.session_state["map_source_until_idx"] = None
    st.session_state["map_source_loaded"] = st.session_state.get(
        "map_source", MAP_SOURCE_LIVE_LATEST
    )


def _fmt_count(value) -> str:
    try:
        return f"{int(value):,}"
    except (TypeError, ValueError):
        return "N/A"


def _fmt_alert_time(value) -> str:
    return str(value)[:19].replace("T", " ") if value else "N/A"


def _fmt_alert_speed(value) -> str:
    if value is None:
        return "N/A"
    try:
        return f"{float(value):.1f} kn"
    except (TypeError, ValueError):
        return "N/A"


def _fmt_alert_mmsi(value) -> str:
    if value is None:
        return "N/A"
    try:
        return str(int(value))
    except (TypeError, ValueError):
        return str(value)


def _fmt_zone_event(row: dict) -> str:
    event = str(row.get("event") or "").lower()
    event_vi = {"entered": "Vào", "exited": "Ra"}.get(event, event or "?")
    zone_type = str(row.get("zone_type") or "N/A").replace("_", " ")
    return f"{event_vi} · {zone_type}"


def _render_alert_rows(
    rows: list[dict],
    empty_message: str,
    detail_key: str,
) -> None:
    if not rows:
        st.caption(empty_message)
        return

    for row in rows:
        timestamp = _fmt_alert_time(row.get("timestamp"))
        st.markdown(
            f"<div class='og-violation-item'>"
            f"<span><b>{html.escape(_fmt_alert_mmsi(row.get('mmsi')))}</b></span>"
            f"<span>{html.escape(str(row.get(detail_key, 'N/A')))}</span>"
            f"<span style='font-size:10px;'>{html.escape(timestamp)}</span>"
            f"</div>",
            unsafe_allow_html=True,
        )

# ── Load live data (single bundle = single anchor, no race condition) ──────────
_bust       = st.session_state.get("_cache_bust", 0)
_tw_minutes = _TIME_WINDOW_MINUTES.get(
    st.session_state.get("time_window", "Last 1 hour"), 60
)
_live_bundle      = _load_live_bundle(_tw_minutes, _bust)
df_raw            = _live_bundle["vessels"]
fleet_summary     = _live_bundle["fleet"]
_db_status_cached = _live_bundle["db"]
alert_data = {
    "violations": [
        {**row, "detail": _fmt_alert_speed(row.get("speed"))}
        for row in _load_active_violations(_bust)
    ],
    "outside_zone": [
        {**row, "detail": _fmt_alert_speed(row.get("speed"))}
        for row in _load_outside_zone_vessels(_bust)
    ],
    "zone_events": [
        {**row, "detail": _fmt_zone_event(row)}
        for row in _load_recent_zone_events(_bust)
    ],
}

all_boundary_data = _load_all_boundary_layers()
zone_hexes        = _load_maritime_zone_hexes("unclos-v2-sea-only")

vessels_all, arrow_data_all = (
    layers.prepare_vessel_data(df_raw) if not df_raw.empty else ([], [])
)

# Deferred state updates for widget-backed keys must happen before sidebar widgets render.
if st.session_state.pop("_request_clear_selection", False):
    st.session_state["selected_mmsi"] = None
    st.session_state["layer_track"]   = False
    st.session_state["track_data"]    = None
if st.session_state.pop("_request_disable_track", False):
    st.session_state["layer_track"] = False

# ── Sidebar ────────────────────────────────────────────────────────────────────
# Sidebar architecture (single source of truth):
# 1) LIVE OVERVIEW : KPIs derived from the live bundle (same anchor as map markers)
# 1b) ALERTS       : cached alert rows rendered with a shared row component
# 2) FILTERS       : status/time-window/refresh controls for live view
# 2b) AIS HISTORY  : historical layer controls (quarter/date/class/activity)
# 3) SEARCH        : select/center vessel by MMSI
# 4) MAP LAYERS    : visual layer toggles (vessels/H3/boundaries/restricted/track)
# 4b) MAP SOURCE   : switch marker source + load source-specific data
# 5) SELECTED      : detail panel and track trigger for selected vessel
def render_sidebar(
    fleet_summary: dict,
    vessels_all: list[dict],
    sel_vessel_data: dict | None,
    db_status: dict,
    bundle_ok: bool,
    alert_data: dict[str, list[dict]],
) -> None:
    """Render sidebar controls.

    Important: this function should only update session_state/UI.
    Expensive DB reads should happen in cached loaders outside this function.
    """

    # ── Section 1: LIVE OVERVIEW ──────────────────────────────────────────────
    with st.sidebar.expander("Tổng quan tàu cá", expanded=True):
        col1, col2 = st.columns(2)
        col1.metric("Tổng số tàu",     fleet_summary["total"])
        col2.metric("Đang hoạt động",    fleet_summary["active"])
        col3, col4 = st.columns(2)
        col3.metric("Đang khai thác",   fleet_summary["fishing"])
        col4.metric("Vi phạm", fleet_summary["violation"])
        if fleet_summary.get("last_updated"):
            st.caption(f"Dữ liệu gần nhất: {fleet_summary['last_updated']}")
        if (
            fleet_summary["total"] == 0
            and bundle_ok
            and (db_status.get("record_count") or 0) > 0
        ):
            st.warning("Hệ thống không nhận được dữ liệu tàu", icon="⚠️")

    # ── Section 1b: CẢNH BÁO ──────────────────────────────────────────────────
    with st.sidebar.expander("CẢNH BÁO", expanded=False):
        for title, key, empty_message in (
            (
                "Vi phạm 10 phút gần nhất",
                "violations",
                "Không có cảnh báo trong window hiện tại",
            ),
            (
                "Ngoài vùng 10 phút gần nhất",
                "outside_zone",
                "Không có cảnh báo trong window hiện tại",
            ),
            (
                "Vượt biên vùng biển (1 giờ gần nhất)",
                "zone_events",
                "Không có sự kiện vượt biên trong window hiện tại",
            ),
        ):
            st.markdown(f"**{title}**")
            _render_alert_rows(alert_data.get(key, []), empty_message, "detail")

    # ── Section 2: FILTERS ────────────────────────────────────────────────────
    with st.sidebar.expander("BỘ LỌC", expanded=True):
        st.radio(
            "Trạng thái tàu",
            ["Tất cả", "Đang hoạt động", "Đánh cá", "Vi phạm", "Ngoài vùng"],
            key="status_filter",
        )
        st.selectbox(
            "Khung thời gian",
            list(_TIME_WINDOW_MINUTES.keys()),
            key="time_window",
        )
        if st.button("Làm mới", key="btn_refresh", use_container_width=True):
            st.session_state["_cache_bust"] = st.session_state.get("_cache_bust", 0) + 1
            st.rerun()
        st.checkbox("Tự động làm mới", key="live_autorefresh")
        if st.session_state.get("live_autorefresh"):
            st.selectbox(
                "Tần suất (giây)",
                [15, 30, 60, 120],
                key="autorefresh_secs",
            )


    # ── Section 2b: AIS 2024 historical Parquet overlay ─────────────────────
    with st.sidebar.expander("LỊCH SỬ AIS 2024", expanded=False):
        meta = _load_historical_metadata()
        if not meta["exists"] or not meta["min_date"] or not meta["max_date"]:
            st.caption("Không tìm thấy Data_AIS_VN_2024_Filtered.parquet")
        else:
            min_d = date.fromisoformat(meta["min_date"])
            max_d = date.fromisoformat(meta["max_date"])
            if "hist_date_range" not in st.session_state:
                st.session_state["hist_date_range"] = (min_d, max_d)
            class_options = ["All"] + meta.get("vessel_classes", [])
            if st.session_state.get("hist_vessel_class") not in class_options:
                st.session_state["hist_vessel_class"] = "All"

            st.checkbox("Hiện ô AIS 2024", key="layer_historical")
            if st.session_state.get("layer_historical"):
                # ── Quarter preset selector ──
                _yr = max_d.year
                _quarter_map: dict[str, tuple[date, date]] = {
                    "Q1": (date(_yr, 1, 1),  date(_yr, 3, 31)),
                    "Q2": (date(_yr, 4, 1),  date(_yr, 6, 30)),
                    "Q3": (date(_yr, 7, 1),  date(_yr, 9, 30)),
                    "Q4": (date(_yr, 10, 1), date(_yr, 12, 31)),
                }
                _quarter_opts = ["Q1", "Q2", "Q3", "Q4", "Custom"]
                st.radio(
                    "Quý",
                    _quarter_opts,
                    index=_quarter_opts.index(
                        st.session_state.get("hist_quarter", "Custom")
                        if st.session_state.get("hist_quarter") in _quarter_opts
                        else "Custom"
                    ),
                    key="hist_quarter",
                    horizontal=True,
                )
                _sel_q = st.session_state.get("hist_quarter", "Custom")
                if _sel_q in _quarter_map:
                    _q_s, _q_e = _quarter_map[_sel_q]
                    start_d = max(_q_s, min_d)
                    end_d   = min(_q_e, max_d)
                    st.caption(f"📅 {start_d} → {end_d}")
                else:
                    st.date_input(
                        "Khoảng ngày",
                        min_value=min_d,
                        max_value=max_d,
                        key="hist_date_range",
                    )
                    start_d, end_d = _coerce_date_range(
                        st.session_state.get("hist_date_range"), min_d, max_d
                    )
                # Store effective range for use in main body
                st.session_state["hist_effective_start"] = start_d.isoformat()
                st.session_state["hist_effective_end"]   = end_d.isoformat()

                st.selectbox(
                    "Loại tàu",
                    class_options,
                    key="hist_vessel_class",
                )
                st.checkbox("Chỉ hoạt động đánh bắt", key="hist_fishing_only")
                st.select_slider(
                    "Số ô tối đa",
                    options=[1000, 3000, 8000, 15000, 30000],
                    key="hist_max_cells",
                )

                hist_summary = _load_historical_summary(
                    start_d.isoformat(),
                    end_d.isoformat(),
                    st.session_state.get("hist_vessel_class", "All"),
                    bool(st.session_state.get("hist_fishing_only", True)),
                )
                col_a, col_b = st.columns(2)
                col_a.metric("Bản ghi AIS", f"{hist_summary['records']:,}")
                col_b.metric("Số tàu", f"{hist_summary['vessels']:,}")
                col_c, col_d = st.columns(2)
                col_c.metric("Giờ đánh bắt", f"{hist_summary['fishing_hours']:,.0f}")
                col_d.metric("Tổng giờ", f"{hist_summary['hours']:,.0f}")
                st.caption(
                    f"Tập dữ liệu: {meta['rows']:,} bản ghi, "
                    f"{meta['vessels']:,} MMSI Việt Nam"
                )

    # ── Section 3: SEARCH ─────────────────────────────────────────────────────
    with st.sidebar.expander("TÌM KIẾM", expanded=True):
        searched = st.number_input(
            "Tìm theo MMSI",
            min_value=574_000_000,
            max_value=574_999_999,
            step=1,
            value=None,
            key="_mmsi_widget",
            placeholder="574000000",
        )
        col_go, col_clear = st.columns(2)
        with col_go:
            if st.button("Tìm", key="btn_mmsi_search", use_container_width=True):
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
                        st.toast(f"Không tìm thấy MMSI {mmsi_int}", icon="⚠️")
        with col_clear:
            if st.button("✕ Xóa", key="btn_mmsi_clear", use_container_width=True):
                st.session_state["search_mmsi"]   = None
                st.session_state["selected_mmsi"] = None

    # ── Section 4: MAP LAYERS ─────────────────────────────────────────────────
    with st.sidebar.expander("LỚP BẢN ĐỒ", expanded=False):
        st.checkbox("Điểm tàu",            key="layer_vessels")
        st.checkbox("Mật độ H3",           key="layer_h3")
        st.checkbox("Ranh giới biển",      key="layer_boundaries")
        st.checkbox("Vùng cấm",            key="layer_restricted")
        st.checkbox("Điểm cảnh báo vùng",  key="layer_zone_events")
        st.checkbox("Vùng FAO 71",         key="layer_fao")
        if st.session_state.get("layer_restricted") and config.RESTRICTED_ZONE_RECORDS:
            _seen_zones: set[str] = set()
            for _zrec in config.RESTRICTED_ZONE_RECORDS:
                _zname = _zrec["zone_name"]
                if _zname in _seen_zones:
                    continue
                _seen_zones.add(_zname)
                _c = _zrec["color"]
                _hex_c = "#{:02x}{:02x}{:02x}".format(_c[0], _c[1], _c[2])
                st.markdown(
                    f"<div style='font-size:11px;margin:1px 0;'>"
                    f"<span style='display:inline-block;width:10px;height:10px;"
                    f"background:{_hex_c};border-radius:2px;margin-right:5px;"
                    f"vertical-align:middle;opacity:0.85;'></span>"
                    f"{_zname.replace('_', ' ')}</div>",
                    unsafe_allow_html=True,
                )

        no_vessel_selected = st.session_state.get("selected_mmsi") is None
        st.checkbox(
            "Lộ trình tàu đã chọn",
            key="layer_track",
            disabled=no_vessel_selected,
        )
        if no_vessel_selected:
            st.caption("Chọn một tàu trước")

    # ── Section 4a: KHU VỰC (region navigation) ─────────────────────────────
    with st.sidebar.expander("KHU VỰC", expanded=False):
        _sel_region = st.selectbox(
            "Khu vực bản đồ",
            list(REGIONS.keys()),
            key="selected_region",
        )
        st.caption(REGIONS[_sel_region]["desc"])
        if st.session_state.get("selected_region_last") != _sel_region:
            _r = REGIONS[_sel_region]
            st.session_state.pop("view_override", None)   # clear MMSI search pan so region wins
            st.session_state["_vs"] = (_r["lat"], _r["lon"], _r["zoom"])
            st.session_state["selected_region_last"] = _sel_region
            st.rerun()

    # ── Section 4b: MAP SOURCE ───────────────────────────────────────────────
    with st.sidebar.expander("NGUỒN BẢN ĐỒ", expanded=True):
        st.radio(
            "Nguồn điểm",
            ["Live latest", "Live timeline", "AIS 2024 seed"],
            key="map_source",
            format_func=lambda _s: config.MAP_SOURCE_LABEL_VI.get(_s, _s),
        )
        _map_source = st.session_state.get("map_source", "Live latest")
        if st.session_state.get("map_source_last") != _map_source:
            _clear_map_source_cache()
            st.session_state["map_source_last"] = _map_source

        if _map_source == "Live latest":
            live_total = queries.load_live_range_summary()
            st.caption("Vị trí mới nhất của mỗi tàu từ raw_vms")
            col_a, col_b = st.columns(2)
            col_a.metric("Điểm", _fmt_count(len(vessels_all)))
            col_b.metric("MMSI trực tiếp", _fmt_count(live_total.get("vessels")))
            st.caption(
                f"Dòng thô: {_fmt_count(live_total.get('records'))} · "
                f"Khoảng: {live_total.get('min_time') or 'N/A'} → "
                f"{live_total.get('max_time') or 'N/A'}"
            )
            if st.button("Tải nguồn bản đồ", key="btn_load_live_latest", use_container_width=True):
                _clear_map_source_cache()
                st.session_state["map_source_loaded"] = "Live latest"
                st.rerun()
        else:
            _ms_mmsi_raw = st.number_input(
                "Lọc MMSI (tùy chọn)",
                min_value=574_000_000,
                max_value=574_999_999,
                step=1,
                value=None,
                key="_map_source_mmsi_widget",
                placeholder="574000000",
            )
            st.select_slider(
                "Số điểm tối đa",
                options=[500, 1000, 3000, 8000, 15000],
                key="map_source_max_markers",
            )

            if _map_source == "AIS 2024 seed":
                _meta = _load_historical_metadata()
                if _meta["exists"] and _meta["min_date"] and _meta["max_date"]:
                    _min_d = date.fromisoformat(_meta["min_date"])
                    _max_d = date.fromisoformat(_meta["max_date"])
                    if st.session_state.get("map_source_date_range") is None:
                        st.session_state["map_source_date_range"] = (_min_d, _min_d)
                    st.date_input(
                        "Khoảng ngày",
                        value=st.session_state.get("map_source_date_range"),
                        min_value=_min_d,
                        max_value=_max_d,
                        key="map_source_date_range",
                    )
                else:
                    st.caption("Không tìm thấy AIS 2024 Parquet")
            else:
                st.selectbox(
                    "Khoảng thời gian",
                    list(_TIME_WINDOW_MINUTES.keys()),
                    key="map_source_ts_range",
                )

            if st.button("Tải nguồn bản đồ", key="btn_load_map_source", use_container_width=True):
                _ms_mmsi = int(_ms_mmsi_raw) if _ms_mmsi_raw is not None else None
                _limit = int(st.session_state.get("map_source_max_markers", 1000))
                if _map_source == "AIS 2024 seed":
                    _meta = _load_historical_metadata()
                    if _meta["exists"] and _meta["min_date"] and _meta["max_date"]:
                        _min_d = date.fromisoformat(_meta["min_date"])
                        _max_d = date.fromisoformat(_meta["max_date"])
                        _start_d, _end_d = _coerce_date_range(
                            st.session_state.get("map_source_date_range"),
                            _min_d,
                            _max_d,
                        )
                        _df = queries.load_seed_timeline_points(
                            _ms_mmsi,
                            _start_d.isoformat(),
                            _end_d.isoformat(),
                            limit=_limit,
                        )
                        _summary = queries.load_seed_range_summary(
                            _start_d.isoformat(),
                            _end_d.isoformat(),
                            _ms_mmsi,
                        )
                    else:
                        _df = None
                        _summary = {"ok": False, "error": "Không tìm thấy AIS 2024 Parquet"}
                else:
                    _mins = _TIME_WINDOW_MINUTES.get(
                        st.session_state.get("map_source_ts_range", "Last 24 hours"),
                        1440,
                    )
                    _end_ts = datetime.utcnow()
                    _start_ts = _end_ts - timedelta(minutes=_mins)
                    _start_s = _start_ts.isoformat(timespec="seconds")
                    _end_s = _end_ts.isoformat(timespec="seconds")
                    _df = queries.load_timeline_points(
                        _ms_mmsi,
                        _start_s,
                        _end_s,
                        limit=_limit,
                    )
                    _summary = queries.load_live_range_summary(
                        _start_s,
                        _end_s,
                        _ms_mmsi,
                    )

                st.session_state["map_source_data"] = (
                    _df if _df is not None and not _df.empty else None
                )
                st.session_state["map_source_summary"] = _summary
                st.session_state["map_source_loaded"] = _map_source
                st.session_state["map_source_until_idx"] = None
                st.session_state["map_source_mmsi"] = _ms_mmsi
                if _df is None or _df.empty:
                    st.toast("Không có bản ghi cho khoảng nguồn này", icon="⚠️")
                else:
                    st.rerun()

            _ms_data = st.session_state.get("map_source_data")
            _ms_summary = st.session_state.get("map_source_summary")
            if _ms_summary:
                col_a, col_b = st.columns(2)
                col_a.metric("Dòng nguồn", _fmt_count(_ms_summary.get("records")))
                col_b.metric("MMSI nguồn", _fmt_count(_ms_summary.get("vessels")))
                if not _ms_summary.get("ok", False) and _ms_summary.get("error"):
                    st.warning(str(_ms_summary["error"]))
            if _ms_data is not None and not _ms_data.empty:
                _ms_n = len(_ms_data)
                st.caption(f"Đã tải {_ms_n:,} điểm")
                _idx_default = st.session_state.get("map_source_until_idx")
                if _idx_default is None or _idx_default >= _ms_n:
                    _idx_default = _ms_n - 1
                _until_idx = st.slider(
                    "Hiển thị đến",
                    min_value=0,
                    max_value=_ms_n - 1,
                    value=_idx_default,
                    key="map_source_until_idx",
                )
                _until_ts = str(_ms_data.iloc[_until_idx]["timestamp"])[:19]
                st.caption(f"Đến: {_until_ts}")
                if st.button("Xóa nguồn bản đồ", key="btn_clear_map_source", use_container_width=True):
                    _clear_map_source_cache()
                    st.rerun()

    # ── Section 4c: DATA HEALTH ───────────────────────────────────────────────
    with st.sidebar.expander("TÌNH TRẠNG DỮ LIỆU", expanded=False):
        _warnings: list[str] = []
        if not config.RESTRICTED_ZONE_RECORDS:
            _warnings.append(
                "Restricted-zone seed rỗng — overlay vùng cấm và phát hiện IUU "
                "có thể không hoạt động."
            )
        if not zone_hexes:
            _warnings.append("Maritime zone H3 rỗng — overlay vùng biển không render.")
        if st.session_state.get("layer_fao") and not _load_fao_zone_paths():
            _warnings.append(
                "Vùng FAO 71 bật nhưng không tải được shapefile "
                "(data/geo/fao/World_Fao_Zones.shp)."
            )
        _missing_boundaries = [
            _k for _k in config.REQUIRED_BOUNDARY_KEYS
            if not all_boundary_data.get(_k)
        ]
        if _missing_boundaries:
            _warnings.append(
                "Thiếu boundary: " + ", ".join(_missing_boundaries)
            )
        if not os.path.exists(config.WATER_MASK_JSON):
            _warnings.append(
                f"Water mask seed thiếu: {os.path.basename(config.WATER_MASK_JSON)}"
            )

        if _warnings:
            for _w in _warnings:
                st.warning(_w, icon="⚠️")
        else:
            st.caption("Tất cả seed/geo files đều có sẵn")

    # ── Section 5: SELECTED VESSEL ────────────────────────────────────────────
    with st.sidebar.expander("TÀU ĐÃ CHỌN", expanded=sel_vessel_data is not None):
        if sel_vessel_data is None:
            st.info("Nhấp vào một tàu trên bản đồ để xem chi tiết")
        else:
            v = sel_vessel_data
            status  = resolve_status(v)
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

            def _static_row(label: str, val) -> str:
                if val is None or (isinstance(val, str) and not val.strip()):
                    return ""
                return (
                    f"<div class='og-row'><span class='og-row-label'>{label}</span>"
                    f"<span class='og-row-value'>{html.escape(str(val))}</span></div>"
                )

            static_rows = (
                _static_row("Tên tàu",    v.get("static_vessel_name"))
                + _static_row("Hô hiệu",   v.get("static_call_sign"))
                + _static_row("Loại (AIS)", v.get("static_ship_type"))
                + _static_row("Điểm đến",  v.get("static_destination"))
            )
            _draught = v.get("static_draught")
            if _draught is not None:
                static_rows += (
                    f"<div class='og-row'><span class='og-row-label'>Mớn nước</span>"
                    f"<span class='og-row-value'>{_fmt_reg(_draught, ' m')}</span></div>"
                )

            reg_rows = ""
            if v.get("vessel_class"):
                reg_rows = (
                    f"<div class='og-row'><span class='og-row-label'>Loại</span>"
                    f"<span class='og-row-value'>{html.escape(str(v['vessel_class']))}</span></div>"
                    f"<div class='og-row'><span class='og-row-label'>Chiều dài</span>"
                    f"<span class='og-row-value'>{_fmt_reg(v.get('length_m'), ' m')}</span></div>"
                    f"<div class='og-row'><span class='og-row-label'>Công suất</span>"
                    f"<span class='og-row-value'>{_fmt_reg(v.get('engine_power_kw'), ' kW', 0)}</span></div>"
                    f"<div class='og-row'><span class='og-row-label'>Trọng tải</span>"
                    f"<span class='og-row-value'>{_fmt_reg(v.get('tonnage_gt'), ' GT', 0)}</span></div>"
                    f"<div class='og-row'><span class='og-row-label'>Giờ hoạt động</span>"
                    f"<span class='og-row-value'>{_fmt_reg(v.get('active_hours'), ' h', 0)}</span></div>"
                    f"<div class='og-row'><span class='og-row-label'>Giờ đánh bắt</span>"
                    f"<span class='og-row-value'>{_fmt_reg(v.get('fishing_hours'), ' h', 0)}</span></div>"
                )

            st.markdown(
                f"<div class='og-card'>"
                f"<div class='og-card-mmsi'>MMSI {v['mmsi']}</div>"
                f"{static_rows}"
                f"<div class='og-row'><span class='og-row-label'>Tốc độ</span>"
                f"<span class='og-row-value'>{v['speed']} kn</span></div>"
                f"<div class='og-row'><span class='og-row-label'>Trạng thái AIS</span>"
                f"<span class='og-row-value'>{v['nav_status']}</span></div>"
                f"<div class='og-row'><span class='og-row-label'>Vị trí</span>"
                f"<span class='og-row-value' style='font-size:10px;'>"
                f"{v['lat']:.4f}, {v['lon']:.4f}</span></div>"
                f"<div class='og-row'><span class='og-row-label'>Chỉ số H3</span>"
                f"<span class='og-row-value' style='font-size:10px;'>{v['h3_index']}</span></div>"
                f"<div class='og-row'><span class='og-row-label'>Vi phạm</span>"
                f"<span class='og-row-value' style='color:{'#e24b4a' if v.get('is_violation') else 'inherit'};'>"
                f"{'Có' if v.get('is_violation') else 'Không'}"
                f"</span></div>"
                f"<div class='og-row'><span class='og-row-label'>Ngoài vùng</span>"
                f"<span class='og-row-value' style='color:{'#9550d6' if v.get('is_outside_zone') else 'inherit'};'>"
                f"{'Có' if v.get('is_outside_zone') else 'Không'}"
                f"</span></div>"
                f"<div class='og-row'><span class='og-row-label'>Lần cuối</span>"
                f"<span class='og-row-value' style='font-size:10px;'>{v['timestamp']}</span></div>"
                f"{reg_rows}"
                f"<div class='og-status-badge' style='color:{hex_c};background:{bg_c};'>"
                f"{status_label(status)}</div>"
                f"</div>",
                unsafe_allow_html=True,
            )

            _trip = queries.load_vessel_trip(int(v["mmsi"]))
            if _trip:
                st.markdown("**Chuyến đi hiện tại**")
                tcol1, tcol2 = st.columns(2)
                tcol1.metric("Mã chuyến", str(_trip.get("trip_id") or "N/A"))
                tcol2.metric("Điểm", _fmt_count(_trip.get("points")))
                tcol3, tcol4 = st.columns(2)
                tcol3.metric("Vi phạm", _fmt_count(_trip.get("violations")))
                tcol4.metric("", "")
                st.caption(
                    f"Bắt đầu: {_trip.get('start_time', 'N/A')} · "
                    f"Kết thúc: {_trip.get('end_time', 'N/A')}"
                )
            else:
                st.caption("Chưa có dữ liệu chuyến đi cho tàu này")

            col_track, col_cls = st.columns(2)
            with col_track:
                if st.button(
                    "🗺 Hiện lộ trình",
                    key="btn_show_track",
                    use_container_width=True,
                ):
                    # Deferred: actual query runs in the main body after this returns
                    st.session_state["_request_track"] = True
                    st.rerun()
            with col_cls:
                if st.button(
                    "✕ Bỏ chọn",
                    key="btn_clear_sel",
                    use_container_width=True,
                ):
                    st.session_state["_request_clear_selection"] = True
                    st.rerun()



# ── Resolve selected vessel from in-memory list ────────────────────────────────
_sel_mmsi: int | None = st.session_state.get("selected_mmsi")
sel_vessel_data: dict | None = next(
    (v for v in vessels_all if v["mmsi"] == _sel_mmsi), None
)

# Clear stale selection when the vessel has left the current time window
if _sel_mmsi is not None and sel_vessel_data is None:
    st.session_state["selected_mmsi"] = None
    st.session_state["layer_track"]   = False
    st.session_state["track_data"]    = None
    _sel_mmsi = None

# ── Deferred track load (triggered by "Show track" button in Section 5) ────────
if st.session_state.pop("_request_track", False) and _sel_mmsi:
    _df_trail = queries.load_vessel_trail(_sel_mmsi, limit=300)
    st.session_state["track_data"]  = _df_trail
    st.session_state["layer_track"] = True

# ── Render sidebar ─────────────────────────────────────────────────────────────
render_sidebar(
    fleet_summary,
    vessels_all,
    sel_vessel_data,
    _db_status_cached,
    _live_bundle["ok"],
    alert_data,
)

# ── AIS 2024 historical overlay ───────────────────────────────────────────────
historical_activity: list[dict] = []
if st.session_state.get("layer_historical"):
    _hist_start_iso = st.session_state.get("hist_effective_start")
    _hist_end_iso   = st.session_state.get("hist_effective_end")
    if _hist_start_iso and _hist_end_iso:
        _hist_class = st.session_state.get("hist_vessel_class", "All")
        _hist_fishing_only = bool(st.session_state.get("hist_fishing_only", True))
        _hist_max_cells = int(st.session_state.get("hist_max_cells", 8000))
        historical_activity = _load_historical_activity(
            _hist_start_iso,
            _hist_end_iso,
            _hist_class,
            _hist_fishing_only,
            _hist_max_cells,
        )
        top_vessels = _load_historical_top_vessels(
            _hist_start_iso,
            _hist_end_iso,
            _hist_class,
            _hist_fishing_only,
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

# ── Map-source marker computation ─────────────────────────────────────────────
_map_source = st.session_state.get("map_source", "Live latest")
_map_source_loaded = st.session_state.get("map_source_loaded", "Live latest")
_ms_df_raw = st.session_state.get("map_source_data")
map_source_points: list[dict] = []
map_source_path:   list[dict] = []
if (
    _map_source in ("Live timeline", "AIS 2024 seed")
    and _map_source_loaded == _map_source
    and _ms_df_raw is not None
    and not _ms_df_raw.empty
):
    _ms_n_rows = len(_ms_df_raw)
    _ms_idx = st.session_state.get("map_source_until_idx")
    if _ms_idx is None or _ms_idx >= _ms_n_rows:
        _ms_idx = _ms_n_rows - 1
    _ms_until = str(_ms_df_raw.iloc[_ms_idx]["timestamp"])[:19]
    _ms_src = "ais_2024" if _map_source == "AIS 2024 seed" else "live"
    map_source_points, map_source_path = layers.prepare_timeline_data(
        _ms_df_raw,
        _ms_src,
        until_value=_ms_until,
    )

# ── Zone alert points (msg_type=99) ───────────────────────────────────────────
zone_event_points: list[dict] = []
if st.session_state.get("layer_zone_events", True):
    _ze_records = _load_recent_zone_events(_bust)
    if _ze_records:
        zone_event_points = layers.prepare_zone_events_data(_ze_records)

# ── Build map layers ──────────────────────────────────────────────────────────
map_layers: list = []

_show_boundaries = st.session_state.get("layer_boundaries", True)

if _show_boundaries and zone_hexes:
    map_layers.append(pdk.Layer(
        "H3HexagonLayer",
        id="maritime_zones",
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
    lyr = layers.build_restricted_zones_layer(config.RESTRICTED_ZONE_RECORDS)
    if lyr:
        map_layers.append(lyr)

if historical_activity:
    lyr = layers.build_historical_activity_layer(historical_activity)
    if lyr:
        map_layers.append(lyr)

# Boundary lines before vessel markers so they don't occlude them
if _show_boundaries:
    _boundary_specs = [
        ("eez_200nm",        "eez_boundary"),
        ("territorial_12nm", "territorial_boundary"),
        ("contiguous_24nm",  "contiguous_boundary"),
        ("internal_waters",  "internal_boundary"),
    ]
    for _bkey, _blid in _boundary_specs:
        _bpaths = all_boundary_data.get(_bkey, [])
        if _bpaths:
            _blyr = layers.build_geo_line_layer(_bpaths, _blid)
            if _blyr:
                map_layers.append(_blyr)

# FAO Zone 71 boundary (off by default — bật trong MAP LAYERS)
if st.session_state.get("layer_fao"):
    _fao_paths = _load_fao_zone_paths()
    if _fao_paths:
        _fao_lyr = layers.build_geo_line_layer(_fao_paths, "fao_zone_71")
        if _fao_lyr:
            map_layers.append(_fao_lyr)

# Zone alert points (msg_type=99) — id riêng, không ảnh hưởng click chọn tàu
if zone_event_points:
    _ze_lyr = layers.build_zone_events_layer(zone_event_points)
    if _ze_lyr:
        map_layers.append(_ze_lyr)

if (
    _map_source == MAP_SOURCE_LIVE_LATEST
    and st.session_state.get("layer_h3", True)
    and not df_raw.empty
):
    lyr = layers.build_h3_density_layer(df_raw)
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

if (
    _map_source == MAP_SOURCE_LIVE_LATEST
    and _show_source_markers
    and vessels
):
    map_layers.append(layers.build_vessel_layer(vessels))

if _map_source == MAP_SOURCE_LIVE_LATEST and sel_vessel_on_map:
    map_layers.append(layers.build_selected_ring(sel_vessel_on_map))

if _map_source == MAP_SOURCE_LIVE_LATEST and arrow_data:
    map_layers.append(layers.build_heading_layer(arrow_data))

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
        st.session_state["_request_disable_track"] = True
        st.session_state["track_data"]    = None
        st.session_state.pop("view_override", None)
        st.rerun()
