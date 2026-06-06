"""Sidebar renderer — Tab Live + Tab Lịch sử + footer sections."""

from __future__ import annotations

import html as _html
from datetime import date, datetime, timedelta

import streamlit as st

import config
import queries
from data_loaders import (
    load_historical_metadata,
    load_historical_summary,
)
from formatters import (
    clear_map_source_cache,
    coerce_date_range,
    fmt_alert_mmsi,
    fmt_alert_time,
    fmt_count,
    fmt_zone_event,
    live_staleness_minutes,
    render_alert_rows,
)
from state import TIME_WINDOW_MINUTES


def render_sidebar(
    fleet_summary: dict,
    vessels_all: list[dict],
    sel_vessel_data: dict | None,
    db_status: dict,
    bundle_ok: bool,
    alert_data: dict[str, list[dict]],
    zone_hexes: list[dict],
    all_boundary_data: dict[str, list[dict]],
) -> None:
    """Render toàn bộ sidebar với 2 tab chính và footer cố định."""

    tab_live, tab_hist = st.sidebar.tabs(["Giám sát Live", "Lịch sử & Ngư trường"])

    # ── TAB 1: GIÁM SÁT LIVE ─────────────────────────────────────────────────
    with tab_live:
        _render_fleet_overview(fleet_summary, bundle_ok, db_status)
        _render_alerts(alert_data)
        _render_live_filters()

    # ── TAB 2: LỊCH SỬ & NGƯ TRƯỜNG ─────────────────────────────────────────
    with tab_hist:
        _render_historical_tab()

    # ── Footer cố định (luôn hiện) ────────────────────────────────────────────
    st.sidebar.markdown(
        "<hr style='margin: 12px 0; border: none; border-top: 1px solid #d8e0ec;'/>",
        unsafe_allow_html=True,
    )
    _render_map_layers(zone_hexes)
    _render_advanced_config(vessels_all, all_boundary_data, zone_hexes, db_status)


# ── Các section trong Tab Live ────────────────────────────────────────────────

def _render_fleet_overview(fleet_summary: dict, bundle_ok: bool, db_status: dict) -> None:
    with st.expander("Tổng quan tàu cá", expanded=True):
        col1, col2 = st.columns(2)
        col1.metric("Tổng số tàu",   fleet_summary["total"])
        col2.metric("Đang hoạt động", fleet_summary["active"])
        col3, col4 = st.columns(2)
        col3.metric("Đang khai thác", fleet_summary["fishing"])
        col4.metric("Vi phạm",        fleet_summary["violation"])
        if fleet_summary.get("last_updated"):
            st.caption(f"Dữ liệu gần nhất: {fleet_summary['last_updated']}")
        if (
            fleet_summary["total"] == 0
            and bundle_ok
            and (db_status.get("record_count") or 0) > 0
        ):
            st.warning("Hệ thống không nhận được dữ liệu tàu", icon="⚠️")


_ALERT_TYPE_VI = {
    "violation":    ("🔴", "Vi phạm IUU",       "og-alert-item-red"),
    "outside_zone": ("🟡", "Ngoài vùng EEZ",    "og-alert-item-orange"),
    "both":         ("🔴", "Vi phạm + Ngoài EEZ", "og-alert-item-red"),
}


def _alert_type_parts(alert_type: str) -> tuple[str, str, str]:
    return _ALERT_TYPE_VI.get(alert_type, ("🔴", "Vi phạm", "og-alert-item-red"))


