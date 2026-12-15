<div align="center">

# 🌊 Ocean Guard

**A single-node Vessel Monitoring System (VMS) for detecting IUU fishing in real time.**

[![CI](https://github.com/nguyenndinhquy/ocean-guard/actions/workflows/ci.yml/badge.svg)](https://github.com/nguyenndinhquy/ocean-guard/actions/workflows/ci.yml)
![Rust](https://img.shields.io/badge/Rust-Tokio-orange?logo=rust)
![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python&logoColor=white)
![Polars](https://img.shields.io/badge/Polars-ETL-CD792C)
![DuckDB](https://img.shields.io/badge/DuckDB-OLAP-FFF000?logo=duckdb&logoColor=black)
![Streamlit](https://img.shields.io/badge/Streamlit-Dashboard-FF4B4B?logo=streamlit&logoColor=white)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

English · [Tiếng Việt](README.vi.md)

</div>

---

Ocean Guard ingests AIS position reports from a fleet of fishing vessels, enriches
them with H3 spatial indexing, flags vessels fishing inside restricted zones and
serves a live monitoring dashboard — all on a single machine, with no message
broker or cluster required.

It is a **data-engineering** project built as a graduation thesis: the focus is on
a correct, measurable streaming pipeline rather than on distributed infrastructure.

## ✨ Highlights

- **Real-time ingest** — async Rust simulator streams NDJSON AIS messages over TCP to a Python processor.
- **Columnar ETL with Polars** — validation → H3 geofencing → behaviour analytics → trip segmentation, in micro-batches.
- **Embedded OLAP storage** — DuckDB with a single shared writer thread and isolated read-only readers.
- **IUU detection** — `is_fishing AND h3_index ∈ restricted_zones`, where fishing is declared (`nav_status = 7`) or inferred from movement.
- **Live map dashboard** — Streamlit + PyDeck: live fleet, violations, outside-zone vessels, vessel track replay, 2024 historical AIS.
- **Verified against ground truth** — 8 scripted scenarios with 100% detector conformance.

## 🏗️ Architecture

```mermaid
flowchart LR
    SIM["sim-rust<br/><sub>Rust · Tokio<br/>AIS simulator</sub>"]
    PROC["processor-py<br/><sub>Python · Polars<br/>validate → H3 → detect → trips</sub>"]
    DB[("DuckDB<br/><sub>columnar OLAP</sub>")]
    DASH["dashboard<br/><sub>Streamlit · PyDeck</sub>"]
    SEEDS[/"seeds<br/><sub>restricted zones · water mask<br/>2024 AIS history</sub>"/]

    SIM -- "TCP :5000<br/>NDJSON" --> PROC
    SEEDS --> PROC
    PROC -- "single writer" --> DB
    DB -- "read-only" --> DASH
```

| Component | Stack | Responsibility |
| --- | --- | --- |
| [`sim-rust/`](sim-rust) | Rust, Tokio, serde | Simulates 500+ vessels (trawlers, gillnetters, squid boats, patrols, scripted violators) on a water mask; reconnects with exponential backoff. |
| [`processor-py/`](processor-py) | Python, Polars, H3 | TCP ingest, schema validation, H3 res-9 geofencing, fishing-behaviour analytics, trip segmentation. |
| `data/` | DuckDB | Embedded columnar store; one writer thread, read-only connections for consumers. |
| [`dashboard/`](dashboard) | Streamlit, PyDeck, GeoPandas | Live map, violation & outside-zone panels, vessel focus mode, historical fishing grounds. |
| [`scripts/`](scripts) | Python | Seeding, scenario runner, detector evaluation, DB verification. |
| [`benchmarks/`](benchmarks) | Python | Throughput, reconnect, conformance and resource benchmarks. |

Key design decisions are recorded as ADRs in [`docs/adr/`](docs/adr):
[DuckDB for OLAP](docs/adr/0002-duckdb-for-olap.md) ·
[TCP socket over Kafka](docs/adr/0003-tcp-socket-ingest-over-kafka.md) ·
[H3 over PostGIS](docs/adr/0004-h3-spatial-index-over-postgis.md).

## 🚀 Getting Started

### Prerequisites

| Requirement | Minimum | Tested |
| --- | --- | --- |
| Python | 3.10+ | 3.14 |
| Rust toolchain | 1.75+ | 1.95 |
| RAM | 8 GB | 24 GB |
| Disk | 2 GB | — |

### Run

> Start the components **in order**: processor first, then the simulator.

```bash
# 1. Install Python dependencies (from the project root)
pip install -r requirements.txt

# 2. Terminal 1 — processor (seeds historical data on first run)
cd processor-py && python run_ingest.py

# 3. Terminal 2 — simulator (500 vessels by default)
cd sim-rust && cargo run
#    VESSEL_COUNT=500 TICK_INTERVAL_SCALE=1.0 cargo run

# 4. Terminal 3 — dashboard
cd dashboard && streamlit run main.py
```

Manual seeding with a custom fleet size or time range:

```bash
python scripts/seed_history.py --vessels 200 --tick-secs 60
```

### Geo data

Boundary layers are not bundled. Download them and place them as follows:

| Files | Destination | Source |
| --- | --- | --- |
| `eez_v12.gpkg`, `eez_12nm_v4.gpkg`, `eez_24nm_v4.gpkg`, `eez_internal_waters_v4.gpkg` | `data/geo/eez/` | [Marine Regions](https://www.marineregions.org/downloads.php) |
| `World_Fao_Zones.shp` + sidecars (`.dbf`, `.prj`, `.sbn`, `.shx`) | `data/geo/fao/` | [FAO GeoNetwork](https://www.fao.org/fishery/en/area/search) |

Without them the dashboard still starts; boundary layers are hidden and a warning banner is shown.

## 🧪 Testing & Evaluation

```bash
# Processor unit tests
cd processor-py && python -m unittest discover -p "test_*.py"

# Simulator unit tests (water-mask tests need data/seeds/)
cd sim-rust && cargo test

# Inspect row counts and basic stats in DuckDB
python scripts/verify_duckdb.py --db data/db/ocean_guard.db
```

**Scenario evaluation** — run 8 controlled scenarios (legal trawler zig-zag, purse-seine
circle, anchored, slow transit, approach-then-enter, near-miss turn-away, restricted
fishing, position jump) and score the detector against recorded ground truth:

```bash
python scripts/run_all_scenarios.py
python scripts/evaluate_detector_scenarios.py \
  --db data/db/ocean_guard.db \
  --truth logs/ground-truth/ground_truth.jsonl
# → 2367/2367 records matched (100.0%) — 8/8 scenarios PASS
```

## 📊 Benchmarks

Measured on a single workstation (full report: [`benchmarks/results/summary.md`](benchmarks/results/summary.md)).

| Metric | Target | Result |
| --- | --- | --- |
| Throughput — 500 vessels, stress | ≥ 400 msg/s | **531 msg/s**, 0 parse errors |
| Throughput — 200 vessels, load | ≥ 35 msg/s | **38.7 msg/s** |
| Reconnect time (avg / max, 5 trials) | ≤ 30 s | **17.9 s / 29.5 s** |
| Logic conformance (140 records) | 100% | **100%** — 0 FP, 0 FN |

## 📁 Project Structure

```text
ocean-guard/
├── sim-rust/        # Rust AIS simulator (Tokio) + scripted scenarios
├── processor-py/    # Polars ETL, detection logic, DuckDB writer, unit tests
├── dashboard/       # Streamlit app (live map + historical page)
├── scripts/         # seeding, scenario runner, evaluation, utilities
├── benchmarks/      # benchmark suite and recorded results
├── docs/
│   ├── adr/         # architecture decision records
│   ├── spec/        # wire protocol, DuckDB schema, compliance rules
│   └── thesis/      # thesis source material
└── context/         # project state and rules (for contributors & AI agents)
```

## 📚 Documentation

| Topic | Document |
| --- | --- |
| Wire protocol (TCP/NDJSON) | [`docs/spec/wire-protocol.md`](docs/spec/wire-protocol.md) |
| DuckDB schema | [`docs/spec/system-spec.md`](docs/spec/system-spec.md) |
| Compliance & detection rules | [`docs/spec/compliance-rules.md`](docs/spec/compliance-rules.md) |
| Demo walkthrough | [`DEMO_RUNBOOK.md`](DEMO_RUNBOOK.md) |
| Contributing | [`CONTRIBUTING.md`](CONTRIBUTING.md) |

## 📄 License

Released under the [MIT License](LICENSE).
