# =============================================================================
# layers.py — Xây dựng các pydeck Layer cho bản đồ
#
# Nhiệm vụ:
#   Chứa tất cả hàm build pydeck Layer.
#   main.py chỉ gọi các hàm này và ghép vào Deck — không tạo Layer trực tiếp.
#
#   Các layer hiện có:
#     build_vessel_layer()    — ScatterplotLayer: chấm tàu (tất cả)
#     build_selected_ring()   — ScatterplotLayer: vòng tròn tàu được chọn
#     build_eez_layer()       — PathLayer: đường biên EEZ 200nm
#     build_heading_layer()   — LineLayer: mũi tên hướng đi
#     build_h3_density_layer()— H3HexagonLayer: mật độ đánh cá theo H3
#
# Code hiện tại: main.py lines 237–341 (chuyển sang đây)
# =============================================================================

import math

import pandas as pd
import pydeck as pdk

import config


def _arrow_end(lat: float, lon: float, heading: int) -> list[float]:
    """
    Tính toạ độ đầu mũi tên dựa trên heading.
    Trả về [lon, lat] gốc nếu heading = 511 (không xác định).

    Code hiện tại: main.py lines 119–126 (chuyển sang đây)
    """
    # TODO: Chuyển hàm _arrow_end() từ main.py sang đây
    raise NotImplementedError


def build_vessel_layer(vessels: list[dict]) -> pdk.Layer:
    """
    ScatterplotLayer hiển thị tất cả tàu dưới dạng chấm tròn.
    Màu sắc theo trạng thái (config.STATUS_COLOR).

    Code hiện tại: main.py lines 241–256 (chuyển sang đây)
    """
    # TODO: Chuyển layer "vessels" từ main.py sang đây
    raise NotImplementedError


def build_selected_ring(sel_vessel: dict) -> pdk.Layer:
    """
    ScatterplotLayer vẽ vòng tròn trắng quanh tàu đang được chọn.

    Code hiện tại: main.py lines 258–273 (chuyển sang đây)
    """
    # TODO: Chuyển layer "vessel_ring" từ main.py sang đây
    raise NotImplementedError


def build_eez_layer(eez_paths: list[dict]) -> pdk.Layer:
    """
    PathLayer vẽ đường biên EEZ 200nm màu vàng.

    Code hiện tại: main.py lines 275–289 (chuyển sang đây)
    """
    # TODO: Chuyển layer "eez" từ main.py sang đây
    raise NotImplementedError


def build_heading_layer(arrow_data: list[dict]) -> pdk.Layer:
    """
    LineLayer vẽ mũi tên hướng đi của từng tàu.

    Code hiện tại: main.py lines 291–303 (chuyển sang đây)
    """
    # TODO: Chuyển layer "headings" từ main.py sang đây
    raise NotImplementedError


def build_h3_density_layer(df_raw: pd.DataFrame) -> pdk.Layer | None:
    """
    H3HexagonLayer hiển thị mật độ đánh cá theo ô lưới H3 resolution 9.
    Trả về None nếu không có dữ liệu fishing.

    Code hiện tại: main.py lines 305–341 (chuyển sang đây)
    """
    # TODO: Chuyển block H3 density từ main.py sang đây
    raise NotImplementedError


def prepare_vessel_data(df_raw: pd.DataFrame) -> tuple[list[dict], list[dict]]:
    """
    Chuyển đổi DataFrame sang 2 list cần cho layer:
      - vessels:    dữ liệu cho ScatterplotLayer
      - arrow_data: dữ liệu cho LineLayer (src/dst mũi tên)

    Code hiện tại: main.py lines 133–161 (chuyển sang đây)
    """
    # TODO: Chuyển block chuẩn bị vessels + arrow_data từ main.py sang đây
    raise NotImplementedError