def _render_alerts(alert_data: dict[str, list[dict]]) -> None:
    with st.expander("CẢNH BÁO", expanded=True):

        # ── 1. Vừa phát hiện (3-5 tàu mới nhất) ─────────────────────────────
        recent = alert_data.get("recent_alerts", [])
        st.markdown("**🔴 Vừa phát hiện**")
        if not recent:
            st.caption("Không có vi phạm mới trong 3 phút qua")
        else:
            for row in recent:
                emoji, label, css_cls = _alert_type_parts(row.get("alert_type", "violation"))
                ts     = fmt_alert_time(row.get("timestamp"))
                mmsi_s = fmt_alert_mmsi(row.get("mmsi"))
                detail = _html.escape(str(row.get("detail", "")))
                st.markdown(
                    f"<div class='og-alert-item {css_cls}'>"
                    f"<span>{emoji} <b>{_html.escape(mmsi_s)}</b>"
                    f" · {_html.escape(label)}</span>"
                    f"<span style='font-size:10px;opacity:0.8;'>"
                    f"{_html.escape(ts)} · {detail}</span>"
                    f"</div>",
                    unsafe_allow_html=True,
                )

        # ── 2. Lịch sử vi phạm (50-75 tàu, collapsible) ─────────────────────
        history = alert_data.get("violation_history", [])
        if history:
            hist_label = f"📋 Lịch sử ({len(history)} cảnh báo)"
            with st.expander(hist_label, expanded=False):
                for row in history:
                    emoji, label, css_cls = _alert_type_parts(row.get("alert_type", "violation"))
                    ts     = fmt_alert_time(row.get("timestamp"))
                    mmsi_s = fmt_alert_mmsi(row.get("mmsi"))
                    st.markdown(
                        f"<div class='og-alert-item {css_cls}' style='padding:3px 6px;'>"
                        f"<span style='font-size:11px;'>{emoji} <b>{_html.escape(mmsi_s)}</b>"
                        f" <span style='opacity:0.75;'>{_html.escape(label)}</span></span>"
                        f"<span style='font-size:10px;opacity:0.7;'>{_html.escape(ts)}</span>"
                        f"</div>",
                        unsafe_allow_html=True,
                    )

        st.markdown(
            "<hr style='margin: 8px 0; border: none; border-top: 1px solid #eeeff1;'/>",
            unsafe_allow_html=True,
        )

        # ── 3. Theo dõi hành trình (zone events, giữ nguyên) ─────────────────
        st.markdown("**Theo dõi hành trình**")
        events = alert_data.get("zone_events", [])
        if not events:
            st.caption("Không có sự kiện hành trình")
        else:
            for row in events:
                evt  = row.get("event", "")
                acls = "og-alert-item-orange" if evt == "entered" else "og-alert-item-purple"
                ts   = fmt_alert_time(row.get("timestamp"))
                st.markdown(
                    f"<div class='og-alert-item {acls}'>"
                    f"<span><b>{_html.escape(fmt_alert_mmsi(row.get('mmsi')))}</b>"
                    f" · {_html.escape(str(row.get('detail', 'N/A')))}</span>"
                    f"<span style='font-size:10px; opacity:0.8;'>{_html.escape(ts)}</span>"
                    f"</div>",
                    unsafe_allow_html=True,
                )


def _render_live_filters() -> None:
    with st.expander("BỘ LỌC", expanded=False):
        st.radio(
            "Trạng thái tàu",
            ["Tất cả", "Đang hoạt động", "Đánh cá", "Vi phạm", "Ngoài vùng"],
            key="status_filter",
        )
        st.selectbox(
            "Khung thời gian",
            list(TIME_WINDOW_MINUTES.keys()),
            key="time_window",
        )
        if st.button("Làm mới", key="btn_refresh", width="stretch"):
            st.session_state["_cache_bust"] = st.session_state.get("_cache_bust", 0) + 1
            st.rerun()
        st.checkbox("Tự động làm mới", key="live_autorefresh")
        st.slider(
            "Tần suất (giây)",
            min_value=5,
            max_value=300,
            step=5,
            key="autorefresh_secs",
        )


# ── Tab Lịch sử ───────────────────────────────────────────────────────────────

