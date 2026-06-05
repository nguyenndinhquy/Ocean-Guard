# Processor State — `processor-py`

> Purpose: Record the current behavior of the Python ingest/transform/storage module.
> Use when: You are changing or reviewing `processor-py/`.

Status: implemented.

## File Summary

| File | Summary |
|---|---|
| `processor-py/config.py` | Central runtime config: TCP host/port, DuckDB path, seed paths, batch size, H3 resolution, restricted zones, water cells, trip gap. |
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
5. Set `is_violation` by restricted-zone membership.
6. Set `is_outside_zone` by water-mask/restricted-zone membership.
7. Assign `trip_id` with `config.TRIP_GAP_HOURS`.
8. Infer activity state and fishing score from recent movement history.
9. Estimate trusted location and position quality.
10. Compute H3 maritime risk level and Vietnamese display labels.

Owner target: `is_violation` should become fishing-aware, meaning the vessel is fishing or suspected fishing inside a restricted zone. The line above records the current implementation state until code is updated.

Current config values:

- `BATCH_SIZE = 100`
- `BATCH_TIMEOUT_SECS = 5`
- `H3_RESOLUTION = 9`
- `TRIP_GAP_HOURS = 6`

## Storage

- DuckDB path comes from `config.DB_PATH`.
- `raw_vms` and `vessels_registry` are created automatically.
- The writer inserts only columns shared by the DataFrame and table schema.
- Connections are opened, used, and closed per batch.
- Analytics columns are migrated automatically on older DB files.
