"""Ocean Guard — AIS Vessel Monitoring Dashboard."""

import html as _html
from datetime import datetime, timezone

import pydeck as pdk
import streamlit as st
from streamlit_autorefresh import st_autorefresh

import config
import layers
import queries
from geo_layers import build_geo_boundary_layers
from zones import build_zone_hex_df, LEGEND

# Ánh xạ trạng thái nội bộ (EN) ↔ nhãn hiển thị (VI)
_STATUS_VI: dict[str, str] = {
    "Underway":     "Hành trình",
    "Fishing":      "Đánh cá",
    "IUU Suspect":  "Nghi IUU",
    "Anchored":     "Neo đậu",
    "Outside Zone": "Ngoài vùng",
}
_STATUS_EN: dict[str, str] = {v: k for k, v in _STATUS_VI.items()}

# Bộ lọc nhanh: nhãn hiển thị → danh sách trạng thái nội bộ (rỗng = không lọc)
_QUICK_FILTER: dict[str, list[str]] = {
    "Tất cả":         [],
    "Đang di chuyển": ["Underway"],
    "Đang đánh bắt":  ["Fishing"],
    "Nghi vi phạm":   ["IUU Suspect"],
    "Neo đậu":        ["Anchored"],
    "Ngoài vùng":     ["Outside Zone"],
}

