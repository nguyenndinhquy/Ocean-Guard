"""Floating overlay panels: selected vessel card + region/search bar."""

from __future__ import annotations

import html as _html

import streamlit as st

import config
import queries
from data_loaders import load_vessel_trip, load_vessel_violation_events
from formatters import (
    fmt_count,
    fmt_panel_float,
    fmt_panel_percent,
    fmt_panel_value,
    mmsi_to_vessel_reg,
    render_info_rows,
    risk_badge_class,
    vessel_display_name,
)
from state import DEFAULT_REGION_KEY, REGIONS
from status import status_label


_VIOLATION_TYPE_LABELS: dict[str, str] = {
    "violation": "Vùng cấm",
    "outside_zone": "Ngoài EEZ",
    "both": "Vùng cấm + ngoài EEZ",
}


def _modal_event_label(alert_type: object) -> str:
    return _VIOLATION_TYPE_LABELS.get(str(alert_type or ""), "Cảnh báo")


def _modal_coord(lat: object, lon: object) -> str:
    if lat is None or lon is None:
        return "N/A"
    try:
        return f"{float(lat):.4f}, {float(lon):.4f}"
    except (TypeError, ValueError):
        return "N/A"


def _prefer_live_value(vessel_live: dict, latest_alert: dict, key: str):
    value = vessel_live.get(key)
    return value if value is not None else latest_alert.get(key)


