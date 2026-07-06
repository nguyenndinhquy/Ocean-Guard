"""Streamlit-cached data loading functions.

Mỗi hàm wrap một truy vấn DB hoặc tải file nặng và cache kết quả.
main.py và sidebar.py import từ đây để tránh kết nối DB lặp.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

import streamlit as st

import config
import queries
from geo_layers import build_geo_boundary_layers

if TYPE_CHECKING:
    import pandas as pd



# ── CSS ───────────────────────────────────────────────────────────────────────

def load_css(filename: str) -> None:
    css_path = os.path.join(os.path.dirname(__file__), filename)
    try:
        with open(css_path, encoding="utf-8") as f:
            st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)
    except FileNotFoundError:
        pass


# ── Geo / seed data (bộ nhớ cache vĩnh viễn — chỉ load khi khởi động) ────────

@st.cache_data(show_spinner=False)
def load_all_boundary_layers() -> dict[str, list[dict]]:
    return build_geo_boundary_layers()




# ── Dữ liệu lịch sử AIS 2024 ─────────────────────────────────────────────────

@st.cache_data(show_spinner=False)
def load_historical_metadata(cache_v: str = "ais-2024-v1") -> dict:
    return queries.load_historical_metadata()


@st.cache_data(show_spinner=False)
def load_historical_summary(
    start_date: str,
    end_date: str,
    vessel_class: str,
    fishing_only: bool,
) -> dict:
    return queries.load_historical_summary(start_date, end_date, vessel_class, fishing_only)


@st.cache_data(show_spinner=False)
def load_historical_top_vessels(
    start_date: str,
    end_date: str,
    vessel_class: str,
    fishing_only: bool,
) -> list[dict]:
    df = queries.load_historical_top_vessels(start_date, end_date, vessel_class, fishing_only)
    return df.to_dict("records") if not df.empty else []


# ── Dữ liệu live (TTL 5 giây — absorb reruns nhanh) ──────────────────────────

@st.cache_data(ttl=5, show_spinner=False)
def load_live_bundle(time_window_minutes: int, _bust: int = 0) -> dict:
    """Vessels + fleet summary + DB status — single connection, single anchor.

    _bust tăng khi user bấm "Làm mới" để evict cache.
    """
    return queries.load_live_dashboard_bundle(time_window_minutes)


@st.cache_data(ttl=5, show_spinner=False)
def load_live_zone_events(_bust: int = 0) -> list[dict]:
    df = queries.load_live_zone_events(limit=20, minutes=60)
    return df.to_dict("records") if not df.empty else []


@st.cache_data(ttl=5, show_spinner=False)
def load_recent_alerts(_bust: int = 0) -> list[dict]:
    """Vi phạm vừa phát hiện — tối đa 8 distinct MMSI trong 3 phút gần nhất."""
    df = queries.load_recent_alerts(limit=8)
    return df.to_dict("records") if not df.empty else []


@st.cache_data(ttl=30, show_spinner=False)
def load_violation_history(_bust: int = 0) -> list[dict]:
    """Lịch sử vi phạm — tối đa 75 distinct MMSI, cache 30 giây."""
    df = queries.load_violation_history(limit=75)
    return df.to_dict("records") if not df.empty else []


@st.cache_data(ttl=60, show_spinner=False)
def load_vessels_prepared(
    window_end: str | None,
    time_window_minutes: int,
    _bust: int,
    _df_raw,
) -> tuple[list[dict], list[dict]]:
    """Cache vessel + arrow data theo anchor window_end.

    _df_raw có prefix '_' → st.cache_data không hash DataFrame.
    Khi sim dừng: window_end không đổi → cache hit, 0 chi phí rebuild.
    Khi sim chạy: window_end đổi mỗi batch → rebuild đúng lúc cần.
    """
    import layers as _layers  # local import tránh circular
    if _df_raw is None or _df_raw.empty:
        return [], []
    return _layers.prepare_vessel_data(_df_raw)


@st.cache_data(ttl=30, show_spinner=False)
def load_vessel_trip(mmsi: int, _bust: int = 0) -> dict:
    """Cached trip summary for one vessel."""
    return queries.load_vessel_trip(int(mmsi))


@st.cache_data(ttl=30, show_spinner=False)
def load_vessel_violation_events(mmsi: int, limit: int = 20, _bust: int = 0) -> list[dict]:
    """Cached violation/outside-zone events for one vessel."""
    df = queries.load_vessel_violations(int(mmsi), limit=limit)
    return df.to_dict("records") if not df.empty else []


@st.cache_data(ttl=30, show_spinner=False)
def load_vessel_trail(mmsi: int, limit: int = 300, _bust: int = 0) -> pd.DataFrame:
    """Cached AIS trail (recent track points) for one vessel."""
    return queries.load_vessel_trail(int(mmsi), limit=limit)
