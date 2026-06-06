# Ocean Guard

**Ocean Guard** là hệ thống giám sát tàu cá (VMS) đơn node, tập trung vào pipeline **Data Engineering** phục vụ phát hiện vi phạm IUU (Illegal, Unreported, Unregulated fishing).

## Kiến trúc

```
sim-rust ──(TCP :5000)──► processor-py ──► DuckDB ──► dashboard (Streamlit)
```

| Component      | Công nghệ          | Vai trò                                                            |
| -------------- | ------------------ | ------------------------------------------------------------------ |
| `sim-rust`     | Rust + Tokio       | Giả lập tín hiệu AIS từ nhiều tàu qua TCP                          |
| `processor-py` | Python + Polars    | ELT: validate → H3 geofencing → outside-zone → trip logic → DuckDB |
| `data/`        | DuckDB             | Lưu trữ columnar, đọc/ghi tách biệt                                |
| `dashboard`    | Streamlit + PyDeck | Live map, vi phạm, ngoài vùng giám sát, lịch sử AIS 2024           |

## Quick Start

> Khởi động theo đúng thứ tự: processor trước, simulator sau.

```bash
# 1. Cài dependencies
pip install -r requirements.txt

# 2. Terminal 1 — Python processor
cd processor-py && python run_ingest.py

# 3. Terminal 2 — Rust simulator (mặc định 500 tàu)
cd sim-rust && cargo run
# Hoặc tuỳ chỉnh fleet size:
# VESSEL_COUNT=500 TICK_INTERVAL_SCALE=1.0 cargo run

# 4. Terminal 3 — Dashboard
cd dashboard && streamlit run main.py
```

## Geo Data

Tải về và đặt vào đúng thư mục trước khi chạy dashboard:
| File | Thư mục đích | Nguồn |
|------|-------------|-------|
| `eez_v12.gpkg`, `eez_12nm_v4.gpkg`, `eez_24nm_v4.gpkg`, `eez_internal_waters_v4.gpkg` | `data/geo/eez/` | [Marine Regions](https://www.marineregions.org/downloads.php) |
| `World_Fao_Zones.shp` (+ `.dbf`, `.prj`, `.sbn`, `.shx`) | `data/geo/fao/` | [FAO GeoNetwork](https://www.fao.org/fishery/en/area/search) |

## Tech Stack

- **Rust** — Tokio async runtime, serde_json, rand
- **Python** — Polars, DuckDB, H3, Streamlit, PyDeck, GeoPandas
- **Storage** — DuckDB (embedded OLAP, columnar)
- **Spatial** — Uber H3 resolution 9 (~0.5 km hex); configured in `processor-py/config.py`
