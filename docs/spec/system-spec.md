# System Specification

> Purpose: Define the stable database schema and processing constraints.
> Use when: You are changing DuckDB tables, stored columns, or processor/dashboard contracts.

## Runtime Shape

Ocean Guard stores enriched AIS position records in DuckDB and uses those records for dashboard monitoring.

The pipeline is **streaming micro-batch ETL** (not ELT): records are validated and enriched
in-process by `processor-py` (Polars) *before* being loaded into DuckDB. Rationale: transforms are
stateful and real-time (`trip_id` spans batches; behavior detection needs a 30-minute per-MMSI
history), and DuckDB's single-writer constraint favors one enriched insert per batch over repeated
in-DB transform passes.

Database path:

```text
data/db/ocean_guard.db
```

## Related Code Files

| File | Responsibility |
|---|---|
| `processor-py/storage.py` | Creates/migrates DuckDB tables and inserts batches. |
| `processor-py/transformer.py` | Produces derived columns stored in `raw_vms`. |
| `processor-py/config.py` | Defines DB path, H3 resolution, batch size, and seed paths. |
| `dashboard/queries.py` | Reads `raw_vms`, `vessels_registry`, and optional Parquet inputs. |
| `dashboard/config.py` | Defines dashboard DB/seed/Parquet paths. |

## Table: `raw_vms`

> **Naming note:** despite the name, `raw_vms` holds *validated + enriched* records — the
> `derived` columns below are computed by the processor before insert. "Raw" means
> *message-level* (one row per position report, no aggregation), not *unprocessed*. The name is
> kept for backward compatibility (referenced across the dashboard, seed scripts, and benchmarks).

| Column | Type | Source | Notes |
|---|---|---|---|
| `mmsi` | `UINTEGER` | raw | Vessel identifier |
| `msg_type` | `UTINYINT` | raw | AIS type, primarily 1 or 18 after filtering |
| `timestamp` | `TIMESTAMP` | raw | Message timestamp |
| `lat` | `DOUBLE` | raw | WGS84 latitude |
| `lon` | `DOUBLE` | raw | WGS84 longitude |
| `speed` | `FLOAT` | raw | Speed over ground |
| `course` | `FLOAT` | raw | Course over ground |
| `heading` | `USMALLINT` | raw | Heading degrees |
| `nav_status` | `UTINYINT` | raw | AIS navigation status |
| `h3_index` | `VARCHAR` | derived | H3 cell from `lat/lon` |
| `trip_id` | `VARCHAR` | derived | Trip identifier assigned by processor |
| `is_violation` | `BOOLEAN` | derived | True when vessel is fishing or suspected fishing in a restricted H3 cell |
| `is_outside_zone` | `BOOLEAN` | derived | True when outside monitored water/restricted masks |
| `activity_state` | `VARCHAR` | derived | Movement inference: `moving`, `suspected_fishing`, `stopped`, `unknown` |
| `activity_label_vi` | `VARCHAR` | derived | Vietnamese display label for activity |
| `fishing_score` | `FLOAT` | derived | `0.0..1.0` suspected fishing score |
| `activity_confidence` | `FLOAT` | derived | Confidence for activity inference |
| `activity_reason` | `VARCHAR` | derived | Short explainability string |
| `estimated_lat` | `DOUBLE` | derived | Best-effort trusted latitude estimate |
| `estimated_lon` | `DOUBLE` | derived | Best-effort trusted longitude estimate |
| `location_confidence` | `FLOAT` | derived | Confidence for trusted location estimate |
| `location_method` | `VARCHAR` | derived | `raw`, `smoothed`, `predicted`, or `rejected_outlier` |
| `position_quality` | `VARCHAR` | derived | `good`, `suspicious`, or `unreliable` |
| `position_quality_label_vi` | `VARCHAR` | derived | Vietnamese display label for position quality |
| `location_warning` | `VARCHAR` | derived | Warning when AIS position is questionable |
| `zone_status` | `VARCHAR` | derived | `safe`, `near_restricted`, `restricted`, or `outside_monitoring` |
| `zone_status_label_vi` | `VARCHAR` | derived | Vietnamese display label for zone status |
| `risk_level` | `VARCHAR` | derived | `normal`, `watch`, `warning`, or `critical` |
| `risk_label_vi` | `VARCHAR` | derived | Vietnamese display label for risk |
| `risk_reason` | `VARCHAR` | derived | Short explainability string for maritime risk |
| `is_seeded` | `BOOLEAN` | meta | `FALSE` for live processor rows; `TRUE` for rows written by `scripts/seed_history.py` |
| `ingest_time` | `TIMESTAMP` | derived | Insert time |

