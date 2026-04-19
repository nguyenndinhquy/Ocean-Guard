# Ocean Guard

**Ocean Guard** là hệ thống giám sát tàu cá (VMS) đơn node, tập trung vào pipeline **Data Engineering** phục vụ phát hiện vi phạm IUU (Illegal, Unreported, Unregulated fishing).

## Kiến trúc

```
sim-rust ──(TCP :5000)──► processor-py ──► DuckDB ──► dashboard (Streamlit)
                                                  └──► blockchain/ (stub)
```

| Component | Công nghệ | Vai trò |
|-----------|-----------|---------|
| `sim-rust` | Rust + Tokio | Giả lập tín hiệu AIS từ nhiều tàu qua TCP |
| `processor-py` | Python + Polars | ETL: validate → H3 geofencing → trip logic → DuckDB |
| `data/` | DuckDB | Lưu trữ columnar, đọc/ghi tách biệt |
| `dashboard` | Streamlit + PyDeck | Live map, hiển thị vị trí tàu và vùng H3 |

## Quick Start

> Khởi động theo đúng thứ tự: processor trước, simulator sau.

```bash
# 1. Cài dependencies
pip install -r requirements.txt

# 2. Terminal 1 — Python processor
cd processor-py && python run_ingest.py

# 3. Terminal 2 — Rust simulator
cd sim-rust && cargo run

# 4. Terminal 3 — Dashboard
cd dashboard && streamlit run main.py
```

**Env vars tùy chọn cho simulator:**
```bash
SERVER_ADDR=127.0.0.1:5000 VESSEL_COUNT=10 cargo run
```

## Cấu trúc dự án

```
ocean-guard/
├── sim-rust/           # Rust AIS simulator (Tokio async, per-vessel tasks)
│   └── src/
│       ├── main.rs     # Entry point
│       ├── vessel.rs   # VesselState + AIS enums
│       ├── messages.rs # AIS message structs (Type 1, 5, 18, 24)
│       ├── simulator.rs# simulate_vessel task + TCP writer
│       └── config.rs   # Constants
│
├── processor-py/       # Python ELT pipeline
│   ├── run_ingest.py   # Entry point
│   ├── ingestor.py     # TCP server + batch collector
│   ├── transformer.py  # Validate → H3 → trip_id → is_violation
│   ├── storage.py      # DuckDB writer
│   └── config.py       # Constants + restricted zones
│
├── dashboard/          # Streamlit monitoring dashboard
│   ├── main.py         # Layout + orchestration
│   ├── queries.py      # DuckDB queries
│   ├── layers.py       # PyDeck layer builders
│   ├── geo_layers.py   # EEZ / FAO boundary loaders
│   └── zones.py        # H3 zone hex definitions
│
├── data/
│   ├── db/             # ocean_guard.db (DuckDB — gitignored)
│   ├── geo/
│   │   ├── eez/        # EEZ boundary .gpkg files
│   │   └── fao/        # FAO fishing zone shapefiles
│   └── seeds/          # vietnam_vessels.csv (gitignored)
│
└── requirements.txt
```

## Geo Data

Các file địa lý **không có trong repo** (quá lớn, 50–157 MB mỗi file).  
Tải về và đặt vào đúng thư mục trước khi chạy dashboard:

| File | Thư mục đích | Nguồn |
|------|-------------|-------|
| `eez_v12.gpkg`, `eez_12nm_v4.gpkg`, `eez_24nm_v4.gpkg`, `eez_internal_waters_v4.gpkg` | `data/geo/eez/` | [Marine Regions](https://www.marineregions.org/downloads.php) |
| `World_Fao_Zones.shp` (+ `.dbf`, `.prj`, `.sbn`, `.shx`) | `data/geo/fao/` | [FAO GeoNetwork](https://www.fao.org/fishery/en/area/search) |

## Tech Stack

- **Rust** — Tokio async runtime, serde_json, rand
- **Python** — Polars, DuckDB, H3, Streamlit, PyDeck, GeoPandas
- **Storage** — DuckDB (embedded OLAP, columnar)
- **Spatial** — Uber H3 resolution 9 (~174m cell edge)
