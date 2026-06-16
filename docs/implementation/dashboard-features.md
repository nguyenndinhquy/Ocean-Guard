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
- the H3 density layer has been **removed** from the live map (no longer available as a toggle);
- historical AIS overlays are not rendered on the live map — historical analysis lives on the dedicated `pages/1_Lich_su_Ngu_truong.py` page.

## 5. Sidebar Alerts Panel

The alert feed lives inside `_render_live_status()` — a `@st.fragment(run_every="60s")`
that self-loads cached data and refreshes in place (no full-page rerun). It is a single
**severity-grouped** feed, not three separate lists:

- recent distinct-MMSI alerts (~last 3 min) are bucketed into two groups under
  **color-coded text** headers (no emoji): **"Nghiêm trọng (N)"** (red — `violation`/`both`)
  and **"Cảnh báo (N)"** (orange — `outside_zone`);
- each group renders up to `_MAX_HOT_CARDS = 5` cards, with a `+N nữa` overflow note;
- every card is an icon-free clickable button (Vietnamese vessel registration number +
  `tốc độ · toạ độ · giờ`); severity is conveyed by the card's colored left border
  (`st-key-ogcard-<sev>-*` CSS), not icons. The whole card opens that vessel's history
  modal; a small `→` button focuses the vessel on the map (sets `st.query_params["mmsi"]`);
- empty state shows plain text "Không có vi phạm mới";
- a single CTA "**Lịch sử vi phạm (N tàu)**" is the only entry to the full searchable
  violation-history modal (the old per-card 📋 was merged away).

Source: `dashboard/sidebar.py::_render_alerts` + `_render_alert_card`; data via
`load_recent_alerts` / `load_violation_history`.

Purpose:

- identify suspected IUU activity quickly;
- distinguish outside-zone behavior from restricted-zone violations via severity grouping;
- support demo verification that geofence and water-mask detection are working.

## 6. Vessel Detail

When a vessel is selected, the detail panel shows (raw MMSI is **never** exposed — the
Vietnamese vessel registration number is the primary identifier):

- vessel registration number (e.g. `QNg-95739-TS`) + status (header shows status only);
- coordinates, speed, heading;
- risk section: IUU risk level, zone status, behavior, reason notes;
- technical details collapsed into 2 expanders — "Thông tin đăng ký" (registry metadata)
  and "Phân tích hành vi".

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
| Violation checking (`RESTRICTED_ZONE_CELLS`) | res-9 (~0.5 km) | full set | in-memory set only |
| Map display (`RESTRICTED_ZONE_RECORDS`) | res-6 (~3 km) | coarsened | small enough for WebSocket |

