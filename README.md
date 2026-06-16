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

## Prerequisites

| Requirement     | Tối thiểu | Đã kiểm tra |
| --------------- | --------- | ----------- |
| Python          | 3.10+     | 3.14.3      |
| Rust toolchain  | 1.75+     | 1.95.0      |
| RAM             | 8 GB      | 24 GB       |
| Dung lượng disk | 2 GB      | —           |

## Quick Start

> Khởi động **đúng thứ tự**: processor trước, simulator sau.

```bash
# 1. Cài Python dependencies (từ project root)
pip install -r requirements.txt

# 2. Terminal 1 — Python processor (bắt buộc chạy trước)
#    Tự động seed dữ liệu lịch sử lần đầu; bỏ qua nếu DB đã có dữ liệu mới.
cd processor-py && python run_ingest.py

# 3. Terminal 2 — Rust simulator (mặc định 500 tàu)
cd sim-rust && cargo run
# Tuỳ chỉnh fleet size hoặc tốc độ:
# VESSEL_COUNT=500 TICK_INTERVAL_SCALE=1.0 cargo run

# 4. Terminal 3 — Dashboard
cd dashboard && streamlit run main.py
```

> Nếu cần seed thủ công (custom fleet size, time range):
> ```bash
> python scripts/seed_history.py --vessels 200 --tick-secs 60
> ```

## Kiểm tra dữ liệu

```bash
# Xem row counts và thống kê cơ bản trong DuckDB
python scripts/verify_duckdb.py

# Chỉ định DB path nếu không dùng mặc định:
python scripts/verify_duckdb.py --db data/db/ocean_guard.db
```

## Scenario Evaluation

Chạy kịch bản giả lập có kiểm soát và đánh giá detector:

```bash
# Chạy tất cả 8 kịch bản và ghi ground truth
python scripts/run_all_scenarios.py

# Đánh giá detector so với ground truth
python scripts/evaluate_detector_scenarios.py \
  --db data/db/ocean_guard.db \
  --truth logs/ground-truth/ground_truth.jsonl
```

Kết quả mẫu: `2367/2367 records matched (100.0%) — 8/8 scenarios PASS`.

## Geo Data

Tải về và đặt vào đúng thư mục trước khi chạy dashboard:

| File | Thư mục đích | Nguồn |
| ---- | ------------ | ----- |
| `eez_v12.gpkg`, `eez_12nm_v4.gpkg`, `eez_24nm_v4.gpkg`, `eez_internal_waters_v4.gpkg` | `data/geo/eez/` | [Marine Regions](https://www.marineregions.org/downloads.php) |
| `World_Fao_Zones.shp` + sidecar files (`.dbf`, `.prj`, `.sbn`, `.shx`) | `data/geo/fao/` | [FAO GeoNetwork](https://www.fao.org/fishery/en/area/search) |

> Nếu thiếu geo files: dashboard vẫn khởi động được nhưng lớp ranh giới vùng biển sẽ không hiển thị — banner cảnh báo màu vàng sẽ xuất hiện.

## Tests

```bash
# Processor analytics unit tests
python -m unittest processor-py/test_analytics.py

# Rust simulator unit tests
cd sim-rust && cargo test
```

## Tech Stack

- **Rust** — Tokio async runtime, serde_json, rand
- **Python** — Polars, DuckDB, H3, Streamlit, PyDeck, GeoPandas
- **Storage** — DuckDB (embedded OLAP, columnar)
- **Spatial** — Uber H3 resolution 9 (~0.5 km hex); configured in `processor-py/config.py`
