# Ocean Guard — Benchmark v2

Đo hiệu năng trên **full pipeline** (sim-rust → processor-py → DuckDB → dashboard queries).

## Tiên quyết

```bash
cargo build --release --manifest-path sim-rust/Cargo.toml
.venv\Scripts\activate
pip install -r requirements.txt psutil
```

Geo seeds: `data/seeds/restricted_zones_h3.json`, `vietnam_water_h3_res9.json`

## Chạy nhanh

```bash
# Operational (R1–R3 + latency + resources + reconnect + L2)
python benchmarks/run_all.py --tier operational --runs 1

# Đầy đủ + stress phụ lục S1
python benchmarks/run_all.py --tier all --runs 3
```

Kết quả: `benchmarks/results/{run_id}/` và `benchmarks/results/latest/`

## Tầng đo

| Tầng | Script | Metric |
|------|--------|--------|
| L1 | `bench_pipeline_throughput.py` | sent / rx / persisted msg/s, loss % |
| L1 | `bench_pipeline_latency.py` | p50/p95/p99 pipeline (sent_at_utc → ingest_time_utc) |
| L1 | `bench_reconnect.py` | p95 reconnect qua processor thật |
| L1 | `bench_resources.py` | CPU/RAM processor + sim |
| L2a | `bench_dashboard_queries.py` | p95 query DuckDB |
| L2b | `bench_data_freshness.py` | p95 age dữ liệu (fragment 60s) |
| Phụ lục | `bench_stress.py` | S1 max sustained msg/s |

## Kịch bản operational

| ID | Tàu | tick_scale | ~msg/s |
|----|-----|------------|--------|
| R1 | 500 | 1.0 | ~16.7 |
| R2 | 100 | 1.0 | ~3.3 |
| R3 | 500 | 0.5 | ~33 |

## Mục tiêu (mặc định)

- R1 persisted ≥ 15 msg/s, loss = 0%
- Pipeline latency p95 ≤ 8s (batch window 5s)
- Dashboard query p95 ≤ 500ms
- Data freshness p95 ≤ 65s
- Reconnect p95 ≤ 30s

## Logic conformance

Không nằm trong benchmark hiệu năng. Chạy riêng:

```bash
python benchmarks/bench_conformance.py
```

## Legacy (v1)

`bench_throughput.py`, `bench_latency.py`, `run_all_benchmarks.py` — deprecated, dùng MockSink / timezone lỗi.