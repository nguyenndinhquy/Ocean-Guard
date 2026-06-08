"""Streamlit-cached data loading functions.

Mỗi hàm wrap một truy vấn DB hoặc tải file nặng và cache kết quả.
main.py và sidebar.py import từ đây để tránh kết nối DB lặp.
"""

from __future__ import annotations

import os

import duckdb
import streamlit as st

import config
import queries
from geo_layers import build_geo_boundary_layers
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


@st.cache_data(ttl=5, show_spinner=False)
def load_recent_alerts(_bust: int = 0) -> list[dict]:
    """Vi phạm vừa phát hiện — tối đa 5 distinct MMSI trong 3 phút gần nhất."""
    df = queries.load_recent_alerts(limit=5)
    return df.to_dict("records") if not df.empty else []


@st.cache_data(ttl=30, show_spinner=False)
def load_violation_history(_bust: int = 0) -> list[dict]:
    """Lịch sử vi phạm — tối đa 75 distinct MMSI, cache 30 giây."""
    df = queries.load_violation_history(limit=75)
    return df.to_dict("records") if not df.empty else []


@st.cache_data(ttl=5, show_spinner=False)
def load_fleet_summary(_bust: int = 0) -> dict:
    """Fleet-level aggregate counts from raw_vms.

    Returns zeros on DB error or missing table.
    """
    _empty = {"total_vessels": 0, "active_5min": 0, "violations_today": 0}
    if not os.path.exists(config.DB_PATH):
        return _empty
    try:
        conn = duckdb.connect(str(config.DB_PATH), read_only=True)
        try:
            row = conn.execute("""
                WITH anchor AS (SELECT MAX(timestamp) AS max_ts FROM raw_vms)
                SELECT
                    COUNT(DISTINCT mmsi) AS total_vessels,
                    COUNT(DISTINCT mmsi) FILTER (
                        WHERE timestamp >=
                            (SELECT max_ts FROM anchor) - INTERVAL '5 minutes'
                    ) AS active_5min,
                    COUNT(*) FILTER (
                        WHERE is_violation = TRUE
                          AND CAST(timestamp AS DATE) =
                              CAST((SELECT max_ts FROM anchor) AS DATE)
                    ) AS violations_today
                FROM raw_vms
            """).fetchone()
        finally:
            conn.close()
        if row is None:
            return _empty
        return {
            "total_vessels": int(row[0] or 0),
            "active_5min": int(row[1] or 0),
            "violations_today": int(row[2] or 0),
        }
    except Exception:
        return _empty
