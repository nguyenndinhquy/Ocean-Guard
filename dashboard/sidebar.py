"""Sidebar renderer — Tab Live + Tab Lịch sử + footer sections."""

from __future__ import annotations

import html as _html

import streamlit as st

from formatters import (
    fmt_alert_mmsi,
    fmt_alert_speed,
    fmt_alert_time,
)


def render_sidebar(
    fleet_summary: dict,
    db_status: dict,
    bundle_ok: bool,
    alert_data: dict[str, list[dict]],
) -> None:
    """Render toàn bộ sidebar với 2 tab chính và footer cố định."""

    tab_live, tab_hist = st.sidebar.tabs(["Giám sát Live", "Lịch sử & Ngư trường"])

    # ── TAB 1: GIÁM SÁT LIVE ─────────────────────────────────────────────────
    with tab_live:
        _render_fleet_overview(fleet_summary, bundle_ok, db_status)
        _render_alerts(alert_data)
        _render_layer_controls()
        _render_live_filters()

    # ── TAB 2: LỊCH SỬ & NGƯ TRƯỜNG ─────────────────────────────────────────
    with tab_hist:
        st.markdown(
            "📊 **Dữ liệu ngư trường AIS 2024** đã được chuyển sang trang phân tích riêng.",
            unsafe_allow_html=False,
        )
        st.page_link(
            "pages/1_Lich_su_Ngu_truong.py",
            label="Mở trang Lịch sử & Ngư trường",
            icon="📈",
        )
        st.caption("Lọc theo quý, loại tàu, xem top tàu đánh bắt nhiều nhất.")

    # ── Footer cố định (luôn hiện) ────────────────────────────────────────────
    st.sidebar.markdown(
        "<hr style='margin: 12px 0; border: none; border-top: 1px solid #d8e0ec;'/>",
        unsafe_allow_html=True,
    )
    _render_autorefresh_footer()


# ── Các section trong Tab Live ────────────────────────────────────────────────

def _render_fleet_overview(fleet_summary: dict, bundle_ok: bool, db_status: dict) -> None:
    with st.expander("Tổng quan tàu cá", expanded=True):
        col1, col2 = st.columns(2)
        col1.metric("Vi phạm",        fleet_summary["violation"])
        col2.metric("Đang khai thác", fleet_summary["fishing"])
        col3, col4 = st.columns(2)
        col3.metric("Đang hoạt động", fleet_summary["active"])
        col4.metric("Tổng số tàu",    fleet_summary["total"])
        cap_col, btn_col = st.columns([3, 1])
        if fleet_summary.get("last_updated"):
            cap_col.caption(f"Cập nhật: {fleet_summary['last_updated']}")
        if btn_col.button("↺", key="btn_refresh", help="Làm mới dữ liệu"):
            st.session_state["_cache_bust"] = st.session_state.get("_cache_bust", 0) + 1
            st.rerun()


_ALERT_TITLE: dict[str, str] = {
    "violation":    "Đánh bắt trái phép trong vùng cấm",
    "outside_zone": "Tàu ra ngoài vùng khai thác hợp lệ",
    "both":         "Vi phạm IUU kết hợp vượt ranh giới EEZ",
}
_ALERT_DESC: dict[str, str] = {
    "violation":    "Tàu đang hoạt động khai thác bên trong vùng biển bị kiểm soát (IUU).",
    "outside_zone": "Tàu đã di chuyển ra ngoài ranh giới vùng đặc quyền kinh tế (EEZ).",
    "both":         "Tàu vừa vi phạm vùng cấm khai thác, vừa vượt qua ranh giới EEZ.",
}
_ALERT_COLOR_CLASS: dict[str, str] = {
    "violation":    "og-alert-item-red",
    "outside_zone": "og-alert-item-orange",
    "both":         "og-alert-item-red",
}


def _alert_key_part(value) -> str:
    if value is None:
        return "none"
    return "".join(ch if ch.isalnum() else "_" for ch in str(value))


def _alert_focus_key(scope: str, idx: int, row: dict) -> str:
    raw_ts = row.get("timestamp")
    return (
        f"alert_focus_{scope}_{idx}_"
        f"{_alert_key_part(row.get('mmsi'))}_"
        f"{_alert_key_part(raw_ts)}_"
        f"{_alert_key_part(row.get('alert_type', 'violation'))}"
    )