def _render_historical_tab() -> None:
    meta = load_historical_metadata()
    if not meta["exists"] or not meta["min_date"] or not meta["max_date"]:
        st.caption("Không tìm thấy Data_AIS_VN_2024_Filtered.parquet")
        return

    min_d = date.fromisoformat(meta["min_date"])
    max_d = date.fromisoformat(meta["max_date"])

    if "hist_date_range" not in st.session_state:
        st.session_state["hist_date_range"] = (min_d, max_d)

    class_options = ["All"] + meta.get("vessel_classes", [])
    if st.session_state.get("hist_vessel_class") not in class_options:
        st.session_state["hist_vessel_class"] = "All"

    st.checkbox("Hiện ô AIS 2024", key="layer_historical")
    if not st.session_state.get("layer_historical"):
        return

    # Quarter preset
    _yr = max_d.year
    quarter_map: dict[str, tuple[date, date]] = {
        "Q1": (date(_yr, 1, 1),  date(_yr, 3, 31)),
        "Q2": (date(_yr, 4, 1),  date(_yr, 6, 30)),
        "Q3": (date(_yr, 7, 1),  date(_yr, 9, 30)),
        "Q4": (date(_yr, 10, 1), date(_yr, 12, 31)),
    }
    quarter_opts = ["Q1", "Q2", "Q3", "Q4", "Custom"]
    st.radio(
        "Quý",
        quarter_opts,
        index=quarter_opts.index(
            st.session_state.get("hist_quarter", "Custom")
            if st.session_state.get("hist_quarter") in quarter_opts
            else "Custom"
        ),
        key="hist_quarter",
        horizontal=True,
    )
    sel_q = st.session_state.get("hist_quarter", "Custom")
    if sel_q in quarter_map:
        q_s, q_e = quarter_map[sel_q]
        start_d = max(q_s, min_d)
        end_d   = min(q_e, max_d)
        st.caption(f"📅 {start_d} → {end_d}")
    else:
        st.date_input(
            "Khoảng ngày",
            min_value=min_d,
            max_value=max_d,
            key="hist_date_range",
        )
        start_d, end_d = coerce_date_range(
            st.session_state.get("hist_date_range"), min_d, max_d
        )

    st.session_state["hist_effective_start"] = start_d.isoformat()
    st.session_state["hist_effective_end"]   = end_d.isoformat()

    st.selectbox("Loại tàu", class_options, key="hist_vessel_class")
    st.checkbox("Chỉ hoạt động đánh bắt", key="hist_fishing_only")
    st.select_slider(
        "Số ô tối đa",
        options=[1000, 3000, 8000, 15000, 30000],
        key="hist_max_cells",
    )

    hist_summary = load_historical_summary(
        start_d.isoformat(),
        end_d.isoformat(),
        st.session_state.get("hist_vessel_class", "All"),
        bool(st.session_state.get("hist_fishing_only", True)),
    )
    col_a, col_b = st.columns(2)
    col_a.metric("Bản ghi AIS", f"{hist_summary['records']:,}")
    col_b.metric("Số tàu",      f"{hist_summary['vessels']:,}")
    col_c, col_d = st.columns(2)
    col_c.metric("Giờ đánh bắt", f"{hist_summary['fishing_hours']:,.0f}")
    col_d.metric("Tổng giờ",     f"{hist_summary['hours']:,.0f}")
    st.caption(
        f"Tập dữ liệu: {meta['rows']:,} bản ghi, "
        f"chứa {len(class_options) - 1} loại tàu."
    )


# ── Footer sections ───────────────────────────────────────────────────────────

def _render_map_layers(zone_hexes: list[dict]) -> None:
    with st.sidebar.expander("LỚP BẢN ĐỒ", expanded=False):
        st.checkbox("Chấm tàu cá",         key="layer_vessels")
        st.checkbox("Ngư trường H3",        key="layer_h3")
        st.checkbox("Ranh giới & Vùng cấm", key="layer_boundaries_and_zones")
        st.checkbox("Lộ trình & Cảnh báo",  key="layer_track_and_events")

        if st.session_state.get("layer_boundaries_and_zones") and config.RESTRICTED_ZONE_RECORDS:
            seen_zones: set[str] = set()
            for zrec in config.RESTRICTED_ZONE_RECORDS:
                zname = zrec["zone_name"]
                if zname in seen_zones:
                    continue
                seen_zones.add(zname)
                c = zrec["color"]
                hex_c = "#{:02x}{:02x}{:02x}".format(c[0], c[1], c[2])
                st.markdown(
                    f"<div style='font-size:11px;margin:1px 0;'>"
                    f"<span style='display:inline-block;width:10px;height:10px;"
                    f"background:{hex_c};border-radius:2px;margin-right:5px;"
                    f"vertical-align:middle;opacity:0.85;'></span>"
                    f"{zname.replace('_', ' ')}</div>",
                    unsafe_allow_html=True,
                )


