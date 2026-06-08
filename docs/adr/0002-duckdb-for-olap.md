# ADR 0002: DuckDB for Local OLAP Storage

> Purpose: Record why Ocean Guard uses DuckDB as the main local analytical store.
> Use when: Discussing database choices, storage scope, or DuckDB trade-offs.

**Status:** ACCEPTED
**Date:** 2026-05-25

## Context

Ocean Guard stores AIS/VMS telemetry for dashboard analytics on a single development machine. The system needs fast local reads for latest-vessel queries, trip views, violation panels, and historical summaries, without requiring a separate database server.

PostgreSQL or another server database would add setup and operational overhead that is not needed for the current single-node graduation-project scope.

## Decision

Use DuckDB as the primary local analytics database.

- Store the runtime DB at `data/db/ocean_guard.db`.
- Let `processor-py` be the only writer.
- Let `dashboard` read with `read_only=True`.
- Keep processor writes short-lived: open connection, insert batch, close connection.

## Consequences

- Positive: Simple setup with no database service to install or manage.
- Positive: Columnar storage fits dashboard-style analytical queries.
- Positive: The project remains easy to run locally for demo and thesis evaluation.
- Trade-off: DuckDB is not a multi-writer production database; write access must be serialized and short-lived.