def _render_alert_card(
    row: dict,
    compact: bool = False,
    button_key: str | None = None,
    btn_container_key: str | None = None,
) -> None:
    """Alert card với tọa độ và nút focus tàu trên bản đồ."""
    atype = row.get("alert_type", "violation")
    reg = fmt_alert_mmsi(row.get("mmsi"))
    title = _ALERT_TITLE.get(atype, "Vi phạm phát hiện")
    desc = _ALERT_DESC.get(atype, "")
    speed = fmt_alert_speed(row.get("speed"))
    ts = fmt_alert_time(row.get("timestamp"))
    cls = _ALERT_COLOR_CLASS.get(atype, "og-alert-item-red")
    lat = row.get("lat")
    lon = row.get("lon")
    coord_str = (
        f"{float(lat):.4f}°N  {float(lon):.4f}°E"
        if lat is not None and lon is not None
        else ""
    )
    mmsi_val = row.get("mmsi")
    _bkey = button_key or _alert_focus_key("card", id(row), row)
    _wrap = btn_container_key or f"afbtn_{_bkey[-12:]}"

    col_card, col_focus, col_modal = st.columns([5, 1, 1])
    if compact:
        with col_card:
            st.markdown(
                f"<div class='og-alert-item {cls}' style='padding:3px 8px;'>"
                f"<span style='font-size:11px;'><b>{_html.escape(reg)}</b>"
                f" <span style='opacity:0.75;'>· {_html.escape(title)}</span></span>"
                f"<span style='font-size:10px;opacity:0.7;'>{_html.escape(ts)}</span>"
                f"</div>",
                unsafe_allow_html=True,
            )
        with col_focus:
            if mmsi_val is not None:
                with st.container(key=_wrap):
                    if st.button("→", key=_bkey, help="Xem trên bản đồ"):
                        st.query_params["mmsi"] = str(int(mmsi_val))
        with col_modal:
            if mmsi_val is not None:
                if st.button("📋", key=f"modal_open_{_bkey}", help="Mở lịch sử vi phạm"):
                    _modal_mmsi = int(mmsi_val)
                    st.session_state["modal_open_mmsi"] = _modal_mmsi
                    st.session_state["modal_sel_mmsi"] = _modal_mmsi
                    st.session_state["modal_sel_mmsi_init"] = _modal_mmsi
                    st.rerun()
    else:
        with col_card:
            st.markdown(
                f"<div class='og-alert-card {cls}'>"
                f"<div class='og-alert-card-title'>{_html.escape(title)}</div>"
                f"<div class='og-alert-card-vessel'>🚢 {_html.escape(reg)}"
                f"  ·  {_html.escape(speed)}</div>"
                + (
                    f"<div class='og-alert-card-coord'>📍 {coord_str}</div>"
                    if coord_str
                    else ""
                )
                + f"<div class='og-alert-card-desc'>{_html.escape(desc)}</div>"
                f"<div class='og-alert-card-time'>{_html.escape(ts)}</div>"
                f"</div>",
                unsafe_allow_html=True,
            )
        with col_focus:
            if mmsi_val is not None:
                with st.container(key=_wrap):
                    if st.button("→", key=_bkey, help="Xem trên bản đồ"):
                        st.query_params["mmsi"] = str(int(mmsi_val))
        with col_modal:
            if mmsi_val is not None:
                if st.button("📋", key=f"modal_open_{_bkey}", help="Mở lịch sử vi phạm"):
                    _modal_mmsi = int(mmsi_val)
                    st.session_state["modal_open_mmsi"] = _modal_mmsi
                    st.session_state["modal_sel_mmsi"] = _modal_mmsi
                    st.session_state["modal_sel_mmsi_init"] = _modal_mmsi
                    st.rerun()


def _render_alerts(alert_data: dict[str, list[dict]]) -> None:
    recent  = alert_data.get("recent_alerts", [])
    history = alert_data.get("violation_history", [])
    n_recent = len(recent)

    if n_recent > 0:
        st.markdown(
            f"<div class='og-alert-status og-alert-status-active'>"
            f"🔴 {n_recent} vi phạm mới trong 3 phút qua</div>",
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            "<div class='og-alert-status og-alert-status-ok'>"
            "✅ Không có vi phạm mới</div>",
            unsafe_allow_html=True,
        )

    if recent:
        with st.expander("Vi phạm gần đây", expanded=True):
            for idx, row in enumerate(recent):
                _render_alert_card(
                    row,
                    compact=False,
                    button_key=_alert_focus_key("recent", idx, row),
                    btn_container_key=f"afbtn_r_{idx}",
                )

    if history:
        with st.expander(f"📋 Lịch sử ({len(history)} cảnh báo)", expanded=False):
            for idx, row in enumerate(history):
                _render_alert_card(
                    row,
                    compact=True,
                    button_key=_alert_focus_key("history", idx, row),
                    btn_container_key=f"afbtn_h_{idx}",
                )


def _render_layer_controls() -> None:
    with st.expander("Lớp bản đồ", expanded=True):
        st.checkbox("Ranh giới & Vùng cấm",    key="layer_boundaries_and_zones")
        st.checkbox("Mật độ H3",               key="layer_h3")
        st.checkbox("Lộ trình & Sự kiện vùng", key="layer_track_and_events")
        st.checkbox("Ngư trường AIS 2024",     key="layer_historical")


def _render_live_filters() -> None:
    with st.expander("Bộ lọc tàu", expanded=False):
        st.radio(
            "Trạng thái tàu",
            ["Tất cả", "Đang hoạt động", "Ngoài vùng EEZ", "Vi phạm IUU"],
            key="status_filter",
        )


# ── Footer sections ───────────────────────────────────────────────────────────

def _render_autorefresh_footer() -> None:
    st.sidebar.slider(
        "Tự động làm mới (giây)",
        min_value=30,
        max_value=300,
        step=30,
        key="autorefresh_secs",
    )