`_MAP_DISPLAY_RESOLUTION = 6` in `dashboard/config.py` controls the display resolution
(~7× fewer cells than res-7; still crisp at the dashboard's zoom 5–8).
`_load_zones()` coarsens each res-9 cell to its res-6 parent via `h3.cell_to_parent()`
and deduplicates before building `RESTRICTED_ZONE_RECORDS`. Display opacity is forced to
`RESTRICTED_ZONE_DISPLAY_ALPHA = 90` (overriding the too-faint ~55 JSON alpha) so zones
stay visible at full-region zoom. Sending all res-9 cells would exceed the Streamlit
200 MB WebSocket limit and crash the dashboard.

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

Historical analysis lives on the **dedicated Streamlit page** `pages/1_Lich_su_Ngu_truong.py`
(labeled "Lịch sử ngư trường" in the nav) — it is no longer a live-map overlay or a
sidebar section. It uses optional Parquet seed files:

- `Data_AIS_VN_2024_Filtered.parquet`
- `Data_Vessels_VN_Filtered.parquet`

Supported historical outputs:

- metadata summary;
- date-range / quarter summaries;
- top vessels by fishing hours;
- summary metrics + bar chart.

If Parquet files are missing, historical views degrade gracefully to empty results.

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
| Latest vessels + fleet summary + DB status | `dashboard/queries.py::load_live_dashboard_bundle` (returns `fleet` + `db` dicts) | DuckDB `raw_vms`, `vessels_registry` |
| Recent alerts (severity feed) | `dashboard/queries.py::load_recent_alerts` | DuckDB `raw_vms` (violation + outside_zone) |
| Violation history (modal) | `dashboard/queries.py::load_violation_history` | DuckDB `raw_vms` |
| Zone boundary events | `dashboard/queries.py::load_live_zone_events` | DuckDB `zone_events` |
| Sidebar alert rendering | `dashboard/sidebar.py::_render_alerts`, `_render_alert_card` | Cached alert rows self-loaded inside the `_render_live_status` fragment |
| Vessel trip | `dashboard/queries.py::load_vessel_trip` | DuckDB `raw_vms.trip_id` |
| Vessel trail | `dashboard/queries.py::load_vessel_trail` | DuckDB `raw_vms` |
| Per-vessel violations | `dashboard/queries.py::load_vessel_violations` | DuckDB `raw_vms` |
| Historical metadata | `dashboard/queries.py::load_historical_metadata` | AIS 2024 Parquet |
| Historical summary | `dashboard/queries.py::load_historical_summary` | AIS 2024 Parquet |
| Historical top vessels | `dashboard/queries.py::load_historical_top_vessels` | AIS 2024 + vessels Parquet |
| Restricted zones | `dashboard/config.py`, `dashboard/layers.py::build_restricted_zones_layer` | `restricted_zones_h3.json` |
| Map layers | `dashboard/layers.py` | Query DataFrames and zone records |

> Removed in the live refactor (do not reference): `load_active_violations`,
> `load_outside_zone_vessels`, `load_db_status` (folded into the bundle's `db` dict),
> `load_timeline_points` / `load_seed_timeline_points`, `load_historical_activity`,
> and `formatters.render_alert_rows`.

## 13. Known Limitations

- Dashboard is read-only; it does not write to DuckDB.
- Live views may be empty when the processor has not started or the DB has no rows.
- Historical views require local Parquet seed files.
- Geo boundary layers require local `data/geo/` files.
- Short DuckDB locks are expected while the processor writes batches.

## 14. Refresh Behavior, Event-Time Overview, And CSS

### 14.1 Auto-Refresh (fragment-scoped)

- Auto-refresh is **fragment-scoped**, not full-page. There is **no** top-level
  `st_autorefresh` and no interval slider/checkbox.
- The live map (`main.py::map_section`) and the sidebar status block
  (`sidebar.py::_render_live_status`) each carry `@st.fragment(run_every="60s")` and
  self-load cached data, so the 60s tick re-runs only those fragments — the map
  viewport is preserved across ticks.
- A manual `↺` refresh button (next to the fleet-overview timestamp) bumps
  `_cache_bust` to force a fresh load on demand.

### 14.2 Live Overview And Alerts — Event-Time Window

`queries.load_live_dashboard_bundle()` no longer uses `now()` (which can silently
return zero rows when DB data is older than wall-clock time or when `pytz` is
missing). Instead:

1. Fetch `anchor = MAX(timestamp)` from `raw_vms`.
2. Filter `timestamp >= anchor - INTERVAL '{N} minutes'`.
3. Deduplicate to one row per MMSI (latest), then count.

The same event-time anchor pattern is used by `load_recent_alerts()`,
`load_violation_history()`, and `load_live_zone_events()`.

`load_live_dashboard_bundle()` returns a `fleet` dict (counts incl. `outside_zone`,
window metadata) and a `db` dict (`ok`, `last_update`, `record_count`). If `total == 0`
and the DB file exists, a staleness/window warning is shown.

### 14.3 Sidebar Alert Rendering

Alert data is self-loaded (via cached wrappers `load_recent_alerts` /
`load_violation_history`) **inside** the `_render_live_status` fragment, then rendered by
`sidebar.py::_render_alerts` → `_render_alert_card`. Cards are icon-free Streamlit buttons;
severity is conveyed by colored group-header text and the card's colored left border
(CSS in `styles.css`, no `render_alert_rows` HTML helper).

### 14.4 CSS Separation

All dashboard CSS lives in `dashboard/styles.css`, organised into sections:
app chrome, sidebar layout, sidebar widgets, map viewport, form reset,
shared component classes, and the **multipage navigation** styling.

The auto-rendered Streamlit page list (`[data-testid="stSidebarNav"]`) is styled and
**relabeled in CSS** (no `st.navigation` refactor): a "Trang" group heading via `::before`,
hover/active states (`a[aria-current="page"]` gets an accent fill + left bar), and the
filename labels are replaced — `span[label="main"]` → "Bản đồ giám sát",
`span[label="Lich su Ngu truong"]` → "Lịch sử ngư trường" — via `font-size:0` + `::after`.
Caveat: adding/renaming a page requires a matching `::after` rule (or a migration to
`st.navigation()` with explicit `st.Page(title=...)`).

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

All four boundary types are rendered as explicit `PathLayer` lines (per-type widths) using
`layers.build_geo_line_layer_styled()`:

| Layer | Color | Source file |
|---|---|---|
| EEZ 200 nm | gold | `data/geo/eez/eez_v12.gpkg` |
| Territorial 12 nm | cyan | `data/geo/eez/eez_12nm_v4.gpkg` |
| Contiguous 24 nm | light green | `data/geo/eez/eez_24nm_v4.gpkg` |
| Internal waters | light blue | `data/geo/eez/eez_internal_waters_v4.gpkg` |

Boundary lines render before vessel markers so they don't occlude vessel dots. Boundaries
and the restricted-zone H3 overlay are toggled together by the single
"Ranh giới & Vùng cấm" checkbox (`layer_boundaries_and_zones`). Files missing from
`data/geo/` degrade gracefully — the layer is simply skipped.

### 16.2 Vessel Hover Tooltip

Standardised tooltip fields for every vessel marker (raw MMSI is never shown —
`tooltip_title` uses the vessel registration number from `mmsi_to_vessel_reg`):

- `tooltip_title`: `{vessel_reg} · {status}`
- `tooltip_line1`: `Tốc độ: {speed} kn  H3: {h3_index}`
- `tooltip_line2`: violation/outside-zone flag string (`Bình thường` when clean)
- `tooltip_time`: ISO timestamp

### 16.3 Selected Vessel Detail Panel

The detail overlay (`vessel_panel.py`) shows (no raw MMSI):

- vessel registration number + status badge (header is status-only)
- Speed, heading, position (lat/lon, 4 dp)
- Risk section: IUU risk level + zone status + behavior + reason notes
- Technical details collapsed into 2 expanders: "Thông tin đăng ký" (registration number,
  vessel class, call sign, length, engine power, tonnage, draught, destination, last update)
  and "Phân tích hành vi" (fishing score + confidence metrics). Both render their fields as
  styled `og-info-row`s (label-left / value-right) for visual consistency with the rest of
  the card, and the expander chrome is themed to the light frosted card. Raw MMSI is **not**
  listed in the registry expander.
- 1 trail toggle button (fragment-local state)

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

### 16.6 Quarter Filter (historical page)

The quarter preset selector lives on the dedicated `pages/1_Lich_su_Ngu_truong.py` page
(no longer in the live-map sidebar):

- Quarters: `Q1` (Jan–Mar), `Q2` (Apr–Jun), `Q3` (Jul–Sep), `Q4` (Oct–Dec), plus a custom
  date range.
- Selecting a quarter sets the effective date range automatically (clamped to dataset bounds);
  `Custom` shows the manual date picker.
- The page also offers a vessel-class filter, a fishing-only toggle, summary metrics, a
  top-vessels table, and a bar chart.
- As a separate Streamlit entry point the page injects `styles.css` itself (via
  `load_css("styles.css")` right after `set_page_config`) so it shares the main dashboard's
  theming (fonts, sidebar, metric cards) instead of falling back to default Streamlit chrome.

### 16.7 Code Mapping for New Features

| Feature | Code |
|---|---|
| Boundary line layer builder | `dashboard/layers.py::build_geo_line_layer` |
| All boundary data loader | `dashboard/data_loaders.py::load_all_boundary_layers` |
| Vessel tooltip standardisation | `dashboard/layers.py::prepare_vessel_data` |
| Quarter preset UI | `dashboard/sidebar.py::render_sidebar` (AIS 2024 HISTORY section) |
| Trail limit 300 | `dashboard/queries.py::load_vessel_trail` |
