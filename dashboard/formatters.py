"""Formatting helpers, render utilities, and small map-control helpers."""

from __future__ import annotations

from datetime import date, datetime
import html as _html

import pandas as pd
import streamlit as st

import config
from state import MAP_MIN_ZOOM, MAP_MAX_ZOOM

# ── Biển số đăng ký tàu cá VN (Thông tư 23/2018/TT-BNNPTNT) ─────────────────
# Mỗi tỉnh/thành phố ven biển có ký hiệu riêng; số 90001–99999 = tàu xa bờ.
_VN_COASTAL_PROVINCES: list[str] = [
    "QN",   "HP",   "TB",   "NĐ",   "NB",   # Đồng bằng sông Hồng / vịnh Bắc Bộ
    "TH",   "NA",   "HT",   "QB",   "QT",   # Bắc Trung Bộ
    "TTH",  "ĐNa",  "QNa",  "QNg",          # Trung Trung Bộ
    "BĐ",   "PY",   "KH",   "NT",   "BTh",  # Nam Trung Bộ
    "BRVT", "TG",   "BeT",  "TV",           # Đông Nam Bộ & miền Tây
    "ST",   "BL",   "CM",   "KG",           # Tây Nam Bộ
]


def mmsi_to_vessel_reg(mmsi: int) -> str:
    """Tạo biển số đăng ký tàu cá VN từ MMSI (deterministic, theo TT23/2018).

    Format: [Tỉnh]-[XXXXX]-TS
    Số 90001–99999 đặc trưng cho tàu đánh bắt xa bờ.
    """
    try:
        m = int(mmsi)
    except (TypeError, ValueError):
        return str(mmsi)
    province = _VN_COASTAL_PROVINCES[m % len(_VN_COASTAL_PROVINCES)]
    number   = 90001 + (m % 9999)
    return f"{province}-{number:05d}-TS"


def vessel_display_name(mmsi: int, vessel_name: str | None = None) -> str:
    """Tên hiển thị tàu: ưu tiên tên AIS; fallback sang biển số đăng ký."""
    if vessel_name and str(vessel_name).strip() not in ("", "None", "Tàu cá", "N/A"):
        return str(vessel_name).strip()
    return mmsi_to_vessel_reg(mmsi)


# ── Map control helpers ───────────────────────────────────────────────────────

def clamp_map_zoom(zoom) -> float:
    try:
        zoom_f = float(zoom)
    except (TypeError, ValueError):
        return MAP_MIN_ZOOM
    return min(max(zoom_f, MAP_MIN_ZOOM), MAP_MAX_ZOOM)


def map_controller_options(_lock_view: bool = True) -> dict:
    # dragPan luôn tắt — bản đồ cố định tại vùng biển VN, không kéo sang nước khác.
    # Zoom (scroll/pinch/double-click) vẫn hoạt động bình thường.
    return {
        "dragPan": False, "dragRotate": False, "keyboard": False,
        "scrollZoom": True, "doubleClickZoom": True,
        "touchZoom": True, "touchRotate": False,
    }


def coerce_date_range(value, min_date: date, max_date: date) -> tuple[date, date]:
    if isinstance(value, (list, tuple)) and len(value) >= 2:
        start, end = value[0], value[1]
    elif isinstance(value, date):
        start = end = value
    else:
        start, end = min_date, max_date
    if start > end:
        start, end = end, start
    return start, end


# ── Value formatters ──────────────────────────────────────────────────────────

def fmt_count(value) -> str:
    try:
        return f"{int(value):,}"
    except (TypeError, ValueError):
        return "N/A"


def parse_timestamp(value) -> datetime | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    try:
        parsed = pd.to_datetime(value)
    except (TypeError, ValueError):
        return None
    if pd.isna(parsed):
        return None
    if getattr(parsed, "tzinfo", None) is not None:
        parsed = parsed.tz_convert("UTC").tz_localize(None)
    return parsed.to_pydatetime()


def live_staleness_minutes(db_status: dict) -> int | None:
    """Số phút giữa timestamp mới nhất trong DB và thời gian UTC hiện tại."""
    if not db_status:
        return None
    ts = None
    for key in ("last_update", "last_updated", "max_time", "window_end"):
        ts = parse_timestamp(db_status.get(key))
        if ts is not None:
            break
    if ts is None:
        return None
    stale = (datetime.utcnow() - ts).total_seconds() / 60
    return max(0, int(stale))