@st.dialog("📋 Lịch sử vi phạm IUU", width="large")
def show_violation_history_modal(
    init_mmsi: int,
    violation_history: list[dict],
    vessels_all: list[dict],
) -> None:
    """Dialog xem lịch sử vi phạm và chi tiết tàu theo MMSI được chọn."""
    if (
        st.session_state.get("modal_sel_mmsi_init") != init_mmsi
        or st.session_state.get("modal_open_mmsi") != init_mmsi
    ):
        st.session_state["modal_sel_mmsi"] = init_mmsi
        st.session_state["modal_sel_mmsi_init"] = init_mmsi

    sel_mmsi = int(st.session_state.get("modal_sel_mmsi") or init_mmsi)
    live_by_mmsi = {int(v["mmsi"]): v for v in vessels_all if v.get("mmsi") is not None}
    history_by_mmsi = {
        int(r["mmsi"]): r for r in violation_history if r.get("mmsi") is not None
    }

    col_list, col_detail = st.columns([2, 3], gap="medium")
    with col_list:
        if st.button("Đóng", key="modal_close_violation_history", width="stretch"):
            st.session_state["modal_open_mmsi"] = None
            st.session_state["modal_sel_mmsi"] = None
            st.session_state["modal_sel_mmsi_init"] = None
            st.rerun()

        search = st.text_input("Tìm theo biển số", key="modal_search").strip().lower()
        st.caption(f"{len(violation_history)} tàu có cảnh báo gần nhất")

        matches = []
        for row in violation_history:
            raw_mmsi = row.get("mmsi")
            if raw_mmsi is None:
                continue
            row_mmsi = int(raw_mmsi)
            reg = mmsi_to_vessel_reg(row_mmsi)
            if search and search not in reg.lower():
                continue
            matches.append((row_mmsi, reg, row))

        if not matches:
            st.info("Không tìm thấy tàu phù hợp.")

        for idx, (row_mmsi, reg, row) in enumerate(matches[:75]):
            is_selected = row_mmsi == sel_mmsi
            cls = "og-modal-item og-modal-item-selected" if is_selected else "og-modal-item"
            item_col, btn_col = st.columns([5, 1])
            with item_col:
                st.markdown(
                    f"<div class='{cls}'>"
                    f"<b>{_html.escape(reg)}</b><br/>"
                    f"<span>{_html.escape(_modal_event_label(row.get('alert_type')))}</span>"
                    f"<span style='float:right;'>{_html.escape(str(row.get('timestamp', ''))[:16])}</span>"
                    f"</div>",
                    unsafe_allow_html=True,
                )
            with btn_col:
                if st.button("▶", key=f"modal_select_{idx}_{row_mmsi}", help="Xem chi tiết"):
                    st.session_state["modal_sel_mmsi"] = row_mmsi
                    st.rerun()

    with col_detail:
        vessel_live = live_by_mmsi.get(sel_mmsi, {})
        latest_alert = history_by_mmsi.get(sel_mmsi, {})
        reg = vessel_live.get("vessel_reg") or mmsi_to_vessel_reg(sel_mmsi)
        display_name = vessel_display_name(sel_mmsi, vessel_live.get("static_vessel_name"))
        risk_label = vessel_live.get("risk_label_vi") or "Đang theo dõi"
        risk_class = risk_badge_class(vessel_live.get("risk_level"))

        st.markdown(
            "<div class='og-vessel-card-head'>"
            "<div>"
            f"<h3>{_html.escape(display_name)}</h3>"
            f"<p>{_html.escape(reg)}</p>"
            "</div>"
            f"<span class='og-risk-badge {risk_class}'>{_html.escape(str(risk_label))}</span>"
            "</div>",
            unsafe_allow_html=True,
        )

        speed_val = _prefer_live_value(vessel_live, latest_alert, "speed")
        lat_val = _prefer_live_value(vessel_live, latest_alert, "lat")
        lon_val = _prefer_live_value(vessel_live, latest_alert, "lon")
        trip = load_vessel_trip(sel_mmsi)
        events = load_vessel_violation_events(sel_mmsi, limit=20)

        dcol1, dcol2 = st.columns(2)
        dcol1.metric("Tốc độ", fmt_panel_float(speed_val, " kn"))
        dcol2.metric("Sự kiện", fmt_count(len(events)))
        render_info_rows([
            ("Loại tàu", fmt_panel_value(vessel_live.get("vessel_class") or vessel_live.get("static_ship_type"))),
            ("Vị trí", _modal_coord(lat_val, lon_val)),
            ("Trạng thái vùng", fmt_panel_value(vessel_live.get("zone_status_label_vi"))),
            ("Chuyến hiện tại", fmt_panel_value(trip.get("trip_id")) if trip else "N/A"),
            ("Điểm GPS", fmt_count(trip.get("points")) if trip else "0"),
            ("Vi phạm chuyến", fmt_count(trip.get("violations")) if trip else "0"),
        ])

        st.markdown("**Sự kiện vi phạm gần nhất**")
        if not events:
            st.info("Chưa có sự kiện vi phạm cho tàu này.")
        for event in events:
            st.markdown(
                "<div class='og-modal-violation-row'>"
                f"<span><b>{_html.escape(str(event.get('timestamp', ''))[:16])}</b></span>"
                f"<span>{_html.escape(_modal_event_label(event.get('alert_type')))}</span>"
                f"<span>{_html.escape(fmt_panel_float(event.get('speed'), ' kn'))}</span>"
                f"<span>{_html.escape(_modal_coord(event.get('lat'), event.get('lon')))}</span>"
                "</div>",
                unsafe_allow_html=True,
            )


