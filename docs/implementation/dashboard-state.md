# Dashboard State — `dashboard`

> Purpose: Record the current behavior of the Streamlit dashboard module.
> Use when: You are changing UI, queries, map layers, or dashboard data access.

Status: implemented. Browser smoke verified 2026-06-06.

## File Summary

| File | Summary |
|---|---|
| `dashboard/config.py` | Dashboard paths, status colors, restricted-zone H3 records, historical Parquet inputs, and map constants. `_MAP_DISPLAY_RESOLUTION = 7` controls H3 coarsening for the map layer (violation checks stay at res-9). |
| `dashboard/main.py` | Streamlit entry point: page layout, controls, sidebar, map orchestration, live/historical mode wiring. CSS loaded from `styles.css` via `_load_css()`. |
| `dashboard/styles.css` | All dashboard CSS: app chrome, sidebar layout, sidebar widgets, map viewport, shared component classes. |
| `dashboard/queries.py` | DuckDB and Parquet query layer — all time-windowed live queries use event-time anchor (`MAX(timestamp)`) instead of `now()`. |
| `dashboard/layers.py` | PyDeck layer builders and data preparation for vessels, arrows, trails, restricted zones, and historical activity cells. |
| `dashboard/geo_layers.py` | Geo boundary loading helpers for EEZ/FAO datasets. |
| `dashboard/zones.py` | Maritime zone definitions and H3 zone/coverage helpers used by dashboard map layers. |

Detailed feature documentation: `docs/implementation/dashboard-features.md`.

## Behavior

- Streamlit entrypoint: `dashboard/main.py`.
- Reads DuckDB in read-only mode.
- Uses retry logic around short DuckDB write locks.
- Auto-refreshes to show recent vessel positions.
- Demo-live defaults keep the first render light: vessel markers, maritime
  boundaries/restricted zones, and track/events are enabled; H3 density and
  historical AIS overlays are disabled until the user turns them on.
- Separates query logic in `queries.py` and PyDeck layer construction in `layers.py`.
- FAO zone rendering is disabled in the active dashboard path because FAO layer /
  region selector work is deferred by `context/RULES.md`.

## UI Capabilities

- Latest vessel positions with standardised tooltip (MMSI, status, speed, H3, violation/outside-zone flags).
- Vessel status styling (Underway / Fishing / IUU Suspect / Anchored / Outside Zone).
- Selected vessel detail panel: position, H3 index, violation/outside-zone flags (colour-coded), registry metadata.
- Vessel routes/trip details with trail up to 300 historical points; violation points coloured red.
- **Alert panel — "Vừa phát hiện"**: 3–5 most recently active violating vessels (last 3 minutes from MAX timestamp), combining `is_violation` and `is_outside_zone` with `alert_type` badge (🔴 Vi phạm IUU / 🟡 Ngoài vùng EEZ).
- **Alert panel — "Lịch sử (N cảnh báo)"**: collapsible expander showing up to 75 distinct MMSI entries (one per vessel, most-recent violation timestamp), for credibility in demos.
- Outside-zone vessel panel (legacy, kept for backward compatibility).
- Maritime boundary line layers (EEZ 200 nm, Territorial 12 nm, Contiguous 24 nm, Internal waters) from `data/geo/eez/`.
- Restricted-zone H3 cell overlay from `data/seeds/restricted_zones_h3.json`.
  Display uses **res-7** coarsened cells (`_MAP_DISPLAY_RESOLUTION`); violation set lookup
  uses the full res-9 set (`RESTRICTED_ZONE_CELLS`). See §8 in `dashboard-features.md`.
- Historical AIS 2024 summaries, activity cells, top vessels, and timeline points when Parquet seeds exist.
- Quarter filter (Q1–Q4 presets) for historical AIS data; custom date range also available.
- Fishing exploitation intensity layer: cells coloured/sized by `fishing_hours` from AIS 2024 Parquet.
- The alert expander is open by default for live monitoring; the filter expander
  is collapsed by default.

## Map Layer Order (bottom → top)

1. `fishing_grounds` — H3 hex zone fill (UNCLOS maritime zones)
2. `restricted_zones` — H3 restricted-zone overlay
3. `historical_activity` — AIS 2024 exploitation cells
4. Boundary lines — EEZ/territorial/contiguous/internal waters path layers
5. `zone_events` — Live maritime-zone entry/exit alerts
6. `h3_density` — Fishing density H3 heatmap (available, off by default)
7. `timeline_path` / `timeline_points` — Live timeline or AIS 2024 seed playback
8. `selected_vessel_trail` / `selected_vessel_trail_points` — Selected vessel tracker
9. `vessels` — Live vessel markers
10. `vessel_ring` — Selected vessel highlight ring
11. `headings` — Heading arrow lines

## Data Sources

- Main DB: `data/db/ocean_guard.db`.
- Geo/zone assets: `data/geo/` and `data/seeds/`.
- Optional historical inputs: `data/seeds/Data_AIS_VN_2024_Filtered.parquet` and `data/seeds/Data_Vessels_VN_Filtered.parquet`.