# ── Page config ────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Ocean Guard- Nền tảng giám sát ",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── CSS ────────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
#MainMenu, footer, header { visibility: hidden; }
[data-testid="stAppViewContainer"] { background: #f5f6f8; }
[data-testid="stMain"]             { background: #f5f6f8; }
[data-testid="stBottom"]           { display: none !important; }
[data-testid="stMainBlockContainer"] { padding-bottom: 0 !important; }
.stMainBlockContainer              { padding-bottom: 0 !important; }

/* ── Sidebar ── */
section[data-testid="stSidebar"] {
    background: #ffffff !important;
    min-width: 320px !important;
    max-width: 320px !important;
    border-right: 1px solid #d9dee7;
    box-shadow: 4px 0 18px rgba(15, 23, 42, 0.10);
    color: #111827;
    z-index: 5;
}
section[data-testid="stSidebar"] [data-testid="stSidebarContent"],
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {
    background: #ffffff !important;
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

# ── Fleet summary (unfiltered) ─────────────────────────────────────────────────
total_v    = len(vessels_all)
fishing_v  = sum(1 for v in vessels_all if v["status"] == "Fishing")
iuu_v      = sum(1 for v in vessels_all if v["status"] == "IUU Suspect")
anchored_v = sum(1 for v in vessels_all if v["status"] == "Anchored")
underway_v = sum(1 for v in vessels_all if v["status"] == "Underway")
outside_v  = sum(1 for v in vessels_all if v["status"] == "Outside Zone")
# Tàu đang có tốc độ (speed > 0.3 kn), bao gồm cả đánh bắt đang di chuyển
active_v   = sum(1 for v in vessels_all if v["speed"] > 0.3)


def _parse_ts(ts_str: str) -> datetime | None:
    try:
        return datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    except Exception:
        return None


# Tàu mất tín hiệu: timestamp cũ hơn MAX timestamp trong fleet ≥ 10 phút
_fleet_ts = [dt for v in vessels_all if (dt := _parse_ts(v["timestamp"])) is not None]
_max_ts    = max(_fleet_ts) if _fleet_ts else None
stale_v    = (
    sum(
        1 for v in vessels_all
        if (dt := _parse_ts(v["timestamp"])) is not None
        and (_max_ts - dt).total_seconds() > 600
    )
    if _max_ts else 0
)

# ── Render helpers ─────────────────────────────────────────────────────────────
def _render_fleet_summary() -> None:
    """Thẻ tình trạng theo dõi: 5 chỉ số nghiệp vụ chính."""
    rows = [
        ("Tàu đang theo dõi",       total_v,   "#111827", "#f0f1f3"),
        ("Đang di chuyển",          active_v,  config.STATUS_HEX["Underway"],     config.STATUS_BG["Underway"]),
        ("Đang đánh bắt",           fishing_v, config.STATUS_HEX["Fishing"],      config.STATUS_BG["Fishing"]),
        ("Nghi vấn / vi phạm",      iuu_v,     config.STATUS_HEX["IUU Suspect"],  config.STATUS_BG["IUU Suspect"]),
        ("Ngoài vùng giám sát",     outside_v, config.STATUS_HEX["Outside Zone"], config.STATUS_BG["Outside Zone"]),
        ("Mất tín hiệu (>10 phút)", stale_v,   "#9ca3af",                         "#f5f5f6"),
    ]
    html_rows = ""
    for label, count, color, _bg in rows:
        weight = "800" if count > 0 else "500"
        html_rows += (
            f"<div class='og-row'>"
            f"<span class='og-row-label'>{label}</span>"
            f"<span style='font-size:14px;font-weight:{weight};color:{color};'>{count}</span>"
            f"</div>"
        )
    st.markdown(f"<div class='og-card'>{html_rows}</div>", unsafe_allow_html=True)


def _render_alert_center(df_viol) -> None:
    if df_viol.empty:
        st.markdown(
            "<div style='font-size:11px;color:#b8bcc8;'>Không có vi phạm</div>",
            unsafe_allow_html=True,
        )
        return
    rows_html = ""
    for _, vrow in df_viol.iterrows():
        spd = round(float(vrow.get("speed", 0)), 1)
        rows_html += (
            f"<div class='og-violation-item'>"
            f"<span style='color:#C41C1C;font-size:13px;'>●</span>"
            f"<span style='font-weight:600;color:#0d1117;'>{int(vrow['mmsi'])}</span>"
            f"<span style='color:#8a8f9e;margin-left:auto;'>{spd} kn</span>"
            f"</div>"
        )
    st.markdown(f"<div>{rows_html}</div>", unsafe_allow_html=True)


def _render_outside_zone_center(df_outside) -> None:
    if df_outside.empty:
        st.markdown(
            "<div style='font-size:11px;color:#b8bcc8;'>Không có tàu ngoài vùng</div>",
            unsafe_allow_html=True,
        )
        return
    rows_html = ""
    for _, vrow in df_outside.iterrows():
        spd  = round(float(vrow.get("speed", 0)), 1)
        lat  = round(float(vrow.get("lat",   0)), 4)
        lon  = round(float(vrow.get("lon",   0)), 4)
        ts   = str(vrow.get("timestamp", ""))[:16]
        rows_html += (
            f"<div class='og-violation-item'>"
            f"<span style='color:#9550D6;font-size:13px;'>●</span>"
            f"<span style='font-weight:600;color:#0d1117;'>{int(vrow['mmsi'])}</span>"
            f"<span style='color:#8a8f9e;font-size:10px;margin-left:4px;'>"
            f"{lat},{lon}</span>"
            f"<span style='color:#8a8f9e;margin-left:auto;'>{spd} kn</span>"
            f"</div>"
            f"<div style='font-size:10px;color:#b0b4be;padding:0 0 4px 20px;'>{ts}</div>"
        )
    st.markdown(f"<div>{rows_html}</div>", unsafe_allow_html=True)


def _render_vessel_detail(sel_vessel: dict | None) -> None:
    if not sel_vessel:
        st.markdown(
            "<div style='font-size:12px;color:#b8bcc8;line-height:1.6;'>"
            "Nhấn vào tàu trên bản đồ<br>để xem chi tiết."
            "</div>",
            unsafe_allow_html=True,
        )
        return

    hex_c  = config.STATUS_HEX[sel_vessel["status"]]
    bg_c   = config.STATUS_BG[sel_vessel["status"]]
    nav_labels = {0: "Hành trình", 1: "Neo đậu", 5: "Cập bến", 7: "Đánh cá"}
    nav_text   = nav_labels.get(sel_vessel["nav_status"], str(sel_vessel["nav_status"]))
    hdg_text   = f"{sel_vessel['heading']}°" if sel_vessel["heading"] != 511 else "N/A"

    ts_safe  = _html.escape(sel_vessel["timestamp"])
    h3_safe  = _html.escape(sel_vessel["h3_index"])

    trip_info = queries.load_vessel_trip(sel_vessel["mmsi"])
    trip_row  = (
        f"<div class='og-row'>"
        f"<span class='og-row-label'>Chuyến đi</span>"
        f"<span class='og-row-value' style='font-size:10px;'>{_html.escape(str(trip_info['trip_id']))}</span></div>"
        f"<div class='og-row'>"
        f"<span class='og-row-label'>Số điểm</span>"
        f"<span class='og-row-value'>{int(trip_info['points'])}</span></div>"
        if trip_info else ""
    )

    status_vi = _STATUS_VI.get(sel_vessel["status"], sel_vessel["status"])

    st.markdown(
        f"<div class='og-card'>"
        f"<div class='og-card-mmsi'>MMSI {int(sel_vessel['mmsi'])}</div>"
        f"<div class='og-row'><span class='og-row-label'>Tốc độ</span>"
        f"<span class='og-row-value'>{sel_vessel['speed']} kn</span></div>"
        f"<div class='og-row'><span class='og-row-label'>Hướng đi</span>"
        f"<span class='og-row-value'>{hdg_text}</span></div>"
        f"<div class='og-row'><span class='og-row-label'>Trạng thái</span>"
        f"<span class='og-row-value'>{nav_text}</span></div>"
        f"<div class='og-row'><span class='og-row-label'>Cập nhật cuối</span>"
        f"<span class='og-row-value'>{ts_safe}</span></div>"
        f"<div class='og-row'><span class='og-row-label'>Ô H3</span>"
        f"<span class='og-row-value' style='font-size:10px;'>{h3_safe}</span></div>"
        f"{trip_row}"
        f"<div class='og-status-badge' style='color:{hex_c};background:{bg_c};'>"
        f"{status_vi}</div>"
        f"</div>",
        unsafe_allow_html=True,
    )


def _render_analytics() -> None:
    st.markdown("<div class='og-label'>Phân tích đội tàu</div>", unsafe_allow_html=True)
    if total_v == 0:
        st.markdown(
            "<div style='font-size:11px;color:#b8bcc8;'>Không có dữ liệu</div>",
            unsafe_allow_html=True,
        )
        return

    breakdown = [
        ("Hành trình",  underway_v, config.STATUS_HEX["Underway"]),
        ("Đánh cá",     fishing_v,  config.STATUS_HEX["Fishing"]),
        ("Nghi IUU",    iuu_v,      config.STATUS_HEX["IUU Suspect"]),
        ("Neo đậu",     anchored_v, config.STATUS_HEX["Anchored"]),
        ("Ngoài vùng",  outside_v,  config.STATUS_HEX["Outside Zone"]),
    ]
    bars_html = ""
    for label, count, color in breakdown:
        if count == 0:
            continue
        pct = int(100 * count / total_v)
        bars_html += (
            f"<div style='margin-bottom:6px;'>"
            f"<div style='display:flex;justify-content:space-between;"
            f"font-size:11px;margin-bottom:2px;'>"
            f"<span style='color:#3d4148;'>{label}</span>"
            f"<span style='color:#8a8f9e;'>{count} ({pct}%)</span></div>"
            f"<div style='background:#eeeff1;border-radius:3px;height:4px;'>"
            f"<div style='width:{pct}%;background:{color};"
            f"height:4px;border-radius:3px;'></div></div></div>"
        )
    st.markdown(bars_html, unsafe_allow_html=True)

    # Top active vessels by speed (fishing + IUU)
    active = sorted(
        [v for v in vessels_all if v["status"] in ("Fishing", "IUU Suspect")],
        key=lambda x: x["speed"],
        reverse=True,
    )[:5]
    if active:
        st.markdown("<div class='og-divider'></div>", unsafe_allow_html=True)
        st.markdown("<div class='og-label'>Tàu tốc độ cao</div>", unsafe_allow_html=True)
        rows_html = ""
        for v in active:
            status_color = config.STATUS_HEX[v["status"]]
            rows_html += (
                f"<div class='og-row'>"
                f"<span style='color:#0d1117;font-weight:500;font-size:11px;'>{v['mmsi']}</span>"
                f"<span style='color:{status_color};font-weight:600;font-size:11px;'>"
                f"{v['speed']} kn</span></div>"
            )
        st.markdown(f"<div class='og-card'>{rows_html}</div>", unsafe_allow_html=True)


def _render_system_status() -> None:
    db = queries.load_db_status()

    if not db["exists"]:
        st.markdown(
            "<div style='font-size:11px;color:#C41C1C;background:#FCEAEA;"
            "padding:7px 9px;border-radius:6px;border:1px solid #f0b4b4;'>"
            "⚠ Không tìm thấy cơ sở dữ liệu.<br>Khởi động <code>processor-py</code> trước."
            "</div>",
            unsafe_allow_html=True,
        )
        return

    if db["last_update"] is None:
        st.markdown(
            "<div style='font-size:11px;color:#92400e;background:#fffbeb;"
            "padding:7px 9px;border-radius:6px;border:1px solid #fcd34d;'>"
            "⚠ CSDL tồn tại nhưng rỗng.<br>Kiểm tra pipeline xử lý."
            "</div>",
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            f"<div class='og-card'>"
            f"<div class='og-row'><span class='og-row-label'>Trạng thái</span>"
            f"<span class='og-row-value' style='color:#16a34a;'>● Hoạt động</span></div>"
            f"<div class='og-row'><span class='og-row-label'>Bản ghi</span>"
            f"<span class='og-row-value'>{db['record_count']:,}</span></div>"
            f"<div class='og-row'><span class='og-row-label'>Dung lượng</span>"
            f"<span class='og-row-value'>{db['size_mb']} MB</span></div>"
            f"<div class='og-row'><span class='og-row-label'>Ghi cuối</span>"
            f"<span class='og-row-value' style='font-size:10px;'>{db['last_update']}</span></div>"
            f"</div>",
            unsafe_allow_html=True,
        )

    st.markdown(
        f"<div style='font-size:10px;color:#c0c4cc;margin-top:8px;'>"
        f"Tự làm mới · {config.AUTO_REFRESH_MS // 1000}s · ITU-R M.1371"
        f"</div>",
        unsafe_allow_html=True,
    )


def _on_region_change() -> None:
    """Xoá view_override khi người dùng chọn vùng mới."""
    st.session_state.pop("view_override", None)


# ── Sidebar ────────────────────────────────────────────────────────────────────
with st.sidebar:

    # ── Nhận dạng hệ thống ───────────────────────────────────────────────────
    iuu_badge = (
        f"<span style='display:inline-block;margin-left:6px;background:#FCEAEA;"
        f"color:#C41C1C;font-size:10px;font-weight:700;padding:1px 6px;"
        f"border-radius:8px;border:1px solid #f0b4b4;vertical-align:middle;'>"
        f"{iuu_v} nghi vi phạm</span>"
        if iuu_v else ""
    )
    outside_badge = (
        f"<span style='display:inline-block;margin-left:4px;background:#F3EEFA;"
        f"color:#9550D6;font-size:10px;font-weight:700;padding:1px 6px;"
        f"border-radius:8px;border:1px solid #d9b8f5;vertical-align:middle;'>"
        f"{outside_v} ngoài vùng</span>"
        if outside_v else ""
    )
    st.markdown(
        "<div style='display:flex;align-items:center;gap:8px;margin-bottom:4px;'>"
        "<span style='font-size:20px;'>⚓</span>"
        "<div style='flex:1;'>"
        "<div style='font-size:15px;font-weight:600;color:#0d1117;letter-spacing:-0.2px;'>"
        f"Ocean Guard{iuu_badge}{outside_badge}</div>"
        "<div style='font-size:10px;color:#a0a4ae;margin-top:1px;'>Giám sát tàu biển AIS</div>"
        "</div></div>",
        unsafe_allow_html=True,
    )
    st.markdown("<div class='og-divider'></div>", unsafe_allow_html=True)

    # ── Tình trạng theo dõi (luôn hiển thị) ──────────────────────────────────
    st.markdown("<div class='og-label'>Tình trạng theo dõi</div>", unsafe_allow_html=True)
    _render_fleet_summary()
    st.markdown("<div class='og-divider'></div>", unsafe_allow_html=True)

    # ── Bộ lọc nhanh (luôn hiển thị) ─────────────────────────────────────────
    st.markdown("<div class='og-label'>Bộ lọc nhanh</div>", unsafe_allow_html=True)
    _qf_choice = st.radio(
        "Lọc nhanh",
        list(_QUICK_FILTER.keys()),
        index=0,
        label_visibility="collapsed",
        key="quick_filter",
        horizontal=False,
    )
    status_filter: list[str] = _QUICK_FILTER[_qf_choice]
    _shown_count = len([
        v for v in vessels_all
        if not status_filter or v["status"] in status_filter
    ])
    if status_filter:
        st.markdown(
            f"<div style='font-size:10px;color:#a0a4ae;margin:-2px 0 4px 2px;'>"
            f"Hiển thị {_shown_count} / {total_v} tàu</div>",
            unsafe_allow_html=True,
        )
    st.markdown("<div class='og-divider'></div>", unsafe_allow_html=True)

    # ── Tìm tàu theo MMSI (luôn hiển thị) ────────────────────────────────────
    st.markdown("<div class='og-label'>Tìm tàu theo MMSI</div>", unsafe_allow_html=True)
    with st.form("mmsi_search", clear_on_submit=False):
        col_in, col_btn = st.columns([3, 1])
        with col_in:
            search_input = st.text_input(
                "MMSI", placeholder="574012345",
                label_visibility="collapsed", key="mmsi_text",
            )
        with col_btn:
            go = st.form_submit_button("Tìm", use_container_width=True)

    # ── Xử lý tìm kiếm MMSI trước khi render các panel phụ thuộc ─────────────
    if go and search_input:
        try:
            mmsi_int = int(search_input.strip())
            found    = next((v for v in vessels_all if v["mmsi"] == mmsi_int), None)
            if found:
                st.session_state["sel_mmsi"]      = mmsi_int
                st.session_state["view_override"] = {
                    "lat": found["lat"], "lon": found["lon"], "zoom": 11,
                }
            else:
                st.toast(f"MMSI {mmsi_int} không tìm thấy", icon="⚠️")
        except ValueError:
            st.toast("MMSI không hợp lệ — chỉ nhập số", icon="⚠️")

    st.markdown("<div class='og-divider'></div>", unsafe_allow_html=True)

    # ── Cảnh báo vi phạm ─────────────────────────────────────────────────────
    df_violations = queries.load_active_violations()
    alert_label   = (
        f"Cảnh báo vi phạm ({len(df_violations)})"
        if not df_violations.empty else "Cảnh báo vi phạm"
    )
    with st.expander(alert_label, expanded=bool(iuu_v)):
        _render_alert_center(df_violations)

    # ── Tàu ngoài vùng giám sát ───────────────────────────────────────────────
    df_outside     = queries.load_outside_zone_vessels()
    outside_label  = (
        f"Tàu ngoài vùng ({len(df_outside)})"
        if not df_outside.empty else "Tàu ngoài vùng"
    )
    with st.expander(outside_label, expanded=bool(outside_v)):
        _render_outside_zone_center(df_outside)

    # ── Lớp bản đồ & Khu vực ─────────────────────────────────────────────────
    with st.expander("Lớp bản đồ & Khu vực", expanded=False):
        show_zones      = st.toggle("Vùng biển (H3)",             value=True)
        show_eez        = st.toggle("Ranh giới EEZ (200 hải lý)", value=True)
        show_heading    = st.toggle("Mũi tên hướng đi",           value=True)
        show_h3         = st.toggle("Mật độ đánh cá (H3)",        value=False)
        show_restricted = st.toggle("Vùng cấm (H3 xấp xỉ)",      value=False)
        show_trail      = st.toggle("Vệt di chuyển tàu",          value=True)
        if show_restricted:
            st.markdown(
                "<div style='font-size:11px;color:#6b7280;margin:-2px 0 4px 2px;line-height:1.45;'>"
                "Ranh giới là ô H3 xấp xỉ, không phải đường viền mượt."
                "</div>",
                unsafe_allow_html=True,
            )

        st.markdown("<div class='og-divider'></div>", unsafe_allow_html=True)
        st.markdown("<div class='og-label'>Chuyển đến vùng</div>", unsafe_allow_html=True)
        region_name = st.selectbox(
            "region",
            list(REGIONS.keys()),
            index=0,
            label_visibility="collapsed",
            key="map_region",
            on_change=_on_region_change,
        )
        _rdesc = REGIONS[region_name].get("desc", "")
        if _rdesc:
            st.markdown(
                f"<div style='font-size:10px;color:#a0a4ae;margin:-2px 0 6px 2px;"
                f"line-height:1.5;'>{_rdesc}</div>",
                unsafe_allow_html=True,
            )

        if show_zones:
            st.markdown("<div class='og-divider'></div>", unsafe_allow_html=True)
            st.markdown("<div class='og-label'>Chú giải vùng biển</div>", unsafe_allow_html=True)
            legend_html = ""
            for _, meta in LEGEND.items():
                legend_html += (
                    f"<div style='display:flex;align-items:flex-start;gap:8px;"
                    f"padding:3px 0;font-size:11px;'>"
                    f"<div style='width:10px;height:10px;border-radius:2px;margin-top:2px;"
                    f"flex-shrink:0;background:{meta['color']};'></div>"
                    f"<span style='color:#3d4148;line-height:1.4;'>{meta['label']}</span>"
                    f"</div>"
                )
            if show_restricted and config.RESTRICTED_ZONES:
                legend_html += (
                    "<div style='display:flex;align-items:flex-start;gap:8px;"
                    "padding:3px 0;font-size:11px;'>"
                    "<div style='width:10px;height:10px;border-radius:2px;margin-top:2px;"
                    "flex-shrink:0;background:#DC2828;opacity:0.55;'></div>"
                    "<span style='color:#3d4148;line-height:1.4;'>Vùng cấm (ô H3)</span>"
                    "</div>"
                )
            st.markdown(legend_html, unsafe_allow_html=True)

    # ── Chi tiết tàu ─────────────────────────────────────────────────────────
    sel_mmsi   = st.session_state.get("sel_mmsi")
    sel_vessel = next((v for v in vessels_all if v["mmsi"] == sel_mmsi), None)
    with st.expander("Chi tiết tàu", expanded=bool(sel_vessel)):
        _render_vessel_detail(sel_vessel)

    # ── Thống kê ─────────────────────────────────────────────────────────────
    with st.expander("Thống kê", expanded=False):
        _render_analytics()

    # ── Trạng thái hệ thống ───────────────────────────────────────────────────
    with st.expander("Trạng thái hệ thống", expanded=False):
        _render_system_status()

# ── Apply status filter ───────────────────────────────────────────────────────
if status_filter:
    filtered_pairs = [
        (v, a) for v, a in zip(vessels_all, arrow_data_all)
        if v["status"] in status_filter
    ]
    vessels    = [v for v, _ in filtered_pairs]
    arrow_data = [a for _, a in filtered_pairs]
else:
    vessels    = vessels_all
    arrow_data = arrow_data_all

# When a vessel is filtered out its dot is gone — suppress ring and trail too.
sel_vessel_on_map = (
    sel_vessel
    if sel_vessel and (not status_filter or sel_vessel["status"] in status_filter)
    else None
)

# ── Trail for selected vessel ─────────────────────────────────────────────────
trail_path:   list[dict] = []
trail_points: list[dict] = []
if sel_vessel_on_map and show_trail:
    df_trail = queries.load_vessel_trail(sel_vessel_on_map["mmsi"], limit=300)
    trail_path, trail_points = layers.prepare_vessel_trail_data(df_trail)

# ── Build map layers ──────────────────────────────────────────────────────────
map_layers: list = []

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
        pickable=False,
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

if sel_vessel_on_map:
    map_layers.append(layers.build_selected_ring(sel_vessel_on_map))

if show_eez and eez_paths:
    map_layers.append(layers.build_eez_layer(eez_paths))

if show_heading and arrow_data:
    map_layers.append(layers.build_heading_layer(arrow_data))

if show_h3 and not df_raw.empty:
    lyr = layers.build_h3_density_layer(df_raw)
    if lyr:
        map_layers.append(lyr)

# ── Resolve view state (MMSI search overrides region selector) ────────────────
view_override = st.session_state.get("view_override")
if view_override:
    view_lat, view_lon, view_zoom = (
        view_override["lat"], view_override["lon"], view_override["zoom"]
    )
else:
    _v = REGIONS[region_name]
    view_lat, view_lon, view_zoom = _v["lat"], _v["lon"], _v["zoom"]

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
    if st.session_state.get("sel_mmsi") != clicked_mmsi:
        st.session_state["sel_mmsi"] = clicked_mmsi
        st.session_state.pop("view_override", None)
        st.rerun()
