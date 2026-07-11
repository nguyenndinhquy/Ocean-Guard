"""Floating overlay panels: selected vessel card + region/search bar."""

from __future__ import annotations

import html as _html

import pandas as pd
import streamlit as st

import config
from data_loaders import (
    load_vessel_trail,
    load_vessel_trip,
    load_vessel_violation_events,
)
from formatters import (
    fmt_count,
    fmt_panel_float,
    fmt_panel_percent,
    fmt_panel_value,
    fmt_vessel_class,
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

        # Redesigned searchable table for lịch sử vi phạm (replaces previous custom div list)
        search = st.text_input("Tìm theo biển số", key="modal_search").strip().lower()

        type_filter = st.selectbox(
            "Loại cảnh báo",
            ["Tất cả", "Vùng cấm", "Ngoài EEZ", "Cả hai"],
            index=0,
            key="modal_type_filter",
            label_visibility="collapsed",
        )

        # Build display table (client-side on ≤75 rows — fast and sufficient)
        table_data: list[dict] = []
        for row in violation_history:
            raw_mmsi = row.get("mmsi")
            if raw_mmsi is None:
                continue
            row_mmsi = int(raw_mmsi)
            reg = mmsi_to_vessel_reg(row_mmsi)
            atype = row.get("alert_type", "violation")
            label = _modal_event_label(atype)
            ts = str(row.get("timestamp", ""))[:16]
            speed = row.get("speed")
            speed_str = f"{float(speed):.1f}" if speed is not None else "N/A"

            if search and search not in reg.lower():
                continue
            if type_filter == "Vùng cấm" and atype not in ("violation", "both"):
                continue
            if type_filter == "Ngoài EEZ" and atype not in ("outside_zone", "both"):
                continue
            if type_filter == "Cả hai" and atype != "both":
                continue

            table_data.append({
                "Biển số": reg,
                "Loại": label,
                "Thời gian": ts,
                "Tốc độ": speed_str,
                "_mmsi": row_mmsi,
            })

        if not table_data:
            st.info("Không tìm thấy tàu phù hợp với bộ lọc.")
        else:
            display_df = pd.DataFrame(table_data)[["Biển số", "Loại", "Thời gian", "Tốc độ"]]

            selection = st.dataframe(
                display_df,
                use_container_width=True,
                hide_index=True,
                on_select="rerun",
                selection_mode="single-row",
                key="violation_history_table",
            )

            sel_rows = getattr(getattr(selection, "selection", None), "rows", []) or []
            if sel_rows:
                chosen = sel_rows[0]
                if 0 <= chosen < len(table_data):
                    new_mmsi = table_data[chosen]["_mmsi"]
                    if new_mmsi != sel_mmsi:
                        st.session_state["modal_sel_mmsi"] = new_mmsi
                        st.rerun()

        st.caption(f"{len(table_data)} / {len(violation_history)} tàu có lịch sử cảnh báo")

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
            ("Loại tàu", fmt_vessel_class(vessel_live.get("vessel_class") or vessel_live.get("static_ship_type"))),
            ("Vị trí", _modal_coord(lat_val, lon_val)),
            ("Trạng thái vùng", fmt_panel_value(vessel_live.get("zone_status_label_vi"))),
            ("Chuyến hiện tại", fmt_panel_value(trip.get("trip_id")) if trip else "N/A"),
            ("Điểm GPS", fmt_count(trip.get("points")) if trip else "0"),
            ("Vi phạm chuyến", fmt_count(trip.get("violations")) if trip else "0"),
        ])

        # Enriched "Lỗi vi phạm & tình trạng" section (uses live + latest alert data)
        st.markdown("**Lỗi vi phạm & tình trạng**")
        risk_reason = (
            vessel_live.get("risk_reason")
            or latest_alert.get("risk_reason")
            or vessel_live.get("risk_label_vi")
            or latest_alert.get("risk_label_vi")
        )
        if risk_reason:
            st.markdown(
                f"<div class='og-analysis-note'><b>Lý do:</b> {_html.escape(str(risk_reason))}</div>",
                unsafe_allow_html=True,
            )

        is_viol = vessel_live.get("is_violation") or latest_alert.get("is_violation") or False
        is_out = vessel_live.get("is_outside_zone") or latest_alert.get("is_outside_zone") or False
        st.caption(
            f"Vi phạm vùng cấm: {'Có' if is_viol else 'Không'}   |   Ngoài EEZ: {'Có' if is_out else 'Không'}"
        )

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
    trip        = load_vessel_trip(mmsi)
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
            # Note: raw MMSI is backend-only — never surfaced here (Dashboard Display Rule).
            render_info_rows([
                ("Biển số",   vessel_reg),
                ("Loại tàu",  fmt_vessel_class(sel_vessel_data.get("vessel_class") or sel_vessel_data.get("static_ship_type"))),
                ("Hô hiệu",   fmt_panel_value(sel_vessel_data.get("static_call_sign"))),
                ("Chiều dài", fmt_panel_float(sel_vessel_data.get("length_m"), " m")),
                ("Công suất", fmt_panel_float(sel_vessel_data.get("engine_power_kw"), " kW", 0)),
                ("Dung tích", fmt_panel_float(sel_vessel_data.get("tonnage_gt"), " GT", 0)),
                ("Mớn nước",  fmt_panel_float(sel_vessel_data.get("static_draught"), " m")),
                ("Đích đến",  fmt_panel_value(sel_vessel_data.get("static_destination"))),
                ("Cập nhật",  fmt_panel_value(sel_vessel_data.get("timestamp"))),
            ])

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
                    st.session_state.pop("track_mmsi_fragment", None)
                    st.session_state.pop("track_fit_pending", None)
                    st.rerun(scope="fragment")
                else:
                    _df = load_vessel_trail(mmsi, limit=300)
                    if _df is None or _df.empty:
                        st.session_state["layer_track_fragment"] = False
                        st.session_state["track_data_fragment"]  = None
                        st.session_state.pop("track_mmsi_fragment", None)
                        st.session_state.pop("track_fit_pending", None)
                        st.warning("Chưa có lộ trình trong DB cho tàu này.")
                    else:
                        st.session_state["track_data_fragment"]  = _df
                        st.session_state["track_mmsi_fragment"]  = mmsi
                        st.session_state["layer_track_fragment"] = True
                        st.session_state["track_fit_pending"]    = True
                        st.rerun(scope="fragment")
        with col_clear:
            if st.button("Bỏ chọn", key="btn_overlay_clear_sel", width="stretch"):
                st.query_params.pop("mmsi", None)
                st.session_state["layer_track_fragment"] = False
                st.session_state["track_data_fragment"]  = None
                st.session_state.pop("track_mmsi_fragment", None)
                st.session_state.pop("track_fit_pending", None)
                st.rerun(scope="fragment")

        if is_tracking:
            _tdf = st.session_state.get("track_data_fragment")
            if _tdf is not None and not getattr(_tdf, "empty", True):
                _n = len(_tdf)
                _ts_col = _tdf["timestamp"] if "timestamp" in _tdf.columns else None
                if _ts_col is not None and _n > 0:
                    _t0 = str(_ts_col.iloc[0])[:16].replace("T", " ")
                    _t1 = str(_ts_col.iloc[-1])[:16].replace("T", " ")
                    st.caption(f"Đang hiện {_n} điểm · từ {_t0} → {_t1}")
                else:
                    st.caption(f"Đang hiện {_n} điểm lộ trình")