def fmt_alert_time(value) -> str:
    return str(value)[:19].replace("T", " ") if value else "N/A"


def fmt_alert_speed(value) -> str:
    if value is None:
        return "N/A"
    try:
        return f"{float(value):.1f} kn"
    except (TypeError, ValueError):
        return "N/A"


def fmt_alert_mmsi(value, vessel_name: str | None = None) -> str:
    """Trả biển số đăng ký tàu cá VN. Dùng tên AIS nếu có."""
    if value is None:
        return "N/A"
    try:
        return vessel_display_name(int(value), vessel_name)
    except (TypeError, ValueError):
        return str(value)


def fmt_panel_value(value, suffix: str = "") -> str:
    if value is None:
        return "N/A"
    try:
        if pd.isna(value):
            return "N/A"
    except (TypeError, ValueError):
        pass
    return f"{value}{suffix}"


_AIS_SHIP_TYPE_LABEL_VI: dict[int, str] = {
    30: "Tàu cá",       # fishing — phổ biến nhất trong fleet VN
    35: "Tàu quân sự",  # military/coast guard
    55: "Tàu tuần tra", # law enforcement — xuất hiện thực tế trong DB
    70: "Tàu hàng",     # cargo
    80: "Tàu chở dầu",  # tanker
}


_VESSEL_CLASS_FALLBACK_LABEL_VI: dict[str, str] = {
    # 13 GFW fishing subtypes xuất hiện trong seed 500 tàu VN
    "fishing":           "Tàu cá",
    "trawlers":          "Tàu lưới kéo",
    "trawler":           "Tàu lưới kéo",
    "drifting_longlines":"Nghề câu giăng",
    "set_longlines":     "Nghề câu cố định",
    "tuna_purse_seines": "Tàu lưới vây cá ngừ",
    "other_purse_seines":"Lưới vây",
    "squid_jigger":      "Tàu câu mực",
    "pole_and_line":     "Câu cần",
    "fixed_gear":        "Ngư cụ cố định",
    "pots_and_traps":    "Lồng bẫy",
    "dredge_fishing":    "Đánh bắt cào",
    "set_gillnets":      "Lưới rê cố định",
    "trollers":          "Tàu câu kéo",
    "other_fishing":     "Tàu cá khác",
    "unknown":           "Không rõ",
}


def fmt_vessel_class(value) -> str:
    """Format vessel class / AIS ship type as a Vietnamese UI label."""
    if value is None:
        return "N/A"
    try:
        if pd.isna(value):
            return "N/A"
    except (TypeError, ValueError):
        pass

    raw = str(value).strip()
    if not raw:
        return "N/A"

    try:
        ship_type = int(float(raw))
    except (TypeError, ValueError):
        ship_type = None
    if ship_type is not None and ship_type in _AIS_SHIP_TYPE_LABEL_VI:
        return _AIS_SHIP_TYPE_LABEL_VI[ship_type]

    key = raw.lower().replace("-", "_").replace(" ", "_")
    return (
        config.VESSEL_CLASS_LABEL_VI.get(raw)
        or config.VESSEL_CLASS_LABEL_VI.get(key)
        or _VESSEL_CLASS_FALLBACK_LABEL_VI.get(key)
        or "Loại tàu khác"
    )


def fmt_panel_float(value, suffix: str = "", digits: int = 1) -> str:
    if value is None:
        return "N/A"
    try:
        return f"{float(value):.{digits}f}{suffix}"
    except (TypeError, ValueError):
        return "N/A"


def fmt_panel_percent(value) -> str:
    if value is None:
        return "N/A"
    try:
        return f"{float(value) * 100:.0f}%"
    except (TypeError, ValueError):
        return "N/A"


def risk_badge_class(risk_level) -> str:
    risk = str(risk_level or "normal").lower()
    if risk in ("critical", "warning", "watch"):
        return f"og-risk-{risk}"
    return "og-risk-normal"


# ── Render helpers ────────────────────────────────────────────────────────────

def render_info_rows(rows: list[tuple[str, str]]) -> None:
    rendered = []
    for label, value in rows:
        rendered.append(
            "<div class='og-info-row'>"
            f"<span>{_html.escape(label)}</span>"
            f"<b>{_html.escape(value or 'N/A')}</b>"
            "</div>"
        )
    st.markdown(
        "<div class='og-info-grid'>" + "".join(rendered) + "</div>",
        unsafe_allow_html=True,
    )
