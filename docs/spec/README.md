# Specification Index

> Purpose: Index stable contracts under `docs/spec`.
> Use when: You need to decide which spec owns a schema, protocol, or business rule.

## Files In This Folder

| File | Owns | Read when |
|---|---|---|
| `system-spec.md` | DuckDB schema, stored columns, processor/dashboard data contract, historical Parquet inputs | Changing storage, DB queries, dashboard contracts, or processor output columns |
| `wire-protocol.md` | TCP transport, NDJSON framing, AIS message types, field validation for socket ingest | Changing simulator messages, parser behavior, or network framing |
| `compliance-rules.md` | Geofencing flags, fishing semantics, trip segmentation intent | Changing violation logic, outside-zone logic, or compliance labels |

## Source-Of-Truth Rule

- `docs/spec/` defines intended contracts.
- `docs/implementation/` records what the code currently does.
- If implementation intentionally differs from spec, update both files and explain the reason.