def _focus_vessel(vessels_all: list[dict], mmsi: int) -> None:
    """Chọn tàu: set query param, reset trail, dời viewport đến vị trí tàu."""
    st.query_params["mmsi"] = str(mmsi)
    st.session_state["layer_track_fragment"] = False
    st.session_state["track_data_fragment"]  = None
    st.session_state.pop("track_mmsi_fragment", None)
    st.session_state.pop("track_fit_pending", None)
    found = next((v for v in vessels_all if v["mmsi"] == mmsi), None)
    if found:
        st.session_state["view_override_fragment"] = {
            "lat": found["lat"], "lon": found["lon"], "zoom": 11,
        }
    st.rerun()


def render_map_search(vessels_all: list[dict]) -> None:
    """Thanh nổi trên bản đồ — chọn khu vực, tìm tàu."""
    with st.container(key="map_search_overlay"):
        col_reg, col_search = st.columns([2, 3], vertical_alignment="center")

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
                _r = REGIONS[_sel_region]
                st.session_state.pop("view_override_fragment", None)
                st.session_state["_vs"] = (_r["lat"], _r["lon"], _r["zoom"])
                st.rerun()

        # 2. Tìm tàu — lọc bằng text (tránh dựng selectbox 500+ mục mỗi rerun)
        with col_search:
            _mmsi_str = st.query_params.get("mmsi")
            curr_selected = int(_mmsi_str) if _mmsi_str and _mmsi_str.isdigit() else None

            query = st.text_input(
                "Tìm tàu cá",
                key="vessel_search_query",
                placeholder="Nhập biển số / MMSI…",
                label_visibility="collapsed",
            ).strip()

            if query:
                q = query.lower()
                matches = [
                    v for v in vessels_all
                    if q in str(v.get("vessel_reg") or mmsi_to_vessel_reg(v["mmsi"])).lower()
                    or q in str(v["mmsi"]).lower()
                ]
                if not matches:
                    st.caption("Không tìm thấy tàu")
                else:
                    opt_map: dict[str, int] = {}
                    labels: list[str] = []
                    for v in matches[:50]:
                        reg   = v.get("vessel_reg") or mmsi_to_vessel_reg(v["mmsi"])
                        label = f"{reg} ({status_label(v['status'])})"
                        labels.append(label)
                        opt_map[label] = v["mmsi"]
                    placeholder = f"{len(matches)} kết quả — chọn tàu…"
                    # Key phải đổi theo query: nếu giữ key cố định trong khi
                    # options thay đổi, giá trị đã chọn trước có thể không còn
                    # trong list mới → Streamlit raise "value not in options".
                    picked = st.selectbox(
                        "Kết quả tìm tàu",
                        options=[placeholder, *labels],
                        index=0,
                        key=f"vessel_search_result_{q}",
                        label_visibility="collapsed",
                    )
                    if picked != placeholder:
                        chosen_mmsi = opt_map[picked]
                        if chosen_mmsi != curr_selected:
                            _focus_vessel(vessels_all, chosen_mmsi)

