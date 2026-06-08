# Dashboard Features — Ocean Guard

> Purpose: Describe the Streamlit dashboard features, data sources, and code mapping.
> Use when: Updating dashboard UI, rewriting feature descriptions, preparing demos, or checking where dashboard data comes from.

## 1. Dashboard Overview

The dashboard is the monitoring UI for Ocean Guard. It shows near real-time vessel positions, vessel status, restricted zones, compliance alerts, trip details, and historical AIS 2024 activity when Parquet seed files are available.

Main technologies:

- Streamlit for UI.
- PyDeck for map visualization.
- DuckDB for live analytical queries.
- pandas DataFrames for dashboard rendering compatibility.

## 2. Dashboard Data Flow

| Data type | Source | Used for |
|---|---|---|
| Live vessel data | `data/db/ocean_guard.db` | Latest positions, fleet summary, violations, trips, trails |
| Vessel registry | DuckDB `vessels_registry` | Vessel class, length, engine, tonnage, activity metadata |
| Restricted zones | `data/seeds/restricted_zones_h3.json` | H3 restricted-zone map layer |
| Geo boundaries | `data/geo/` | Maritime boundary layers when available |
| Historical AIS | `data/seeds/Data_AIS_VN_2024_Filtered.parquet` | Historical activity summaries and map cells |
| Historical vessel metadata | `data/seeds/Data_Vessels_VN_Filtered.parquet` | Historical vessel-class filters and joins |

## 3. Live Overview

Shows the current fleet status over a recent time window:

- total vessels;
- active vessels;
- fishing vessels;
- vessels marked as violation;
- latest update timestamp.

## 4. Live Vessel Map

Displays the latest known position for each vessel.

Vessel status labels:

- `Underway`
- `Fishing`
- `IUU Suspect`
- `Anchored`
- `Outside Zone`

The map also renders heading arrows when heading data is available.

Demo-live defaults prioritise first-render speed:

- vessel markers are enabled;
- maritime boundaries and restricted zones are enabled;
- track/events are enabled;
- H3 density is available but disabled by default;
- historical AIS overlays are disabled by default.

## 5. Sidebar Alerts Panel

The sidebar alert expander is open by default and groups three compact operator lists:

- active violations from `raw_vms.is_violation = TRUE` in the latest 10-minute event-time window;
- outside-zone vessels from `raw_vms.is_outside_zone = TRUE` in the latest 10-minute event-time window;
- recent maritime-zone boundary events from `zone_events` in the latest 1-hour event-time window.

Each list renders the same row format: MMSI, event detail, and timestamp.

Purpose:

- identify suspected IUU activity quickly;
- distinguish outside-zone behavior from restricted-zone violations;
- show recent zone entries/exits without opening a separate view;
- support demo verification that geofence and water-mask detection are working.

## 6. Vessel Detail

When a vessel is selected, the dashboard can show:

- MMSI;
- coordinates;
- speed;
- heading;
- navigation status;
- H3 index;
- vessel registry metadata when available.

## 7. Vessel Trip And Trail

Trip/trail views show:

- current `trip_id`;
- trip start/end timestamps;
- number of points in the current trip;
- number of violation points in the trip;
- recent vessel trail on the map.

## 8. Restricted Zone Layer

Restricted zones are rendered from `data/seeds/restricted_zones_h3.json` as a
`H3HexagonLayer` in `layers.py → build_restricted_zones_layer()`.

**Two separate resolutions are used:**

| Purpose | Resolution | Cell count | Size |
|---------|-----------|-----------|------|
| Violation checking (`RESTRICTED_ZONE_CELLS`) | res-9 (~0.5 km) | ~1.85 M | in-memory set only |
| Map display (`RESTRICTED_ZONE_RECORDS`) | res-7 (~1.2 km) | ~38 K | ~7.3 MB over WebSocket |

`_MAP_DISPLAY_RESOLUTION = 7` in `dashboard/config.py` controls the display resolution.
`_load_zones()` coarsens each res-9 cell to its res-7 parent via `h3.cell_to_parent()`
and deduplicates before building `RESTRICTED_ZONE_RECORDS`. Sending all 1.85 M res-9
cells would produce ~352 MB — exceeding the Streamlit 200 MB WebSocket limit and
crashing the dashboard.

This layer helps compare live vessel positions with the compliance geofence used by
the processor.

## 9. Maritime Boundary / Geo Layers

Boundary layers use files under `data/geo/` when available.