def render_selected_vessel_overlay(sel_vessel_data: dict | None) -> None:
    """Panel nổi bên phải — thông tin chi tiết tàu được chọn trên bản đồ."""
    if sel_vessel_data is None:
        return

    mmsi        = int(sel_vessel_data["mmsi"])
    trip        = queries.load_vessel_trip(mmsi)
    vessel_reg  = sel_vessel_data.get("vessel_reg") or mmsi_to_vessel_reg(mmsi)
    ais_name    = sel_vessel_data.get("static_vessel_name")
    display_name = vessel_display_name(mmsi, ais_name)
    status_text = status_label(sel_vessel_data.get("status") or config.STATUS_FALLBACK)
    risk_label  = sel_vessel_data.get("risk_label_vi") or "Bình thường"
    risk_reason = sel_vessel_data.get("risk_reason") or "Chưa có tín hiệu rủi ro"
    risk_class  = risk_badge_class(sel_vessel_data.get("risk_level"))

    with st.container(key="selected_vessel_overlay"):
        st.markdown(
            "<div class='og-vessel-card-head'>"
            "<div>"
            f"<h3>{_html.escape(display_name)}</h3>"
            f"<p>{_html.escape(status_text)}</p>"
            "</div>"
            f"<span class='og-risk-badge {risk_class}'>{_html.escape(str(risk_label))}</span>"
            "</div>",
            unsafe_allow_html=True,
        )

        col_a, col_b = st.columns(2)
        col_a.metric("Tốc độ", fmt_panel_float(sel_vessel_data.get("speed"), " kn"))
        col_b.metric("Hướng",  fmt_panel_value(sel_vessel_data.get("heading"), "°"))

        col_c, col_d = st.columns(2)
        col_c.metric("Vĩ độ",  fmt_panel_float(sel_vessel_data.get("lat"), digits=5))
        col_d.metric("Kinh độ", fmt_panel_float(sel_vessel_data.get("lon"), digits=5))

        st.markdown("**Phân tích realtime**")
        render_info_rows([
            ("Mức rủi ro IUU",   fmt_panel_value(risk_label)),
            ("Trạng thái vùng",  fmt_panel_value(sel_vessel_data.get("zone_status_label_vi"))),
            ("Hành vi",          fmt_panel_value(sel_vessel_data.get("activity_label_vi"))),
        ])
        st.markdown(
            "<div class='og-analysis-note'>"
            f"<b>Lý do rủi ro</b><span>{_html.escape(str(risk_reason))}</span>"
            "</div>",
            unsafe_allow_html=True,
        )

        activity_reason = sel_vessel_data.get("activity_reason")
        if activity_reason:
            st.markdown(
                "<div class='og-analysis-note'>"
                f"<b>Lý do hành vi</b><span>{_html.escape(str(activity_reason))}</span>"
                "</div>",
                unsafe_allow_html=True,
            )

        location_warning = sel_vessel_data.get("location_warning")
        if location_warning:
            st.markdown(
                "<div class='og-analysis-note og-analysis-warning'>"
                f"<b>Cảnh báo truyền tin</b><span>{_html.escape(str(location_warning))}</span>"
                "</div>",
                unsafe_allow_html=True,
            )

        with st.expander("Thông tin đăng ký", expanded=False):
            reg_rows = [
                ("Biển số",   vessel_reg),
                ("Loại tàu",  sel_vessel_data.get("vessel_class") or sel_vessel_data.get("static_ship_type")),
                ("Hô hiệu",   sel_vessel_data.get("static_call_sign")),
                ("Chiều dài", fmt_panel_float(sel_vessel_data.get("length_m"), " m")),
                ("Công suất", fmt_panel_float(sel_vessel_data.get("engine_power_kw"), " kW", 0)),
                ("Dung tích", fmt_panel_float(sel_vessel_data.get("tonnage_gt"), " GT", 0)),
                ("Mớn nước",  fmt_panel_float(sel_vessel_data.get("static_draught"), " m")),
                ("Đích đến",  sel_vessel_data.get("static_destination")),
                ("Cập nhật",  sel_vessel_data.get("timestamp")),
                ("MMSI",      str(mmsi)),
            ]
            for label, value in reg_rows:
                st.caption(f"{label}: {fmt_panel_value(value)}")

        with st.expander("Phân tích hành vi", expanded=False):
            render_info_rows([
                ("Điểm đánh bắt",      fmt_panel_percent(sel_vessel_data.get("fishing_score"))),
                ("Tin cậy hành vi",    fmt_panel_percent(sel_vessel_data.get("activity_confidence"))),
                ("Tin cậy vị trí",     fmt_panel_percent(sel_vessel_data.get("location_confidence"))),
                ("Phương pháp vị trí", fmt_panel_value(sel_vessel_data.get("location_method"))),
            ])

        st.markdown("**Chuyến đi hiện tại**")
        if trip:
            tcol1, tcol2 = st.columns(2)
            tcol1.metric("Vi phạm",  fmt_count(trip.get("violations")))
            tcol2.metric("Điểm GPS", fmt_count(trip.get("points")))
            st.caption(
                f"Bắt đầu: {trip.get('start_time', 'N/A')} · "
                f"Kết thúc: {trip.get('end_time', 'N/A')}"
            )
        else:
            st.caption("Chưa có dữ liệu chuyến đi cho tàu này")

        col_track, col_clear = st.columns(2)
        with col_track:
            is_tracking = bool(st.session_state.get("layer_track_fragment", False))
            btn_label = "Ẩn lộ trình" if is_tracking else "Hiện lộ trình"
            if st.button(btn_label, key="btn_overlay_trail_toggle", width="stretch"):
                if is_tracking:
                    st.session_state["layer_track_fragment"] = False
                    st.session_state["track_data_fragment"]  = None
                else:
                    _df = queries.load_vessel_trail(mmsi, limit=300)
                    st.session_state["track_data_fragment"]  = _df
                    st.session_state["layer_track_fragment"] = True
                st.rerun(scope="fragment")
        with col_clear:
            if st.button("Bỏ chọn", key="btn_overlay_clear_sel", width="stretch"):
                st.query_params.pop("mmsi", None)
                st.session_state["layer_track_fragment"] = False
                st.session_state["track_data_fragment"]  = None
                st.rerun(scope="fragment")