def _render_advanced_config(
    vessels_all: list[dict],
    all_boundary_data: dict[str, list[dict]],
    zone_hexes: list[dict],
    db_status: dict,
) -> None:
    with st.sidebar.expander("Cấu hình nâng cao", expanded=False):
        st.radio(
            "Nguồn điểm",
            ["Live latest", "Live timeline", "AIS 2024 seed"],
            key="map_source",
            format_func=lambda s: config.MAP_SOURCE_LABEL_VI.get(s, s),
        )
        map_source = st.session_state.get("map_source", "Live latest")
        if st.session_state.get("map_source_last") != map_source:
            clear_map_source_cache()
            st.session_state["map_source_last"] = map_source

        if map_source == "Live latest":
            _render_live_latest_source(vessels_all)
        else:
            _render_timeline_source(map_source)

        # Tình trạng dữ liệu
        st.markdown(
            "<hr style='margin: 8px 0; border: none; border-top: 1px solid #eeeff1;'/>",
            unsafe_allow_html=True,
        )
        st.markdown("**Tình trạng dữ liệu**")
        _render_data_health(all_boundary_data, zone_hexes, db_status)


def _render_live_latest_source(vessels_all: list[dict]) -> None:
    live_total = queries.load_live_range_summary()
    st.caption("Vị trí mới nhất của mỗi tàu từ raw_vms")
    col_a, col_b = st.columns(2)
    col_a.metric("Điểm",         fmt_count(len(vessels_all)))
    col_b.metric("MMSI trực tiếp", fmt_count(live_total.get("vessels")))
    st.caption(
        f"Dòng thô: {fmt_count(live_total.get('records'))} · "
        f"Khoảng: {live_total.get('min_time') or 'N/A'} → "
        f"{live_total.get('max_time') or 'N/A'}"
    )
    if st.button("Tải nguồn bản đồ", key="btn_load_live_latest", width="stretch"):
        clear_map_source_cache()
        st.session_state["map_source_loaded"] = "Live latest"
        st.rerun()


def _render_timeline_source(map_source: str) -> None:
    ms_mmsi_raw = st.number_input(
        "Lọc MMSI (tùy chọn)",
        min_value=574_000_000,
        max_value=574_999_999,
        step=1,
        value=None,
        key="_map_source_mmsi_widget",
        placeholder="574000000",
    )
    st.select_slider(
        "Số điểm tối đa",
        options=[500, 1000, 3000, 8000, 15000],
        key="map_source_max_markers",
    )

    if map_source == "AIS 2024 seed":
        meta = load_historical_metadata()
        if meta["exists"] and meta["min_date"] and meta["max_date"]:
            min_d = date.fromisoformat(meta["min_date"])
            max_d = date.fromisoformat(meta["max_date"])
            if st.session_state.get("map_source_date_range") is None:
                st.session_state["map_source_date_range"] = (min_d, min_d)
            st.date_input(
                "Khoảng ngày",
                value=st.session_state.get("map_source_date_range"),
                min_value=min_d,
                max_value=max_d,
                key="map_source_date_range",
            )
        else:
            st.caption("Không tìm thấy AIS 2024 Parquet")
    else:
        st.selectbox(
            "Khoảng thời gian",
            list(TIME_WINDOW_MINUTES.keys()),
            key="map_source_ts_range",
        )

    if st.button("Tải nguồn bản đồ", key="btn_load_map_source", width="stretch"):
        _load_map_source(map_source, ms_mmsi_raw)

    _render_map_source_playback()


