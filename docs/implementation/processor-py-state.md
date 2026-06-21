# Processor State — `processor-py`

> Purpose: Record the current behavior of the Python ingest/transform/storage module.
> Use when: You are changing or reviewing `processor-py/`.

Status: implemented. Last updated: 2026-06-16

## File Summary

| File | Summary |
|---|---|
| `processor-py/config.py` | Central runtime config: TCP host/port, DuckDB path, seed paths, batch size, H3 resolution, restricted zones, water cells, trip gap. |
| `processor-py/geo_utils.py` | Shared geospatial helpers: `as_float`, `parse_ts`, `haversine_nm`, `project_position`, `bearing_deg`, `valid_lat_lon`. Used by `behavior.py`, `location.py`, `transformer.py`. |
| `processor-py/run_ingest.py` | Entry point that wires config, transformer, writer, and TCP ingestor together. |
| `processor-py/ingestor.py` | TCP server: accepts clients, reads NDJSON, batches records, handles timeout flush, and serializes transform/write. |
| `processor-py/transformer.py` | Polars transform layer: validates position reports, computes H3, flags violation/outside-zone, assigns trip IDs. |
| `processor-py/behavior.py` | Fishing behavior inference from a 15-minute movement window. |
| `processor-py/location.py` | Trusted location estimator and AIS anomaly detector. |
| `processor-py/storage.py` | DuckDB writer: creates/migrates schema and inserts batch DataFrames into `raw_vms`. |
| `processor-py/reset_db.py` | Maintenance script to recreate local DuckDB schema and seed required tables. |
| `processor-py/init_vessels_registry.py` | Imports vessel registry seed data into `vessels_registry`. |
| `processor-py/debug_socket.py` | Local debugging helper for socket/ingest testing. |

## Behavior

- Listens on `0.0.0.0:5000`.
- Handles multiple TCP clients with one daemon thread per connection.
- Reads UTF-8 NDJSON, including a final JSON tail without newline when the socket closes.
- Flushes batches by size or idle timeout.
- Serializes transform/write through `_flush_lock` to avoid shared-state and DuckDB writer races.

## Transform Pipeline

1. Keep only position reports: `msg_type` 1 and 18.
2. Cast required fields with non-strict conversion.
3. Drop invalid rows instead of failing the full batch.
4. Compute `h3_index` using `config.H3_RESOLUTION`.
5. Set `in_restricted_zone = h3_index IN RESTRICTED_ZONES` (intermediate column, not persisted).
6. Set `is_outside_zone` by water-mask/restricted-zone membership.
7. Assign `trip_id` with `config.TRIP_GAP_HOURS`.
8. Infer activity state and fishing score from recent movement history.
9. Recompute fishing-aware `is_violation`: `(nav_status == 7 OR activity_state == "suspected_fishing") AND in_restricted_zone`.
10. Estimate trusted location and position quality.
11. Compute H3 maritime risk level and Vietnamese display labels.

Current config values:

- `BATCH_SIZE = 100`
- `BATCH_TIMEOUT_SECS = 5`
- `H3_RESOLUTION = 9`
- `TRIP_GAP_HOURS = 6`

## Storage

- DuckDB path comes from `config.DB_PATH`.
- `raw_vms`, `vessels_registry`, `vessel_static`, and `zone_events` are created automatically.
- The writer inserts only columns shared by the DataFrame and table schema.
- Connections are opened, used, and closed per batch.
- Analytics columns are migrated automatically on older DB files.
- `is_seeded BOOLEAN DEFAULT FALSE` is part of the schema. Processor never writes this column
  (rows default to `FALSE`). Only `scripts/seed_history.py` sets it to `TRUE`.

## Environment Variables

| Variable | Default | Accepted values | Description |
|---|---|---|---|
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` | Verbosity cho console + file log. Case-insensitive. Giá trị không hợp lệ fallback về `INFO`. |
| `AUTO_SEED` | `1` | `1`/`true`/`yes`/`on` hoặc `0`/`false`/`no`/`off` | Chạy `scripts/seed_history.py` trước khi listen TCP. Default bật (giữ demo); `AUTO_SEED=0` để bỏ qua. |

Log output targets:
- **Console** — `stdout`, format: `YYYY-MM-DD HH:MM:SS [LEVEL] module — message`
- **File** — `logs/processor/processor.log` (thư mục tạo tự động nếu chưa có)

Ví dụ:
```bash
LOG_LEVEL=DEBUG python run_ingest.py    # chi tiết từng batch
LOG_LEVEL=WARNING python run_ingest.py  # chỉ warning trở lên
```

## Related Script: `scripts/seed_history.py`

Offline historical data generator. Writes to `raw_vms` with `is_seeded = TRUE`.
Calls `DuckDBWriter(db_path).init_schema()` to ensure schema consistency before seeding.
Also backfills any `is_seeded IS NULL` rows (rows written before this column was added) to
`FALSE` so backend separation queries always work correctly.

See `docs/spec/system-spec.md` → Seed History Script section for full CLI and behavior.
