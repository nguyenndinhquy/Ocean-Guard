"""Session-state initialisation and shared dashboard constants."""

from datetime import date

import streamlit as st

# ── Hằng số map ───────────────────────────────────────────────────────────────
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
    "Vịnh Hạ Long — Quảng Ninh": {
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
    "Tất cả":          [],
    "Đang hoạt động":  ["Underway", "Fishing"],
    "Ngoài vùng EEZ":  ["Outside Zone"],
    "Vi phạm IUU":     ["IUU Suspect"],
}


def init_session_state() -> None:
    """Khởi tạo tất cả session-state keys một lần duy nhất mỗi phiên browser."""
    defaults: dict = {
        # ── Bộ lọc & khung thời gian ──────────────────────────────────────
        "time_window":   "1 giờ gần đây",
        "status_filter": "Tất cả",
        # ── Lớp bản đồ ────────────────────────────────────────────────────
        "layer_boundaries_and_zones": True,
        "layer_zone_alerts":          True,   # chấm vào/ra vùng (tách khỏi lộ trình)
        # ── Region navigation ─────────────────────────────────────────────
        "selected_region":      DEFAULT_REGION_KEY,
        "selected_region_last": DEFAULT_REGION_KEY,
        # ── Map / internal state ──────────────────────────────────────────
        "_vs":          None,
        "_cache_bust":  0,
        # ── Fragment-local state (map_section) ────────────────────────────
        "layer_track_fragment":   False,
        "track_data_fragment":    None,
        "track_mmsi_fragment":    None,   # MMSI of vessel being tracked (survives live-window drop)
        "track_fit_pending":      False,  # one-shot fit viewport when track opens
        "view_override_fragment": None,
        # ── Modal ─────────────────────────────────────────────────────────
        "modal_open_mmsi":       None,
        "modal_sel_mmsi":        None,
        "modal_sel_mmsi_init":   None,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value

    # Migrate: status_filter cũ → "Tất cả"
    _valid_filters = frozenset(STATUS_FILTER_MAP.keys())
    if st.session_state.get("status_filter") not in _valid_filters:
        st.session_state["status_filter"] = "Tất cả"

    # Dọn keys cũ khỏi phiên browser đang mở
    for _obsolete in (
        # timeline feature (đã gỡ)
        "quick_filter", "mmsi_text", "map_region",
        "timeline_source", "timeline_mmsi", "timeline_date", "timeline_ts_range",
        "timeline_data", "timeline_loaded_source", "timeline_until_idx",
        "map_source", "map_source_last", "map_source_data",
        "map_source_loaded", "map_source_summary", "map_source_until_idx",
        "map_source_mmsi", "map_source_ts_range", "map_source_date_range",
        "map_source_max_markers",
        "layer_boundaries", "layer_restricted", "layer_zone_events",
        "_refresh_migrated_v2", "live_autorefresh",
        "_request_track", "_request_clear_selection", "_request_disable_track",
        # keys đã đổi tên / gỡ bỏ (plan-01/02/04)
        "layer_historical", "layer_track_and_events", "autorefresh_secs",
        "layer_vessels", "layer_track", "track_data", "view_override",
        "search_mmsi", "selected_mmsi",
        # H3 density layer đã gỡ khỏi live map
        "layer_h3",
        # vessel-search selectbox cũ → đổi sang text filter
        "_vessel_search_widget",
        "hist_vessel_class", "hist_fishing_only", "hist_max_cells",
        "hist_quarter", "hist_effective_start", "hist_effective_end",
        "sel_mmsi",
    ):
        st.session_state.pop(_obsolete, None)
