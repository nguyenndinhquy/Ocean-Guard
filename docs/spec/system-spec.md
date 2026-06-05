# System Specification

> Purpose: Define the stable database schema and processing constraints.
> Use when: You are changing DuckDB tables, stored columns, or processor/dashboard contracts.

## Runtime Shape

Ocean Guard stores enriched AIS position records in DuckDB and uses those records for dashboard monitoring.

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
- H3 resolution: read from `processor-py/config.py`; target value is `9` after seed/config migration. Current code may still be `7` until that migration is implemented.
- Trip rollover: more than `TRIP_GAP_HOURS` without a vessel update.
- Behavior analytics use a 15-minute event-time history window in processor memory.
- Processor is the only writer; dashboard reads with `read_only=True`.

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
