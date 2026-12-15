<div align="center">

# 🌊 Ocean Guard

**Hệ thống giám sát tàu cá (VMS) đơn node, phát hiện khai thác IUU theo thời gian thực.**

[![CI](https://github.com/nguyenndinhquy/ocean-guard/actions/workflows/ci.yml/badge.svg)](https://github.com/nguyenndinhquy/ocean-guard/actions/workflows/ci.yml)
![Rust](https://img.shields.io/badge/Rust-Tokio-orange?logo=rust)
![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python&logoColor=white)
![Polars](https://img.shields.io/badge/Polars-ETL-CD792C)
![DuckDB](https://img.shields.io/badge/DuckDB-OLAP-FFF000?logo=duckdb&logoColor=black)
![Streamlit](https://img.shields.io/badge/Streamlit-Dashboard-FF4B4B?logo=streamlit&logoColor=white)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

[English](README.md) · Tiếng Việt

</div>

---

Ocean Guard nhận bản tin vị trí AIS từ đội tàu cá, gắn chỉ mục không gian H3,
phát hiện tàu đánh bắt trong vùng cấm và hiển thị trên dashboard giám sát trực tiếp —
toàn bộ chạy trên một máy, không cần message broker hay cluster.

Đây là đồ án tốt nghiệp theo hướng **Data Engineering**: trọng tâm là một pipeline
streaming đúng đắn và đo lường được, không phải hạ tầng phân tán.

## ✨ Điểm nổi bật

- **Ingest thời gian thực** — simulator Rust bất đồng bộ đẩy bản tin AIS dạng NDJSON qua TCP tới processor Python.
- **ETL dạng cột với Polars** — validate → H3 geofencing → phân tích hành vi → phân đoạn chuyến biển, theo micro-batch.
- **Lưu trữ OLAP nhúng** — DuckDB với một writer thread dùng chung và các reader read-only tách biệt.
- **Phát hiện IUU** — `is_fishing AND h3_index ∈ vùng_cấm`, trong đó "đang đánh bắt" là khai báo (`nav_status = 7`) hoặc suy ra từ quỹ đạo.
- **Dashboard bản đồ trực tiếp** — Streamlit + PyDeck: đội tàu live, vi phạm, tàu ngoài vùng giám sát, xem lộ trình tàu, lịch sử AIS 2024.
- **Kiểm chứng bằng ground truth** — 8 kịch bản dựng sẵn, detector khớp 100%.

## 🏗️ Kiến trúc

```mermaid
flowchart LR
    SIM["sim-rust<br/><sub>Rust · Tokio<br/>giả lập AIS</sub>"]
    PROC["processor-py<br/><sub>Python · Polars<br/>validate → H3 → detect → trips</sub>"]
    DB[("DuckDB<br/><sub>columnar OLAP</sub>")]
    DASH["dashboard<br/><sub>Streamlit · PyDeck</sub>"]
    SEEDS[/"seeds<br/><sub>vùng cấm · water mask<br/>lịch sử AIS 2024</sub>"/]

    SIM -- "TCP :5000<br/>NDJSON" --> PROC
    SEEDS --> PROC
    PROC -- "single writer" --> DB
    DB -- "read-only" --> DASH
```

| Thành phần | Công nghệ | Vai trò |
| --- | --- | --- |
| [`sim-rust/`](sim-rust) | Rust, Tokio, serde | Giả lập 500+ tàu (lưới kéo, lưới rê, câu mực, tuần tra, tàu vi phạm) trên water mask; tự kết nối lại với exponential backoff. |
| [`processor-py/`](processor-py) | Python, Polars, H3 | Nhận TCP, validate schema, geofencing H3 res-9, phân tích hành vi đánh bắt, phân đoạn chuyến biển. |
| `data/` | DuckDB | Kho dữ liệu dạng cột nhúng; một writer thread, các kết nối đọc read-only. |
| [`dashboard/`](dashboard) | Streamlit, PyDeck, GeoPandas | Bản đồ live, panel vi phạm & ngoài vùng, chế độ theo dõi tàu, ngư trường lịch sử. |
| [`scripts/`](scripts) | Python | Seed dữ liệu, chạy kịch bản, đánh giá detector, kiểm tra DB. |
| [`benchmarks/`](benchmarks) | Python | Benchmark throughput, reconnect, conformance, tài nguyên. |

Các quyết định kiến trúc được ghi lại dưới dạng ADR trong [`docs/adr/`](docs/adr):
[DuckDB cho OLAP](docs/adr/0002-duckdb-for-olap.md) ·
[TCP socket thay vì Kafka](docs/adr/0003-tcp-socket-ingest-over-kafka.md) ·
[H3 thay vì PostGIS](docs/adr/0004-h3-spatial-index-over-postgis.md).

## 🚀 Bắt đầu

### Yêu cầu

| Yêu cầu | Tối thiểu | Đã kiểm tra |
| --- | --- | --- |
| Python | 3.10+ | 3.14 |
| Rust toolchain | 1.75+ | 1.95 |
| RAM | 8 GB | 24 GB |
| Dung lượng disk | 2 GB | — |

### Chạy hệ thống

> Khởi động **đúng thứ tự**: processor trước, simulator sau.

```bash
# 1. Cài Python dependencies (từ project root)
pip install -r requirements.txt

# 2. Terminal 1 — processor (tự seed dữ liệu lịch sử lần đầu)
cd processor-py && python run_ingest.py

# 3. Terminal 2 — simulator (mặc định 500 tàu)
cd sim-rust && cargo run
#    VESSEL_COUNT=500 TICK_INTERVAL_SCALE=1.0 cargo run

# 4. Terminal 3 — dashboard
cd dashboard && streamlit run main.py
```

Seed thủ công với số tàu hoặc khoảng thời gian tuỳ chỉnh:

```bash
python scripts/seed_history.py --vessels 200 --tick-secs 60
```

### Dữ liệu địa lý

Các lớp ranh giới không đi kèm repo. Tải về và đặt như sau:

| File | Thư mục đích | Nguồn |
| --- | --- | --- |
| `eez_v12.gpkg`, `eez_12nm_v4.gpkg`, `eez_24nm_v4.gpkg`, `eez_internal_waters_v4.gpkg` | `data/geo/eez/` | [Marine Regions](https://www.marineregions.org/downloads.php) |
| `World_Fao_Zones.shp` + file kèm (`.dbf`, `.prj`, `.sbn`, `.shx`) | `data/geo/fao/` | [FAO GeoNetwork](https://www.fao.org/fishery/en/area/search) |

Nếu thiếu, dashboard vẫn chạy nhưng ẩn lớp ranh giới và hiện banner cảnh báo.

## 🧪 Kiểm thử & đánh giá

```bash
# Unit test processor
cd processor-py && python -m unittest discover -p "test_*.py"

# Unit test simulator (test water-mask cần data/seeds/)
cd sim-rust && cargo test

# Xem số dòng và thống kê cơ bản trong DuckDB
python scripts/verify_duckdb.py --db data/db/ocean_guard.db
```

**Đánh giá theo kịch bản** — chạy 8 kịch bản có kiểm soát (lưới kéo zig-zag hợp lệ,
lưới vây vòng tròn, neo đậu, di chuyển chậm, tiến lại rồi vào vùng cấm, áp sát rồi quay đầu,
đánh bắt trong vùng cấm, nhảy vị trí) và chấm detector so với ground truth:

```bash
python scripts/run_all_scenarios.py
python scripts/evaluate_detector_scenarios.py \
  --db data/db/ocean_guard.db \
  --truth logs/ground-truth/ground_truth.jsonl
# → 2367/2367 records matched (100.0%) — 8/8 scenarios PASS
```

## 📊 Benchmark

Đo trên một máy trạm (báo cáo đầy đủ: [`benchmarks/results/summary.md`](benchmarks/results/summary.md)).

| Chỉ số | Mục tiêu | Kết quả |
| --- | --- | --- |
| Throughput — 500 tàu, stress | ≥ 400 msg/s | **531 msg/s**, 0 lỗi parse |
| Throughput — 200 tàu, load | ≥ 35 msg/s | **38,7 msg/s** |
| Thời gian reconnect (TB / max, 5 lần) | ≤ 30 s | **17,9 s / 29,5 s** |
| Logic conformance (140 bản ghi) | 100% | **100%** — 0 FP, 0 FN |

## 📁 Cấu trúc thư mục

```text
ocean-guard/
├── sim-rust/        # simulator AIS bằng Rust (Tokio) + kịch bản dựng sẵn
├── processor-py/    # ETL Polars, logic phát hiện, DuckDB writer, unit test
├── dashboard/       # ứng dụng Streamlit (bản đồ live + trang lịch sử)
├── scripts/         # seed, chạy kịch bản, đánh giá, tiện ích
├── benchmarks/      # bộ benchmark và kết quả đã đo
├── docs/
│   ├── adr/         # architecture decision records
│   ├── spec/        # wire protocol, DuckDB schema, compliance rules
│   └── thesis/      # tư liệu đồ án
└── context/         # trạng thái & quy tắc dự án (cho người đóng góp và AI agent)
```

## 📚 Tài liệu

| Chủ đề | Tài liệu |
| --- | --- |
| Wire protocol (TCP/NDJSON) | [`docs/spec/wire-protocol.md`](docs/spec/wire-protocol.md) |
| DuckDB schema | [`docs/spec/system-spec.md`](docs/spec/system-spec.md) |
| Quy tắc tuân thủ & phát hiện | [`docs/spec/compliance-rules.md`](docs/spec/compliance-rules.md) |
| Hướng dẫn demo | [`DEMO_RUNBOOK.md`](DEMO_RUNBOOK.md) |
| Đóng góp | [`CONTRIBUTING.md`](CONTRIBUTING.md) |

## 📄 Giấy phép

Phát hành theo [Giấy phép MIT](LICENSE).
