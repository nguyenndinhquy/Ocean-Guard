"""Trang phân tích ngư trường lịch sử — AIS 2024."""

from __future__ import annotations

import html as _html
import os
import sys
from datetime import date

import pandas as pd
import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import config
from data_loaders import (
    load_css,
    load_historical_metadata,
    load_historical_summary,
    load_historical_top_vessels,
)
from formatters import coerce_date_range, mmsi_to_vessel_reg


st.set_page_config(
    page_title="Lịch sử ngư trường — Ocean Guard",
    layout="wide",
)

load_css("styles.css")

meta = load_historical_metadata()
if not meta["exists"] or not meta["min_date"] or not meta["max_date"]:
    st.error("Không tìm thấy file Data_AIS_VN_2024_Filtered.parquet")
    st.stop()

min_d = date.fromisoformat(meta["min_date"])
max_d = date.fromisoformat(meta["max_date"])


def _class_label(value: str) -> str:
    return config.VESSEL_CLASS_LABEL_VI.get(
        value, value.replace("_", " ").title()
    )


# ── Sidebar: bộ lọc (cùng pattern expander như trang live) ───────────────────

with st.sidebar:
    with st.expander("Bộ lọc", expanded=True):
        _yr = max_d.year
        quarter_map: dict[str, tuple[date, date]] = {
            "Q1": (date(_yr, 1, 1), date(_yr, 3, 31)),
            "Q2": (date(_yr, 4, 1), date(_yr, 6, 30)),
            "Q3": (date(_yr, 7, 1), date(_yr, 9, 30)),
            "Q4": (date(_yr, 10, 1), date(_yr, 12, 31)),
        }
        quarter_opts = ["Q1", "Q2", "Q3", "Q4", "Tùy chọn"]
        sel_q = st.radio(
            "Khung thời gian",
            quarter_opts,
            index=3,
            horizontal=True,
            key="hist_quarter_radio",
        )

        if sel_q in quarter_map:
            q_s, q_e = quarter_map[sel_q]
            start_d = max(q_s, min_d)
            end_d = min(q_e, max_d)
        else:
            raw_range = st.date_input(
                "Khoảng ngày",
                value=(min_d, max_d),
                min_value=min_d,
                max_value=max_d,
                key="hist_date_range",
            )
            start_d, end_d = coerce_date_range(raw_range, min_d, max_d)

        class_options = ["All"] + meta.get("vessel_classes", [])
        sel_class = st.selectbox(
            "Loại tàu",
            class_options,
            format_func=_class_label,
            key="hist_vessel_class",
        )
        fishing_only = st.checkbox(
            "Chỉ hoạt động đánh bắt",
            value=True,
            key="hist_fishing_only",
        )

    st.markdown(
        f"<div class='og-hist-filter-note'>"
        f"Đang xem: <b>{_html.escape(start_d.isoformat())}</b> → "
        f"<b>{_html.escape(end_d.isoformat())}</b>"
        f"</div>",
        unsafe_allow_html=True,
    )

# ── Main content ──────────────────────────────────────────────────────────────

summary = load_historical_summary(
    start_d.isoformat(), end_d.isoformat(), sel_class, fishing_only
)
top_vessels = load_historical_top_vessels(
    start_d.isoformat(), end_d.isoformat(), sel_class, fishing_only
)

with st.container(key="hist_page"):
    st.markdown(
        "<div class='og-hist-header'>"
        "<h1>Lịch sử ngư trường</h1>"
        "<p class='og-hist-subtitle'>Phân tích AIS Việt Nam 2024 — cường độ khai thác theo tàu</p>"
        "</div>",
        unsafe_allow_html=True,
    )

    with st.container(key="hist_metrics"):
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Bản ghi AIS", f"{summary['records']:,}")
        m2.metric("Số tàu", f"{summary['vessels']:,}")
        m3.metric("Giờ đánh bắt", f"{summary['fishing_hours']:,.0f}")
        m4.metric("Tổng giờ", f"{summary['hours']:,.0f}")

    st.markdown(
        "<div class='og-hist-meta'>"
        f"Tập dữ liệu: {meta['rows']:,} bản ghi · "
        f"{len(class_options) - 1} loại tàu · "
        f"Phạm vi gốc: {_html.escape(meta['min_date'])} → {_html.escape(meta['max_date'])}"
        "</div>",
        unsafe_allow_html=True,
    )

    st.markdown(
        "<div class='og-hist-section-title'>Top tàu đánh bắt nhiều nhất</div>",
        unsafe_allow_html=True,
    )

    if not top_vessels:
        st.markdown(
            "<div class='og-hist-empty'>"
            "Không có dữ liệu trong khoảng thời gian đã chọn."
            "</div>",
            unsafe_allow_html=True,
        )
    else:
        df_top = pd.DataFrame(top_vessels)
        df_top["vessel_reg"] = df_top["mmsi"].apply(
            lambda m: mmsi_to_vessel_reg(int(m))
        )
        df_top["vessel_class"] = df_top.get(
            "vessel_class", pd.Series(["unknown"] * len(df_top))
        ).fillna("unknown")
        df_top["vessel_class"] = df_top["vessel_class"].map(_class_label)

        df_display = df_top[
            ["vessel_reg", "vessel_class", "fishing_hours", "hours", "active_days"]
        ].rename(
            columns={
                "vessel_reg": "Biển số",
                "vessel_class": "Loại tàu",
                "fishing_hours": "Giờ đánh bắt",
                "hours": "Tổng giờ",
                "active_days": "Ngày hoạt động",
            }
        )

        with st.container(key="hist_table"):
            st.dataframe(df_display, width="stretch", hide_index=True)

        st.markdown(
            "<div class='og-hist-section-title og-hist-section-title-secondary'>"
            "Biểu đồ — 10 tàu hàng đầu (giờ đánh bắt)"
            "</div>",
            unsafe_allow_html=True,
        )
        with st.container(key="hist_chart"):
            st.bar_chart(
                df_top.head(10).set_index("vessel_reg")["fishing_hours"],
                x_label="Biển số",
                y_label="Giờ đánh bắt",
            )