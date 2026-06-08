"""Session-state initialisation and shared dashboard constants."""

from datetime import date

import streamlit as st

# ── Hằng số map ───────────────────────────────────────────────────────────────
MAP_SOURCE_LIVE_LATEST = "Live latest"
MAP_MIN_ZOOM = 5.1
MAP_MAX_ZOOM = 14
DEFAULT_REGION_KEY = "Việt Nam (toàn cảnh)"

# ── Vùng định sẵn (tên → viewport) ───────────────────────────────────────────
REGIONS: dict[str, dict] = {
    DEFAULT_REGION_KEY: {
        "lat": 15.9, "lon": 107.9, "zoom": MAP_MIN_ZOOM,
        "desc": "Toàn cảnh Việt Nam và vùng biển kề cận",
    },
    "Biển Đông Việt Nam": {
        "lat": 13.8, "lon": 110.2, "zoom": 5.6,
        "desc": "Vùng biển Việt Nam trên Biển Đông",
    },
    "Đồng bằng sông Hồng": {
        "lat": 20.8, "lon": 107.0, "zoom": 8,
        "desc": "Hải Phòng · Quảng Ninh · Thái Bình · Nam Định · Ninh Bình",
    },
    "Trung du & Miền núi phía Bắc": {
        "lat": 20.95, "lon": 107.3, "zoom": 9,
        "desc": "Quảng Ninh — tỉnh duy nhất giáp biển (Vịnh Hạ Long)",
    },
    "Bắc Trung Bộ & Duyên hải miền Trung": {
        "lat": 15.5, "lon": 108.5, "zoom": 6,
        "desc": "Thanh Hóa → Bình Thuận",
    },
    "Đông Nam Bộ": {
        "lat": 10.4, "lon": 107.2, "zoom": 8,
        "desc": "Bà Rịa – Vũng Tàu · TP.HCM (huyện Cần Giờ)",
    },
    "Đồng bằng sông Cửu Long": {
        "lat":  9.2, "lon": 105.3, "zoom": 8,
        "desc": "Tiền Giang · Bến Tre · Trà Vinh · Sóc Trăng · Bạc Liêu · Cà Mau · Kiên Giang",
    },
}

# ── Khung thời gian ───────────────────────────────────────────────────────────
TIME_WINDOW_MINUTES: dict[str, int] = {
    "5 phút gần đây":   5,
    "30 phút gần đây":  30,
    "1 giờ gần đây":    60,
    "24 giờ gần đây":   1440,
}

# ── Bộ lọc trạng thái tàu ────────────────────────────────────────────────────
STATUS_FILTER_MAP: dict[str, list[str]] = {
    "Tất cả":         [],
    "Đang hoạt động": ["Underway", "Fishing"],  # đang chạy / đánh bắt bình thường
    "Cảnh báo":       ["Outside Zone"],          # ra ngoài vùng EEZ — hành vi đáng ngờ
    "Vi phạm":        ["IUU Suspect"],           # đánh bắt trong vùng cấm — xác nhận IUU
}


def init_session_state() -> None:
    """Khởi tạo tất cả session-state keys một lần duy nhất mỗi phiên browser."""
    defaults: dict = {
        "time_window":      "1 giờ gần đây",
        "status_filter":    "Tất cả",
        "search_mmsi":      None,
        "selected_mmsi":    None,
        "layer_vessels":    True,
        "layer_h3":         False,
        "layer_track":      False,
        "layer_boundaries_and_zones": True,
        "layer_track_and_events":    True,
        "lock_view_state":           False,
        "layer_historical": False,
        "hist_vessel_class":    "All",
        "hist_fishing_only":    True,
        "hist_max_cells":       1000,
        "hist_quarter":         "Custom",
        "hist_effective_start": None,
        "hist_effective_end":   None,
        "track_data":       None,
        # auto-refresh interval (luôn bật, chỉ lưu interval)
        "autorefresh_secs": 120,
        # map source markers
        "map_source":             MAP_SOURCE_LIVE_LATEST,
        "map_source_last":        MAP_SOURCE_LIVE_LATEST,
        "map_source_data":        None,
        "map_source_loaded":      MAP_SOURCE_LIVE_LATEST,
        "map_source_summary":     None,
        "map_source_until_idx":   None,
        "map_source_mmsi":        None,
        "map_source_ts_range":    "Last 24 hours",
        "map_source_date_range":  None,
        "map_source_max_markers": 1000,
        # region navigation
        "selected_region":      DEFAULT_REGION_KEY,
        "selected_region_last": DEFAULT_REGION_KEY,
        # internal / map state
        "view_override":    None,
        "_vs":              None,
        "_request_track":   False,
        "_request_clear_selection": False,
        "_request_disable_track":   False,
        "_cache_bust":      0,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value

    # Migrate: status_filter cũ ("Đánh cá", "Vi phạm", "Ngoài vùng") → "Tất cả"
    _valid_filters = frozenset(STATUS_FILTER_MAP.keys())
    if st.session_state.get("status_filter") not in _valid_filters:
        st.session_state["status_filter"] = "Tất cả"

    # Migrate tên key cũ từ phiên browser trước
    if "sel_mmsi" in st.session_state:
        st.session_state.setdefault("selected_mmsi", st.session_state.pop("sel_mmsi"))
    for _obsolete in (
        "quick_filter", "mmsi_text", "map_region",
        "timeline_source", "timeline_mmsi", "timeline_date", "timeline_ts_range",
        "timeline_data", "timeline_loaded_source", "timeline_until_idx",
        "layer_boundaries", "layer_restricted", "layer_zone_events",
        "_refresh_migrated_v2", "live_autorefresh",  # auto-refresh luôn bật, không cần nữa
    ):
        st.session_state.pop(_obsolete, None)
