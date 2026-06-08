# ADR 0004: H3 Spatial Indexing Over PostGIS

> Purpose: Record why Ocean Guard uses H3 cells for geofence checks instead of PostGIS.
> Use when: Discussing spatial indexing, geofencing, H3 resolution, or PostGIS scope.

**Status:** ACCEPTED
**Date:** 2026-05-25

## Context

The processor must decide whether each vessel position is inside a restricted or monitored maritime area. A full PostGIS stack would support general spatial queries, but it would also add a database server and operational complexity.

The current runtime only needs fast membership checks for pre-defined maritime masks.

## Decision

Use H3 cells and Python `set` membership for runtime geofencing.

- Convert each vessel coordinate to an H3 cell in `processor-py`.
- Load restricted-zone and water-mask cells from JSON seed files.
- Compute flags with set membership, such as `h3_index in RESTRICTED_ZONES`.
- Keep the active H3 resolution in `processor-py/config.py` and aligned with generated seed data.

## Consequences

- Positive: O(1) membership checks fit real-time ingest better than repeated polygon checks.
- Positive: No PostGIS server is required for the active project scope.
- Positive: H3 masks can be generated once and loaded quickly.
- Trade-off: Boundary accuracy depends on the chosen H3 resolution, so processor, dashboard, and seed files must stay consistent.
