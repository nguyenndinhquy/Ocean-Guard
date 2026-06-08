"""Formatting helpers, render utilities, and small map-control helpers."""

from __future__ import annotations

from datetime import date, datetime
import html as _html

import pandas as pd
import streamlit as st

from state import MAP_MIN_ZOOM, MAP_MAX_ZOOM, MAP_SOURCE_LIVE_LATEST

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


def map_controller_options(lock_view: bool) -> dict:
    if lock_view:
        return {
            "dragPan": False, "dragRotate": False, "keyboard": False,
            "scrollZoom": True, "doubleClickZoom": True,
            "touchZoom": True, "touchRotate": False,
        }
    return {
        "dragPan": True, "dragRotate": False, "keyboard": True,
        "scrollZoom": True, "doubleClickZoom": True,
        "touchZoom": True, "touchRotate": False,
    }


def clear_map_source_cache() -> None:
    st.session_state["map_source_data"]    = None
    st.session_state["map_source_summary"] = None
    st.session_state["map_source_until_idx"] = None
    st.session_state["map_source_loaded"] = st.session_state.get(
        "map_source", MAP_SOURCE_LIVE_LATEST
    )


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


def fmt_zone_event(row: dict) -> str:
    event = str(row.get("event") or "").lower()
    event_vi = {"entered": "Vào", "exited": "Ra"}.get(event, event or "?")
    zone_type = str(row.get("zone_type") or "N/A").replace("_", " ")
    return f"{event_vi} · {zone_type}"


def fmt_panel_value(value, suffix: str = "") -> str:
    if value is None:
        return "N/A"
    try:
        if pd.isna(value):
            return "N/A"
    except (TypeError, ValueError):
        pass
    return f"{value}{suffix}"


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

def render_alert_rows(
    rows: list[dict],
    empty_message: str,
    detail_key: str,
    item_class: str = "og-violation-item",
) -> None:
    if not rows:
        st.caption(empty_message)
        return
    for row in rows:
        timestamp = fmt_alert_time(row.get("timestamp"))
        st.markdown(
            f"<div class='{_html.escape(item_class)}'>"
            f"<span><b>{_html.escape(fmt_alert_mmsi(row.get('mmsi')))}</b></span>"
            f"<span>{_html.escape(str(row.get(detail_key, 'N/A')))}</span>"
            f"<span style='font-size:10px;'>{_html.escape(timestamp)}</span>"
            f"</div>",
            unsafe_allow_html=True,
        )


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