def render_map_search(vessels_all: list[dict]) -> None:
    """Thanh nổi trên bản đồ — chọn khu vực, tìm tàu, khoá viewport."""
    with st.container(key="map_search_overlay"):
        col_reg, col_search, col_lock = st.columns([2.2, 3.2, 1.6], vertical_alignment="center")

        # 1. Chọn khu vực
        with col_reg:
            _sel_region = st.selectbox(
                "Khu vực",
                options=list(REGIONS.keys()),
                key="selected_region",
                label_visibility="collapsed",
            )
            if st.session_state.get("selected_region_last") != _sel_region:
                st.session_state["selected_region_last"] = _sel_region
                if not st.session_state.get("lock_view_state"):
                    _r = REGIONS[_sel_region]
                    st.session_state.pop("view_override_fragment", None)
                    st.session_state["_vs"] = (_r["lat"], _r["lon"], _r["zoom"])
                st.rerun()

        # 2. Tìm tàu
        with col_search:
            options = ["Tìm tàu cá..."]
            mmsi_map: dict[str, int] = {}
            for v in vessels_all:
                mmsi_val   = v["mmsi"]
                v_reg      = v.get("vessel_reg") or mmsi_to_vessel_reg(mmsi_val)
                v_status   = status_label(v["status"])
                label      = f"{v_reg} ({v_status})"
                options.append(label)
                mmsi_map[label] = mmsi_val

            default_idx = 0
            _mmsi_str = st.query_params.get("mmsi")
            curr_selected = int(_mmsi_str) if _mmsi_str and _mmsi_str.isdigit() else None
            if curr_selected is not None:
                for i, opt in enumerate(options[1:], start=1):
                    if mmsi_map.get(opt) == curr_selected:
                        default_idx = i
                        break

            selected_opt = st.selectbox(
                "Tìm tàu cá",
                options=options,
                index=default_idx,
                key="_vessel_search_widget",
                label_visibility="collapsed",
            )

            if selected_opt != "Tìm tàu cá...":
                chosen_mmsi = mmsi_map[selected_opt]
                if chosen_mmsi != curr_selected:
                    st.query_params["mmsi"] = str(chosen_mmsi)
                    st.session_state["layer_track_fragment"] = False
                    st.session_state["track_data_fragment"]  = None
                    if not st.session_state.get("lock_view_state"):
                        found = next((v for v in vessels_all if v["mmsi"] == chosen_mmsi), None)
                        if found:
                            st.session_state["view_override_fragment"] = {
                                "lat": found["lat"], "lon": found["lon"], "zoom": 11,
                            }
                    st.rerun()

        # 3. Khoá viewport
        with col_lock:
            st.toggle(
                "Khóa bản đồ",
                key="lock_view_state",
                help="Khóa góc nhìn và tắt thao tác kéo bản đồ sang khu vực khác",
            )
