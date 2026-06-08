"""Floating overlay panels: selected vessel card + region/search bar."""

from __future__ import annotations

import html as _html

import streamlit as st

import config
import queries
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
            f"<p>MMSI {mmsi} · {_html.escape(status_text)}</p>"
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

        st.markdown("**Đăng ký / AIS**")
        registry_rows = [
            ("Biển số",    vessel_reg),
            ("Loại tàu",   sel_vessel_data.get("vessel_class") or sel_vessel_data.get("static_ship_type")),
            ("Hô hiệu",    sel_vessel_data.get("static_call_sign")),
            ("Chiều dài",  fmt_panel_float(sel_vessel_data.get("length_m"), " m")),
            ("Công suất",  fmt_panel_float(sel_vessel_data.get("engine_power_kw"), " kW", 0)),
            ("Dung tích",  fmt_panel_float(sel_vessel_data.get("tonnage_gt"), " GT", 0)),
            ("Mớn nước",   fmt_panel_float(sel_vessel_data.get("static_draught"), " m")),
            ("Đích đến",   sel_vessel_data.get("static_destination")),
            ("H3",         sel_vessel_data.get("h3_index")),
            ("Cập nhật",   sel_vessel_data.get("timestamp")),
        ]
        for label, value in registry_rows:
            st.caption(f"{label}: {fmt_panel_value(value)}")

        st.markdown("**Phân tích realtime**")
        render_info_rows([
            ("Mức rủi ro IUU",   fmt_panel_value(risk_label)),
            ("Trạng thái vùng",  fmt_panel_value(sel_vessel_data.get("zone_status_label_vi"))),
            ("Hành vi",          fmt_panel_value(sel_vessel_data.get("activity_label_vi"))),
            ("Điểm đánh bắt",    fmt_panel_percent(sel_vessel_data.get("fishing_score"))),
            ("Tin cậy hành vi",  fmt_panel_percent(sel_vessel_data.get("activity_confidence"))),
            ("Chất lượng vị trí", fmt_panel_value(sel_vessel_data.get("position_quality_label_vi"))),
            ("Tin cậy vị trí",   fmt_panel_percent(sel_vessel_data.get("location_confidence"))),
            ("Phương pháp vị trí", fmt_panel_value(sel_vessel_data.get("location_method"))),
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

        st.markdown("**Chuyến đi hiện tại**")
        if trip:
            tcol1, tcol2 = st.columns(2)
            tcol1.metric("Mã chuyến", str(trip.get("trip_id") or "N/A"))
            tcol2.metric("Điểm", fmt_count(trip.get("points")))
            tcol3, tcol4 = st.columns(2)
            tcol3.metric("Vi phạm", fmt_count(trip.get("violations")))
            tcol4.metric(" ", "", label_visibility="hidden")
            st.caption(
                f"Bắt đầu: {trip.get('start_time', 'N/A')} · "
                f"Kết thúc: {trip.get('end_time', 'N/A')}"
            )
        else:
            st.caption("Chưa có dữ liệu chuyến đi cho tàu này")

        col_track, col_hide, col_clear = st.columns(3)
        with col_track:
            if st.button("Hiện lộ trình", key="btn_overlay_show_track", width="stretch"):
                st.session_state["_request_track"] = True
                st.rerun()
        with col_hide:
            if st.button("Ẩn lộ trình", key="btn_overlay_hide_track", width="stretch"):
                st.session_state["_request_disable_track"] = True
                st.rerun()
        with col_clear:
            if st.button("Bỏ chọn", key="btn_overlay_clear_sel", width="stretch"):
                st.session_state["_request_clear_selection"] = True
                st.rerun()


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
                    st.session_state.pop("view_override", None)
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
            curr_selected = st.session_state.get("selected_mmsi")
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
                if chosen_mmsi != st.session_state.get("selected_mmsi"):
                    st.session_state["selected_mmsi"] = chosen_mmsi
                    st.session_state["_request_disable_track"] = True
                    if not st.session_state.get("lock_view_state"):
                        found = next((v for v in vessels_all if v["mmsi"] == chosen_mmsi), None)
                        if found:
                            st.session_state["view_override"] = {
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
