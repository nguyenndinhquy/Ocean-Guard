"""Streamlit-cached data loading functions.

Mỗi hàm wrap một truy vấn DB hoặc tải file nặng và cache kết quả.
main.py và sidebar.py import từ đây để tránh kết nối DB lặp.
"""

from __future__ import annotations

import os

import streamlit as st

import config
import queries
from geo_layers import build_geo_boundary_layers, build_fao_zone_paths
from zones import build_zone_hex_df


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


@st.cache_data(show_spinner=False)
def load_maritime_zone_hexes(cache_v: str = "unclos-v2-sea-only") -> list[dict]:
    """Vùng biển UNCLOS phân loại theo H3 hex. cache_v force re-compute khi zones.py đổi."""
    df = build_zone_hex_df()
    required = {"hex_id", "zone_name", "zone_type", "color"}
    if df is None or df.empty or not required.issubset(df.columns):
        return []
    return df[["hex_id", "zone_name", "zone_type", "color"]].to_dict("records")


@st.cache_data(show_spinner=False)
def load_fao_zone_paths(cache_v: str = "fao-71-v1") -> list[dict]:
    """Đường biên FAO Zone 71. Trả [] nếu thiếu shapefile."""
    return build_fao_zone_paths([71])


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
def load_historical_activity(
    start_date: str,
    end_date: str,
    vessel_class: str,
    fishing_only: bool,
    max_cells: int,
) -> list[dict]:
    df = queries.load_historical_activity(start_date, end_date, vessel_class, fishing_only, max_cells)
    return df.to_dict("records") if not df.empty else []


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
def load_active_violations(_bust: int = 0) -> list[dict]:
    df = queries.load_active_violations()
    return df.to_dict("records") if not df.empty else []


@st.cache_data(ttl=5, show_spinner=False)
def load_outside_zone_vessels(_bust: int = 0) -> list[dict]:
    df = queries.load_outside_zone_vessels()
    return df.to_dict("records") if not df.empty else []


@st.cache_data(ttl=5, show_spinner=False)
def load_live_zone_events(_bust: int = 0) -> list[dict]:
    df = queries.load_live_zone_events(limit=20, minutes=60)
    return df.to_dict("records") if not df.empty else []
