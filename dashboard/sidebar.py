"""Sidebar renderer — one-column live controls + footer status."""

from __future__ import annotations

import html as _html

import streamlit as st

import config
from formatters import (
    fmt_alert_mmsi,
    fmt_alert_speed,
    fmt_alert_time,
)
from state import STATUS_FILTER_MAP, TIME_WINDOW_MINUTES


def render_sidebar(
    fleet_summary: dict,
    db_status: dict,
    bundle_ok: bool,
    alert_data: dict[str, list[dict]],
) -> None:
    """Render sidebar một cột: tổng quan, cảnh báo, lớp bản đồ, bộ lọc."""

    with st.sidebar:
        _render_fleet_overview(fleet_summary)
        _render_alerts(alert_data)
        _render_layer_controls()
        _render_live_filters(fleet_summary)
        _render_legend()

    # ── Footer cố định (luôn hiện) ────────────────────────────────────────────
    st.sidebar.markdown(
        "<hr style='margin: 12px 0; border: none; border-top: 1px solid #d8e0ec;'/>",
        unsafe_allow_html=True,
    )
    _render_connection_status(db_status, bundle_ok)


# ── Các section trong Tab Live ────────────────────────────────────────────────

def _render_fleet_overview(fleet_summary: dict) -> None:
    with st.expander("Tổng quan tàu cá", expanded=True):
        col1, col2 = st.columns(2)
        _viol = fleet_summary["violation"]
        col1.metric("Vi phạm", _viol, delta=_viol if _viol else None, delta_color="inverse")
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
                    button_key=_alert_focus_key("recent", idx, row),
                    btn_container_key=f"afbtn_r_{idx}",
                )

    if history:
        with st.expander(f"📋 Lịch sử ({len(history)} tàu)", expanded=False):
            for row in history[:5]:
                atype = row.get("alert_type", "violation")
                cls = _ALERT_COLOR_CLASS.get(atype, "og-alert-item-red")
                reg = fmt_alert_mmsi(row.get("mmsi"))
                ts = fmt_alert_time(row.get("timestamp"))
                title = _ALERT_TITLE.get(atype, "Cảnh báo")
                st.markdown(
                    f"<div class='og-alert-item {cls}' style='padding:3px 8px;'>"
                    f"<span style='font-size:11px;'><b>{_html.escape(reg)}</b>"
                    f" <span style='opacity:0.75;'>· {_html.escape(title)}</span></span>"
                    f"<span style='font-size:10px;opacity:0.7;'>{_html.escape(ts)}</span>"
                    f"</div>",
                    unsafe_allow_html=True,
                )
            first_mmsi = history[0].get("mmsi")
            if first_mmsi is not None and st.button(
                f"Xem toàn bộ {len(history)} tàu →",
                key="btn_open_history_modal",
                width="stretch",
            ):
                _modal_mmsi = int(first_mmsi)
                st.session_state["modal_open_mmsi"] = _modal_mmsi
                st.session_state["modal_sel_mmsi"] = _modal_mmsi
                st.session_state["modal_sel_mmsi_init"] = _modal_mmsi
                st.rerun()


def _render_layer_controls() -> None:
    with st.expander("Lớp bản đồ", expanded=True):
        st.checkbox("Ranh giới & Vùng cấm",  key="layer_boundaries_and_zones")
        st.checkbox("Mật độ H3",             key="layer_h3")
        st.checkbox("Cảnh báo vào/ra vùng",  key="layer_zone_alerts")


def _render_live_filters(fleet_summary: dict) -> None:
    with st.expander("Bộ lọc tàu", expanded=False):
        _counts: dict[str, int] = {
            "Tất cả":         fleet_summary.get("total", 0),
            "Đang hoạt động": fleet_summary.get("active", 0),
            "Ngoài vùng EEZ": 0,
            "Vi phạm IUU":    fleet_summary.get("violation", 0),
        }
        st.radio(
            "Trạng thái tàu",
            list(STATUS_FILTER_MAP.keys()),
            key="status_filter",
            format_func=lambda k: f"{k} ({_counts.get(k, 0)})" if k != "Tất cả" else k,
        )
        st.selectbox(
            "Khung thời gian",
            options=list(TIME_WINDOW_MINUTES.keys()),
            key="time_window",
        )


# ── Legend ────────────────────────────────────────────────────────────────────

def _legend_dot(color: str, label: str, shape: str = "dot") -> str:
    cls = "og-legend-line" if shape == "line" else "og-legend-dot"
    return (
        f"<div class='og-legend-row'>"
        f"<span class='{cls}' style='background:{color};'></span>"
        f"<span>{_html.escape(label)}</span></div>"
    )


def _render_legend() -> None:
    with st.expander("Chú giải", expanded=False):
        rows = ["<div class='og-legend-group'>Trạng thái tàu</div>"]
        rows += [
            _legend_dot(config.STATUS_HEX[k], config.STATUS_LABEL_VI[k])
            for k in config.STATUS_PRIORITY
            if k in config.STATUS_HEX
        ]
        rows += ["<div class='og-legend-group'>Ranh giới biển</div>"]
        rows += [_legend_dot(c, lbl, "line") for lbl, c in config.BOUNDARY_LEGEND.items()]
        rows += ["<div class='og-legend-group'>Sự kiện & vùng cấm</div>"]
        rows += [_legend_dot(c, lbl) for lbl, c in config.EXTRA_LEGEND.items()]
        st.markdown("".join(rows), unsafe_allow_html=True)


# ── Footer sections ───────────────────────────────────────────────────────────

def _render_connection_status(db_status: dict, bundle_ok: bool) -> None:
    """Footer: trạng thái kết nối và độ tươi dữ liệu."""
    ok = bool(bundle_ok and db_status.get("ok"))
    if ok:
        last = db_status.get("last_update") or "N/A"
        st.sidebar.markdown(
            f"<div class='og-conn og-conn-ok'>🟢 Live · cập nhật {_html.escape(str(last))}</div>",
            unsafe_allow_html=True,
        )
    else:
        err = db_status.get("error") or "DB chưa sẵn sàng"
        st.sidebar.markdown(
            f"<div class='og-conn og-conn-err'>🔴 Mất kết nối - {_html.escape(str(err))}</div>",
            unsafe_allow_html=True,
        )