Typical examples:

- EEZ boundaries;
- maritime boundary overlays.

These files are large and should remain local-only.

FAO zone rendering is not part of the active dashboard path because FAO layer /
region selector work is deferred by `context/RULES.md`.

## 10. Historical AIS 2024 View

Historical views use optional Parquet seed files:

- `Data_AIS_VN_2024_Filtered.parquet`
- `Data_Vessels_VN_Filtered.parquet`

Supported historical outputs:

- metadata summary;
- activity cells;
- date-range summaries;
- top vessels by fishing hours;
- timeline points.

If Parquet files are missing, historical views should degrade gracefully to empty results.

## 11. Data / DB Status

The dashboard can report:

- whether DuckDB exists;
- database file size;
- total record count;
- latest live timestamp;
- query or lock errors.

DuckDB is read with retry handling because the processor may briefly lock the DB during batch writes.

## 12. Feature To Code Map

| Feature | Code | Data source |
|---|---|---|
| Latest vessels + fleet summary | `dashboard/queries.py::load_live_dashboard_bundle` | DuckDB `raw_vms`, `vessels_registry` |
| Active violations | `dashboard/queries.py::load_active_violations` | DuckDB `raw_vms.is_violation` |
| Outside zone | `dashboard/queries.py::load_outside_zone_vessels` | DuckDB `raw_vms.is_outside_zone` |
| Zone boundary events | `dashboard/queries.py::load_live_zone_events` | DuckDB `zone_events` |
| Sidebar alert rendering | `dashboard/sidebar.py::_render_alerts`, `dashboard/formatters.py::render_alert_rows` | Cached alert rows loaded before sidebar render |
| Vessel trip | `dashboard/queries.py::load_vessel_trip` | DuckDB `raw_vms.trip_id` |
| Vessel trail | `dashboard/queries.py::load_vessel_trail` | DuckDB `raw_vms` |
| DB status | `dashboard/queries.py::load_db_status` | DuckDB file and `raw_vms` |
| Live timeline | `dashboard/queries.py::load_timeline_points` | DuckDB `raw_vms` |
| Historical metadata | `dashboard/queries.py::load_historical_metadata` | AIS 2024 Parquet |
| Historical summary | `dashboard/queries.py::load_historical_summary` | AIS 2024 Parquet |
| Historical activity | `dashboard/queries.py::load_historical_activity` | AIS 2024 Parquet |
| Historical top vessels | `dashboard/queries.py::load_historical_top_vessels` | AIS 2024 + vessels Parquet |
| Historical timeline | `dashboard/queries.py::load_seed_timeline_points` | AIS 2024 Parquet |
| Restricted zones | `dashboard/config.py`, `dashboard/layers.py` | `restricted_zones_h3.json` |
| Map layers | `dashboard/layers.py` | Query DataFrames and zone records |

## 13. Known Limitations

- Dashboard is read-only; it does not write to DuckDB.
- Live views may be empty when the processor has not started or the DB has no rows.
- Historical views require local Parquet seed files.
- Geo boundary layers require local `data/geo/` files.
- Short DuckDB locks are expected while the processor writes batches.

## 14. Refresh Behavior, Event-Time Overview, And CSS

### 14.1 Auto-Refresh

- Auto-refresh is **off by default**.
- A one-time migration key `_refresh_migrated_v2` in session state resets
  `live_autorefresh = False` once per browser session, clearing stale state from
  older page loads.
- User enables it explicitly via the "Live auto-refresh" checkbox in FILTERS.
- Manual refresh button always available.

### 14.2 Live Overview And Alerts — Event-Time Window

`queries.load_live_dashboard_bundle()` no longer uses `now()` (which can silently
return zero rows when DB data is older than wall-clock time or when `pytz` is
missing). Instead:

1. Fetch `anchor = MAX(timestamp)` from `raw_vms`.
2. Filter `timestamp >= anchor - INTERVAL '{N} minutes'`.
3. Deduplicate to one row per MMSI (latest), then count.

Same event-time anchor pattern is used by `load_active_violations()`,
`load_outside_zone_vessels()`, and `load_live_zone_events()`.

`load_live_dashboard_bundle()` returns fleet keys including `window_start`, `window_end`,
`mode="event_time"`. The sidebar shows these as captions. If `total == 0` and
the DB file exists, a warning is shown explaining the window mismatch.

### 14.3 Sidebar Alert Rendering

