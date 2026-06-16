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
    page_title="Lịch sử & Ngư trường — Ocean Guard",
    layout="wide",
)

# Share the main dashboard's theming (this page is a separate Streamlit entry
# point, so styles.css must be injected here too).
load_css("styles.css")

st.title("📊 Ngư trường lịch sử — AIS 2024")

meta = load_historical_metadata()
if not meta["exists"] or not meta["min_date"] or not meta["max_date"]:
    st.error("Không tìm thấy file Data_AIS_VN_2024_Filtered.parquet")
    st.stop()

min_d = date.fromisoformat(meta["min_date"])
max_d = date.fromisoformat(meta["max_date"])

with st.sidebar:
    st.header("Bộ lọc")
    _yr = max_d.year
    quarter_map: dict[str, tuple[date, date]] = {
        "Q1": (date(_yr, 1, 1), date(_yr, 3, 31)),
        "Q2": (date(_yr, 4, 1), date(_yr, 6, 30)),
        "Q3": (date(_yr, 7, 1), date(_yr, 9, 30)),
        "Q4": (date(_yr, 10, 1), date(_yr, 12, 31)),
    }
    quarter_opts = ["Q1", "Q2", "Q3", "Q4", "Custom"]
    sel_q = st.radio("Quý", quarter_opts, index=3, horizontal=True)

    if sel_q in quarter_map:
        q_s, q_e = quarter_map[sel_q]
        start_d = max(q_s, min_d)
        end_d = min(q_e, max_d)
        st.caption(f"Thời gian: {start_d} → {end_d}")
    else:
        raw_range = st.date_input(
            "Khoảng ngày",
            value=(min_d, max_d),
            min_value=min_d,
            max_value=max_d,
        )
        start_d, end_d = coerce_date_range(raw_range, min_d, max_d)

    class_options = ["All"] + meta.get("vessel_classes", [])
    sel_class = st.selectbox(
        "Loại tàu",
        class_options,
        format_func=lambda s: config.VESSEL_CLASS_LABEL_VI.get(
            s, s.replace("_", " ").title()
        ),
    )
    fishing_only = st.checkbox("Chỉ hoạt động đánh bắt", value=True)

summary = load_historical_summary(
    start_d.isoformat(), end_d.isoformat(), sel_class, fishing_only
)
col1, col2, col3, col4 = st.columns(4)
col1.metric("Bản ghi AIS", f"{summary['records']:,}")
col2.metric("Số tàu", f"{summary['vessels']:,}")
col3.metric("Giờ đánh bắt", f"{summary['fishing_hours']:,.0f}")
col4.metric("Tổng giờ", f"{summary['hours']:,.0f}")
st.caption(
    f"Tập dữ liệu: {meta['rows']:,} bản ghi · {len(class_options) - 1} loại tàu · "
    f"Phạm vi: {meta['min_date']} → {meta['max_date']}"
)

st.subheader("Top tàu đánh bắt nhiều nhất")
top_vessels = load_historical_top_vessels(
    start_d.isoformat(), end_d.isoformat(), sel_class, fishing_only
)
if top_vessels:
    df_top = pd.DataFrame(top_vessels)
    df_top["vessel_reg"] = df_top["mmsi"].apply(lambda m: mmsi_to_vessel_reg(int(m)))
    df_top["vessel_class"] = df_top.get(
        "vessel_class", pd.Series(["unknown"] * len(df_top))
    ).fillna("unknown")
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
    st.dataframe(df_display, width="stretch", hide_index=True)

    st.bar_chart(
        df_top.head(10).set_index("vessel_reg")["fishing_hours"],
        x_label="Tàu",
        y_label="Giờ đánh bắt",
    )
else:
    st.info("Không có dữ liệu trong khoảng thời gian đã chọn.")
