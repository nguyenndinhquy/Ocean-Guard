"""Sidebar renderer — one-column live controls + footer status."""

from __future__ import annotations

import html as _html

import streamlit as st

import config
from data_loaders import (
    load_live_bundle,
    load_recent_alerts,
    load_violation_history,
)
from formatters import (
    fmt_alert_mmsi,
    fmt_alert_speed,
    fmt_alert_time,
)
from state import STATUS_FILTER_MAP, TIME_WINDOW_MINUTES


def render_sidebar(fleet_summary: dict) -> None:
    """Render sidebar một cột: tổng quan, cảnh báo, lớp bản đồ, bộ lọc."""

    with st.sidebar:
        _render_live_status()              # fragment: tổng quan + cảnh báo (tự refresh 60s)
        _render_layer_controls()
        _live_fleet = st.session_state.get("_fleet_live", fleet_summary)
        _render_live_filters(_live_fleet)
        _render_legend()
        _render_connection_footer()        # fragment: footer sticky cuối sidebar (tự refresh 60s)


# ── Live status fragment (tự refresh, không cần full-page rerun) ───────────────

@st.fragment(run_every="60s")
def _render_live_status() -> None:
    """Tổng quan tàu + feed cảnh báo — tự nạp dữ liệu cached mỗi 60s."""
    _bust = st.session_state.get("_cache_bust", 0)
    _tw   = TIME_WINDOW_MINUTES.get(
        st.session_state.get("time_window", "1 giờ gần đây"), 60
    )
    _bundle = load_live_bundle(_tw, _bust)
    fleet = _bundle["fleet"]
    st.session_state["_fleet_live"] = fleet
    alert_data = {
        "recent_alerts":     load_recent_alerts(_bust),
        "violation_history": load_violation_history(_bust),
    }
    _render_fleet_overview(fleet)
    _render_alerts(alert_data)


@st.fragment(run_every="60s")
def _render_connection_footer() -> None:
    """Footer sticky cuối sidebar — tự nạp trạng thái DB mỗi 60s."""
    _bust = st.session_state.get("_cache_bust", 0)
    _tw   = TIME_WINDOW_MINUTES.get(
        st.session_state.get("time_window", "1 giờ gần đây"), 60
    )
    _bundle = load_live_bundle(_tw, _bust)
    _render_connection_status(_bundle["db"], _bundle["ok"])


# ── Các section trong Tab Live ────────────────────────────────────────────────

def _render_fleet_overview(fleet_summary: dict) -> None:
    with st.expander("Tổng quan tàu cá", expanded=True):
        col1, col2 = st.columns(2)
        _viol = fleet_summary["violation"]
        col1.metric("Vi phạm", _viol)
        col2.metric("Đang khai thác", fleet_summary["fishing"])
        col3, col4 = st.columns(2)
        col3.metric("Đang hoạt động", fleet_summary["active"])
        col4.metric("Tổng số tàu",    fleet_summary["total"])
        cap_col, btn_col = st.columns([3, 1])
        if fleet_summary.get("last_updated"):
            cap_col.caption(f"Cập nhật: {fleet_summary['last_updated']}")
        with btn_col:
            with st.container(key="btn_refresh_wrap"):
                if st.button("↺", key="btn_refresh", help="Làm mới dữ liệu"):
                    st.session_state["_cache_bust"] = st.session_state.get("_cache_bust", 0) + 1
                    st.rerun()


_ALERT_TITLE: dict[str, str] = {
    "violation":    "Đánh bắt trái phép trong vùng cấm",
    "outside_zone": "Tàu ra ngoài vùng khai thác hợp lệ",
    "both":         "Vi phạm IUU kết hợp vượt ranh giới EEZ",
}
# Phân mức độ nghiêm trọng cho feed cảnh báo (nhóm theo header).
_SEVERITY_OF: dict[str, str] = {
    "violation":    "critical",
    "both":         "critical",
    "outside_zone": "warning",
}
_SEVERITY_ORDER: tuple[str, ...] = ("critical", "warning")
_SEVERITY_HEADER: dict[str, str] = {
    "critical": "Nghiêm trọng",
    "warning":  "Cảnh báo",
}
_MAX_HOT_CARDS = 5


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


def _open_history_modal(mmsi: int) -> None:
    """Mở modal lịch sử vi phạm cho một tàu (lối vào hợp nhất)."""
    st.session_state["modal_open_mmsi"]     = mmsi
    st.session_state["modal_sel_mmsi"]      = mmsi
    st.session_state["modal_sel_mmsi_init"] = mmsi
    st.rerun()