Alert data is loaded through cached query wrappers before `render_sidebar()` is
called. The sidebar only renders UI/session state and delegates repeated alert
row HTML to `dashboard/formatters.py::render_alert_rows`.

### 14.4 CSS Separation

All dashboard CSS lives in `dashboard/styles.css`, organised into sections:
app chrome, sidebar layout, sidebar widgets, map viewport, form reset,
shared component classes.

`dashboard/main.py` loads it with:
```python
def _load_css(filename: str) -> None: ...
_load_css("styles.css")
```

If `styles.css` is missing the dashboard degrades gracefully (unstyled but functional).

## 15. Update Rules

When dashboard behavior changes:

- update this file for feature-level UI changes;
- update `docs/implementation/dashboard-state.md` for high-level implementation state changes;
- update `docs/spec/system-spec.md` for schema/query-contract changes;
- update `docs/ai/project-map.md` when a data source or code mapping changes.

## 16. Map Enhancements (Implemented)

### 16.1 Maritime Boundary Line Layers

All four boundary types are now rendered as explicit `PathLayer` lines using `layers.build_geo_line_layer()`:

| Layer | Color | Source file |
|---|---|---|
| EEZ 200 nm | gold | `data/geo/eez/eez_v12.gpkg` |
| Territorial 12 nm | cyan | `data/geo/eez/eez_12nm_v4.gpkg` |
| Contiguous 24 nm | light green | `data/geo/eez/eez_24nm_v4.gpkg` |
| Internal waters | light blue | `data/geo/eez/eez_internal_waters_v4.gpkg` |

Boundary lines render before vessel markers so they don't occlude vessel dots.
H3 zone fills remain available as optional overlays (`layer_boundaries` toggle).
Files missing from `data/geo/` degrade gracefully — the layer is simply skipped.

### 16.2 Vessel Hover Tooltip

Standardised tooltip fields for every vessel marker:

- `tooltip_title`: `MMSI {mmsi} · {status}`
- `tooltip_line1`: `Tốc độ: {speed} kn  H3: {h3_index}`
- `tooltip_line2`: violation/outside-zone flag string (`Bình thường` when clean)
- `tooltip_time`: ISO timestamp

### 16.3 Selected Vessel Detail Panel

The sidebar panel now shows:

- MMSI, Speed, Nav status
- Position (lat/lon, 4 dp)
- H3 index
- Violation flag (red when active)
- Outside zone flag (purple when active)
- Last seen timestamp
- Registry metadata when available (type, length, engine, tonnage, hours)
- Status badge

### 16.4 Selected Vessel History Tracker

Trail upgraded:

- Default trail limit raised to 300 points (`queries.load_vessel_trail` default `limit=300`).
- Trail dots (`build_trail_points_layer`): radius 2 200 m, min 3 px, max 8 px, white outline.
- Violation points are red, normal points are blue, alpha fades oldest → newest.
- Path line rendered for all trail points; red when any violation, blue otherwise.

### 16.5 Exploitation / Fishing Activity Layer

Existing `build_historical_activity_layer()` renders cells coloured by `fishing_hours` intensity:

- Orange–red (`#D85A30` family) for cells with fishing hours.
- Blue (`#37CCEA` family) for cells with general AIS hours but no fishing.
- Cell radius scales with square-root of hours (3 500 m minimum, 18 000 m maximum).

### 16.6 Quarter Filter + Timeline

Quarter preset selector added to AIS 2024 HISTORY sidebar section:

- Buttons: `Q1` (Jan–Mar), `Q2` (Apr–Jun), `Q3` (Jul–Sep), `Q4` (Oct–Dec), `Custom`.
- Selecting a quarter sets the effective date range automatically (clamped to dataset bounds).
- `Custom` shows the manual date picker (existing behaviour).
- Effective dates stored in `hist_effective_start` / `hist_effective_end` session keys and consumed by the main body's `_load_historical_activity` and `_load_historical_top_vessels` calls.

### 16.7 Code Mapping for New Features

| Feature | Code |
|---|---|
| Boundary line layer builder | `dashboard/layers.py::build_geo_line_layer` |
| All boundary data loader | `dashboard/data_loaders.py::load_all_boundary_layers` |
| Vessel tooltip standardisation | `dashboard/layers.py::prepare_vessel_data` |
| Quarter preset UI | `dashboard/sidebar.py::render_sidebar` (AIS 2024 HISTORY section) |
| Trail limit 300 | `dashboard/queries.py::load_vessel_trail` |