def _load_map_source(map_source: str, ms_mmsi_raw) -> None:
    ms_mmsi = int(ms_mmsi_raw) if ms_mmsi_raw is not None else None
    limit   = int(st.session_state.get("map_source_max_markers", 1000))

    if map_source == "AIS 2024 seed":
        meta = load_historical_metadata()
        if meta["exists"] and meta["min_date"] and meta["max_date"]:
            min_d   = date.fromisoformat(meta["min_date"])
            max_d   = date.fromisoformat(meta["max_date"])
            start_d, end_d = coerce_date_range(
                st.session_state.get("map_source_date_range"), min_d, max_d
            )
            df      = queries.load_seed_timeline_points(
                ms_mmsi, start_d.isoformat(), end_d.isoformat(), limit=limit
            )
            summary = queries.load_seed_range_summary(
                start_d.isoformat(), end_d.isoformat(), ms_mmsi
            )
        else:
            df      = None
            summary = {"ok": False, "error": "Không tìm thấy AIS 2024 Parquet"}
    else:
        mins     = TIME_WINDOW_MINUTES.get(
            st.session_state.get("map_source_ts_range", "Last 24 hours"), 1440
        )
        end_ts   = datetime.utcnow()
        start_ts = end_ts - timedelta(minutes=mins)
        start_s  = start_ts.isoformat(timespec="seconds")
        end_s    = end_ts.isoformat(timespec="seconds")
        df       = queries.load_timeline_points(ms_mmsi, start_s, end_s, limit=limit)
        summary  = queries.load_live_range_summary(start_s, end_s, ms_mmsi)

    st.session_state["map_source_data"]      = df if df is not None and not df.empty else None
    st.session_state["map_source_summary"]   = summary
    st.session_state["map_source_loaded"]    = map_source
    st.session_state["map_source_until_idx"] = None
    st.session_state["map_source_mmsi"]      = ms_mmsi

    if df is None or df.empty:
        st.toast("Không có bản ghi cho khoảng nguồn này", icon="⚠️")
    else:
        st.rerun()


def _render_map_source_playback() -> None:
    ms_data    = st.session_state.get("map_source_data")
    ms_summary = st.session_state.get("map_source_summary")

    if ms_summary:
        col_a, col_b = st.columns(2)
        col_a.metric("Dòng nguồn", fmt_count(ms_summary.get("records")))
        col_b.metric("MMSI nguồn", fmt_count(ms_summary.get("vessels")))
        if not ms_summary.get("ok", False) and ms_summary.get("error"):
            st.warning(str(ms_summary["error"]))

    if ms_data is not None and not ms_data.empty:
        ms_n = len(ms_data)
        st.caption(f"Đã tải {ms_n:,} điểm")
        idx_default = st.session_state.get("map_source_until_idx")
        if idx_default is None or idx_default >= ms_n:
            idx_default = ms_n - 1
        st.slider(
            "Hiển thị đến",
            min_value=0,
            max_value=ms_n - 1,
            value=idx_default,
            key="map_source_until_idx",
        )
        until_ts = str(ms_data.iloc[st.session_state["map_source_until_idx"]]["timestamp"])[:19]
        st.caption(f"Đến: {until_ts}")
        if st.button("Xóa nguồn bản đồ", key="btn_clear_map_source", width="stretch"):
            clear_map_source_cache()
            st.rerun()


def _render_data_health(
    all_boundary_data: dict[str, list[dict]],
    zone_hexes: list[dict],
    db_status: dict,
) -> None:
    import os
    warnings: list[str] = []

    if not config.RESTRICTED_ZONE_RECORDS:
        warnings.append(
            "Restricted-zone seed rỗng — overlay vùng cấm và phát hiện IUU "
            "có thể không hoạt động."
        )
    if not zone_hexes:
        warnings.append("Maritime zone H3 rỗng — overlay vùng biển không render.")
    missing_boundaries = [
        k for k in config.REQUIRED_BOUNDARY_KEYS
        if not all_boundary_data.get(k)
    ]
    if missing_boundaries:
        warnings.append("Thiếu boundary: " + ", ".join(missing_boundaries))
    if not os.path.exists(config.WATER_MASK_JSON):
        warnings.append(
            f"Water mask seed thiếu: {os.path.basename(config.WATER_MASK_JSON)}"
        )
    stale_minutes = live_staleness_minutes(db_status)
    if stale_minutes is not None and stale_minutes > 5:
        warnings.append(
            f"Dữ liệu live đã cũ {stale_minutes:,} phút so với thời gian hệ thống."
        )

    if warnings:
        for w in warnings:
            st.warning(w, icon="⚠️")
    else:
        st.caption("Tất cả seed/geo files đều có sẵn")
