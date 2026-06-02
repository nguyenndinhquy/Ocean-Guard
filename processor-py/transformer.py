# =============================================================================
# transformer.py — Tầng Transform của pipeline ELT
# =============================================================================

from datetime import datetime, timezone, timedelta
from typing import Any

import h3
import polars as pl

import config


def _parse_ts(ts: Any) -> datetime | None:
    """Parse AIS timestamp ('...Z' từ simulator hoặc '...' từ seed) → datetime."""
    if not isinstance(ts, str):
        return None
    for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(ts, fmt)
        except ValueError:
            continue
    return None


class VmsTransformer:
    """Validate và transform một batch VMS records thành Polars DataFrame."""

    def __init__(self, restricted_zones: set[str], water_cells: set[str]) -> None:
        # {mmsi: {"last_ts": datetime, "trip_id": str}}
        self._vessel_state: dict[int, dict[str, Any]] = {}
        self._restricted_zones = restricted_zones
        self._water_cells = water_cells

    # ── Public API ────────────────────────────────────────────────────────────

    def process(self, records: list[dict]) -> pl.DataFrame | None:
        """Position reports (Type 1 / Type 18) → validated, H3-tagged DataFrame."""
        df = self._validate(records)
        if df is None or df.is_empty():
            return None
        df = self._compute_h3(df)
        df = self._check_violation(df)
        df = self._check_outside_zone(df)
        df = self._assign_trip_id(df)
        return df

    def process_static(self, records: list[dict]) -> list[dict] | None:
        """
        Static reports (Type 5 / Type 24) → merge-ready dicts cho vessel_static.

        Type 5      → full profile (imo, call_sign, vessel_name, ship_type, ...)
        Type 24 p0  → vessel_name
        Type 24 p1  → ship_type, call_sign
        Field thiếu = None; storage dùng COALESCE để merge từng phần.
        """
        out: list[dict] = []
        for r in records:
            mt = r.get("msg_type")
            if mt not in (5, 24):
                continue
            mmsi = r.get("mmsi")
            ts = _parse_ts(r.get("timestamp"))
            if mmsi is None or ts is None:
                continue

            rec: dict[str, Any] = {
                "mmsi":             int(mmsi),
                "last_static_time": ts,
                "vessel_name":      None,
                "call_sign":        None,
                "ship_type":        None,
                "imo":              None,
                "destination":      None,
                "draught":          None,
                "source_msg_type":  int(mt),
            }
            if mt == 5:
                rec["vessel_name"] = r.get("vessel_name")
                rec["call_sign"]   = r.get("call_sign")
                rec["ship_type"]   = r.get("ship_type")
                rec["imo"]         = r.get("imo")
                rec["destination"] = r.get("destination")
                rec["draught"]     = r.get("draught")
            else:  # Type 24
                part = r.get("part")
                if part == 0:
                    rec["vessel_name"] = r.get("vessel_name")
                elif part == 1:
                    rec["ship_type"] = r.get("ship_type")
                    rec["call_sign"] = r.get("call_sign")
                else:
                    continue
            out.append(rec)

        return out or None

    def process_zone_events(self, records: list[dict]) -> list[dict] | None:
        """Zone alerts (Type 99) → dicts cho zone_events. Field bắt buộc đầy đủ."""
        required = ("mmsi", "timestamp", "lat", "lon", "event", "zone_type")
        out: list[dict] = []
        for r in records:
            if r.get("msg_type") != 99:
                continue
            if any(r.get(f) is None for f in required):
                continue
            ts = _parse_ts(r.get("timestamp"))
            if ts is None:
                continue
            try:
                out.append({
                    "mmsi":      int(r["mmsi"]),
                    "timestamp": ts,
                    "lat":       float(r["lat"]),
                    "lon":       float(r["lon"]),
                    "event":     str(r["event"]),
                    "zone_type": str(r["zone_type"]),
                })
            except (TypeError, ValueError):
                continue

        return out or None

    # ── Bước 1: Validate ──────────────────────────────────────────────────────

    def _validate(self, records: list[dict]) -> pl.DataFrame | None:
        """
        Chỉ giữ lại position reports (Type 1 và Type 18) có đủ field bắt buộc
        và giá trị hợp lệ. Type 5 / Type 24 (static) bị loại ở đây.
        """
        required = ("mmsi", "timestamp", "lat", "lon", "speed")
        pos_records = [
            r for r in records
            if r.get("msg_type") in (1, 18)
            and all(r.get(f) is not None for f in required)
        ]
        if not pos_records:
            return None

        df = pl.DataFrame(pos_records, infer_schema_length=len(pos_records))

        # Ép kiểu an toàn
        cast_map: dict[str, pl.DataType] = {
            "mmsi":       pl.UInt32,
            "msg_type":   pl.UInt8,
            "lat":        pl.Float64,
            "lon":        pl.Float64,
            "speed":      pl.Float32,
        }
        for col, dtype in cast_map.items():
            if col in df.columns:
                df = df.with_columns(pl.col(col).cast(dtype, strict=False))

        for col, dtype in [("course", pl.Float32), ("heading", pl.UInt16), ("nav_status", pl.UInt8)]:
            if col in df.columns:
                df = df.with_columns(pl.col(col).cast(dtype, strict=False))

        # Parse timestamp — handle both "...Z" (simulator) and "..." (seed CSV)
        df = df.with_columns(
            pl.col("timestamp")
            .str.to_datetime(format="%Y-%m-%dT%H:%M:%SZ", strict=False)
            .fill_null(
                pl.col("timestamp").str.to_datetime(
                    format="%Y-%m-%dT%H:%M:%S", strict=False
                )
            )
        )

        # Lọc giá trị ngoài ngưỡng
        df = df.filter(
            pl.col("mmsi").is_not_null()
            & pl.col("msg_type").is_not_null()
            & pl.col("lat").is_between(-90.0, 90.0)
            & pl.col("lon").is_between(-180.0, 180.0)
            & pl.col("speed").is_between(0.0, 102.2)
            & pl.col("timestamp").is_not_null()
        )

        return df if not df.is_empty() else None

    # ── Bước 2: Tính H3 index ─────────────────────────────────────────────────

    def _compute_h3(self, df: pl.DataFrame) -> pl.DataFrame:
        """Thêm cột h3_index (VARCHAR) từ lat/lon tại resolution H3_RESOLUTION."""
        cells = [
            h3.latlng_to_cell(float(lat), float(lon), config.H3_RESOLUTION)
            for lat, lon in zip(df["lat"].to_list(), df["lon"].to_list())
        ]
        return df.with_columns(pl.Series("h3_index", cells, dtype=pl.Utf8))

    # ── Bước 3: Kiểm tra vùng cấm ────────────────────────────────────────────

    def _check_violation(self, df: pl.DataFrame) -> pl.DataFrame:
        """Thêm cột is_violation = True nếu h3_index nằm trong restricted_zones."""
        if self._restricted_zones:
            flag = pl.col("h3_index").is_in(list(self._restricted_zones))
        else:
            flag = pl.lit(False)
        return df.with_columns(flag.alias("is_violation"))

    # ── Bước 3b: Kiểm tra ngoài vùng giám sát ───────────────────────────────

    def _check_outside_zone(self, df: pl.DataFrame) -> pl.DataFrame:
        """is_outside_zone = không trong water_cells VÀ không trong restricted_zones.

        Restricted cells được ưu tiên thành is_violation; chỉ khi ngoài cả hai
        mask mới đánh dấu outside_zone (tàu thực sự ngoài vùng giám sát VN).
        """
        if self._water_cells:
            in_water = pl.col("h3_index").is_in(list(self._water_cells))
            if self._restricted_zones:
                in_restr = pl.col("h3_index").is_in(list(self._restricted_zones))
            else:
                in_restr = pl.lit(False)
            flag = ~in_water & ~in_restr
        else:
            # Mask chưa được load → không đánh dấu outside (permissive fallback)
            flag = pl.lit(False)
        return df.with_columns(flag.alias("is_outside_zone"))

    # ── Bước 4: Gán trip_id ───────────────────────────────────────────────────

    def _assign_trip_id(self, df: pl.DataFrame) -> pl.DataFrame:
        """
        Gán trip_id cho mỗi row dựa trên time gap 6h giữa các lần xuất hiện.
        Giữ trạng thái trip qua các batch trong self._vessel_state.
        """
        gap = timedelta(hours=config.TRIP_GAP_HOURS)

        # Sắp xếp để xử lý đúng thứ tự thời gian
        sorted_df = df.sort(["mmsi", "timestamp"])
        mmsi_list = sorted_df["mmsi"].to_list()
        ts_list   = sorted_df["timestamp"].to_list()

        trip_ids: list[str] = []
        for mmsi, ts in zip(mmsi_list, ts_list):
            if ts is None:
                trip_ids.append("")
                continue

            # Polars trả về datetime khi gọi to_list() trên Datetime column
            if not isinstance(ts, datetime):
                ts = datetime.fromtimestamp(ts / 1_000_000, tz=timezone.utc)

            state = self._vessel_state.get(mmsi)
            if state is None or (ts - state["last_ts"]) > gap:
                trip_id = f"{mmsi}_{int(ts.timestamp())}"
                self._vessel_state[mmsi] = {"last_ts": ts, "trip_id": trip_id}
            else:
                trip_id = state["trip_id"]
                self._vessel_state[mmsi]["last_ts"] = ts

            trip_ids.append(trip_id)

        return sorted_df.with_columns(pl.Series("trip_id", trip_ids, dtype=pl.Utf8))
