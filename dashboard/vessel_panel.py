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