Index:

```sql
CREATE INDEX IF NOT EXISTS idx_mmsi_ts
ON raw_vms (mmsi, timestamp DESC);
```

## Table: `vessels_registry`

| Column | Type | Notes |
|---|---|---|
| `mmsi` | `UINTEGER PRIMARY KEY` | Vessel identifier |
| `vessel_class` | `VARCHAR` | Registry class |
| `length_m` | `FLOAT` | Vessel length |
| `engine_power_kw` | `FLOAT` | Engine power |
| `tonnage_gt` | `FLOAT` | Gross tonnage |
| `active_hours` | `FLOAT` | Annual active hours |
| `fishing_hours` | `FLOAT` | Annual fishing hours |

## Processing Constraints

- TCP port: `5000`.
- Batch flush: `BATCH_SIZE` records or `BATCH_TIMEOUT_SECS` idle seconds.
- H3 resolution: `9` (~0.5 km hexagons). Set in `processor-py/config.py`. Seeds generated at res-9.
- Trip rollover: more than `TRIP_GAP_HOURS` without a vessel update.
- Behavior analytics use a 15-minute event-time history window in processor memory.
- **Writers:** two allowed writers to `raw_vms`:
  1. `processor-py` (live ingest) — sets `is_seeded = FALSE` via column default.
  2. `scripts/seed_history.py` (offline seed) — sets `is_seeded = TRUE` explicitly.
  Dashboard reads with `read_only=True`; must not write.
- **Seed script** must not run concurrently with the processor (DuckDB single-writer constraint).

## Seed History Script

`scripts/seed_history.py` generates realistic historical data to fill the cold-start gap
between demo sessions. It writes directly to `raw_vms` without requiring the processor.

```bash
python scripts/seed_history.py [--vessels 500] [--tick-secs 30] [--from ISO_TS] [--db PATH]
```

| Behavior | Detail |
|---|---|
| Time range | `MAX(raw_vms.timestamp)` → `now`; or `--from` override; fallback `now - 6h` |
| Fleet | `--vessels` regular MMSIs (from `vessels_registry`, padded synthetic) + 3 fixed violators |
| Violators seeded | V1 (restricted fishing), V2 (outside EEZ), V3 (AIS gap/jump) |
| Analytics | Full columns matching live processor output |
| Distinguish | `is_seeded = TRUE`; backend query: `WHERE NOT COALESCE(is_seeded, FALSE)` for real rows |
| Performance | ~5,000 rows/s; 500 vessels × 6 h ≈ 60 s |

## Historical Dashboard Inputs

The dashboard can also read optional Parquet seeds directly with DuckDB:

| Config | Purpose |
|---|---|
| `AIS_2024_PARQUET` | Aggregated AIS 2024 activity cells |
| `VESSELS_VN_PARQUET` | Vessel metadata for historical filters and joins |

These files are dashboard inputs, not processor-ingested live records.

## Dashboard Display Constraints

- Dashboard reads are display-only and must not write to DuckDB.
- Demo-live defaults should keep the initial PyDeck payload light: live vessel
  markers, maritime boundaries/restricted zones, and track/events are enabled;
  H3 density and historical AIS overlays are opt-in.
- FAO zone rendering is deferred by `context/RULES.md` and must not be part of
  the active dashboard render path unless that scope is explicitly reopened.
