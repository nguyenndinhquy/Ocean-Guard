"""status.py — Phân loại trạng thái tàu (không phụ thuộc UI / DB / PyDeck)."""

import math
from typing import Any, Mapping

import config


def _safe_float(value: Any, default: float = 0.0) -> float:
    """Ép kiểu float an toàn — None/NaN/chuỗi rỗng/không parse được → default."""
    if value is None:
        return default
    try:
        f = float(value)
    except (TypeError, ValueError):
        return default
    return default if math.isnan(f) else f


def status_label(status: str) -> str:
    """Nhãn hiển thị tiếng Việt cho status key (giữ key tiếng Anh nếu thiếu)."""
    return config.STATUS_LABEL_VI.get(status, status)


def resolve_status(row: Mapping[str, Any]) -> str:
    """Phân loại theo config.STATUS_PRIORITY: Outside Zone > IUU Suspect > Fishing > Anchored > Underway."""
    if row.get("is_outside_zone"):
        return "Outside Zone"
    if row.get("is_violation"):
        return "IUU Suspect"
    if row.get("is_fishing") or row.get("nav_status") == 7:
        return "Fishing"
    if row.get("nav_status") in (1, 5):
        return "Anchored"
    if _safe_float(row.get("speed")) < config.ANCHOR_SPEED_THRESHOLD_KN:
        return "Anchored"
    return config.STATUS_FALLBACK