def _render_alert_card(
    row: dict,
    sev: str,
    button_key: str | None = None,
    btn_container_key: str | None = None,
) -> None:
    """Thẻ cảnh báo: bấm cả thẻ để mở lịch sử tàu, nút → để focus bản đồ."""
    atype = row.get("alert_type", "violation")
    reg = fmt_alert_mmsi(row.get("mmsi"))
    title = _ALERT_TITLE.get(atype, "Vi phạm phát hiện")
    speed = fmt_alert_speed(row.get("speed"))
    ts = fmt_alert_time(row.get("timestamp"))
    lat = row.get("lat")
    lon = row.get("lon")
    coord_str = (
        f"{float(lat):.4f}°N · {float(lon):.4f}°E"
        if lat is not None and lon is not None
        else ""
    )
    mmsi_val = row.get("mmsi")
    _bkey = button_key or _alert_focus_key("card", id(row), row)
    _wrap = btn_container_key or f"afbtn_{_bkey[-12:]}"

    col_card, col_focus = st.columns([6, 1], vertical_alignment="center")
    with col_card:
        # Card-as-button: viền severity gắn qua CSS theo class st-key-ogcard-<sev>-…
        with st.container(key=f"ogcard-{sev}-{_bkey}"):
            label = (
                f"**{title}**  \n"
                f"{reg} · {speed}"
                + (f"  \n{coord_str}" if coord_str else "")
                + f"  \n{ts}"
            )
            if st.button(
                label,
                key=f"card_open_{_bkey}",
                width="stretch",
                help="Mở lịch sử vi phạm của tàu này",
            ) and mmsi_val is not None:
                _open_history_modal(int(mmsi_val))
    with col_focus:
        if mmsi_val is not None:
            with st.container(key=_wrap):
                if st.button("→", key=_bkey, help="Xem trên bản đồ"):
                    st.query_params["mmsi"] = str(int(mmsi_val))
                    st.rerun()


def _render_alerts(alert_data: dict[str, list[dict]]) -> None:
    recent  = alert_data.get("recent_alerts", [])
    history = alert_data.get("violation_history", [])
    n_recent = len(recent)

    if n_recent == 0:
        st.markdown(
            "<div class='og-alert-status og-alert-status-ok'>"
            "Không có vi phạm mới</div>",
            unsafe_allow_html=True,
        )
    else:
        buckets: dict[str, list[dict]] = {"critical": [], "warning": []}
        for row in recent:
            sev = _SEVERITY_OF.get(row.get("alert_type", "violation"), "critical")
            buckets[sev].append(row)

        shown = 0
        for sev in _SEVERITY_ORDER:
            rows = buckets[sev]
            if not rows:
                continue
            st.markdown(
                f"<div class='og-alert-group-header og-sev-{sev}'>"
                f"{_SEVERITY_HEADER[sev]} ({len(rows)})</div>",
                unsafe_allow_html=True,
            )
            for idx, row in enumerate(rows):
                if shown >= _MAX_HOT_CARDS:
                    break
                _render_alert_card(
                    row, sev,
                    button_key=_alert_focus_key(f"recent_{sev}", idx, row),
                    btn_container_key=f"afbtn_{sev}_{idx}",
                )
                shown += 1
            if shown >= _MAX_HOT_CARDS:
                break

        overflow = n_recent - shown
        if overflow > 0:
            st.caption(f"+{overflow} vi phạm nữa — xem trong Lịch sử vi phạm")

    # Lối vào DUY NHẤT tới bảng lịch sử vi phạm đầy đủ (modal tìm kiếm).
    if history:
        total_hist = len(history)
        if st.button(
            f"Lịch sử vi phạm ({total_hist} tàu)",
            key="btn_open_full_violation_history",
            width="stretch",
            help="Mở bảng lịch sử vi phạm (tìm kiếm theo biển số + lọc loại) và xem chi tiết tàu/lỗi/tình trạng",
        ):
            first_mmsi = history[0].get("mmsi")
            if first_mmsi is not None:
                _open_history_modal(int(first_mmsi))


def _render_layer_controls() -> None:
    with st.expander("Lớp bản đồ", expanded=True):
        st.checkbox("Ranh giới & Vùng cấm",  key="layer_boundaries_and_zones")
        st.checkbox("Cảnh báo vào/ra vùng",  key="layer_zone_alerts")


def _render_live_filters(fleet_summary: dict) -> None:
    with st.expander("Bộ lọc tàu", expanded=False):
        _counts: dict[str, int] = {
            "Tất cả":         fleet_summary.get("total", 0),
            "Đang hoạt động": fleet_summary.get("active", 0),
            "Ngoài vùng EEZ": fleet_summary.get("outside_zone", 0),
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
    """Footer sticky: trạng thái kết nối và độ tươi dữ liệu."""
    ok = bool(bundle_ok and db_status.get("ok"))
    if ok:
        last = db_status.get("last_update") or "N/A"
        body = (
            f"<div class='og-conn og-conn-ok'>"
            f"🟢 Live · cập nhật {_html.escape(str(last))}</div>"
        )
    else:
        err = db_status.get("error") or "DB chưa sẵn sàng"
        body = (
            f"<div class='og-conn og-conn-err'>"
            f"🔴 Mất kết nối - {_html.escape(str(err))}</div>"
        )
    st.markdown(
        "<div class='og-sidebar-footer'>"
        "<hr class='og-sidebar-footer-hr'/>"
        f"{body}"
        "</div>",
        unsafe_allow_html=True,
    )
