# Implementation Status — Ocean Guard

> Purpose: Summarize what is actually implemented versus deferred or out of scope.
> Use when: You need current project reality before planning or coding.

Last verified: 2026-06-05

## Status Table

| Component | Status | Notes |
|---|---|---|
| `sim-rust/` | Implemented | Tokio simulator, AIS messages, water mask (res-9), zone alert support; 3 violators in random mode (V1/V2/V3) |
| `processor-py/` | Implemented | Multi-client TCP ingest, Polars transforms, H3 flags (res-9), trip assignment, structured logging |
| DuckDB | Implemented | `raw_vms` (+ `is_seeded` flag), `vessels_registry`, `vessel_static`, `zone_events`, indexes |
| `dashboard/` | Implemented | Streamlit/PyDeck live map, compliance views, AIS 2024 historical views |
| Data seeds | Implemented | Vessel registry, AIS sample, AIS 2024 Parquet, restricted zones (res-9), water mask (res-9) |
| `scripts/seed_history.py` | Implemented | Offline cold-start seed: fills raw_vms gap with realistic trajectories + full analytics; 500 vessels + 3 violators |
| `scripts/run_all_scenarios.py` | Implemented | Runs all 8 scenario JSON files sequentially, merges ground truth JSONL |
| PostGIS | Out of scope | H3 covers current geofence use case |

## Current Runtime

```text
sim-rust -> TCP NDJSON :5000 -> processor-py -> data/db/ocean_guard.db -> dashboard
```

## Implementation Docs In This Folder

| File | Summary |
|---|---|
| `system-status.md` | Top-level implementation reality: what is built, deferred, or out of scope. |
| `sim-rust-state.md` | Current Rust simulator behavior, message types, config, and file responsibilities. |
| `processor-py-state.md` | Current Python ingest/transform/storage behavior and file responsibilities. |
| `dashboard-state.md` | Current Streamlit dashboard behavior, data sources, UI capabilities, and file responsibilities. |

## Roadblocks

No active blocker is recorded in documentation. The normal operational caveat is DuckDB file locking: the processor must keep write connections short and the dashboard must read with retry logic.
