# Dashboard State — `dashboard`

> Purpose: Record the current behavior of the Streamlit dashboard module.
> Use when: You are changing UI, queries, map layers, or dashboard data access.

Status: implemented. UX overhaul (UX-01→08) complete 2026-06-10. Violation history modal added and bug-fixed 2026-06-11. Plan-01–04 complete 2026-06-13: sidebar cleanup, map legend/layers, performance optimizations, dead-code removal.

## File Summary

| File | Summary |
|---|---|
| `dashboard/config.py` | Dashboard paths, status colors, restricted-zone H3 records (opacity alpha=18), historical Parquet inputs, and map constants. `_MAP_DISPLAY_RESOLUTION = 6` controls H3 coarsening for the map layer. |
| `dashboard/formatters.py` | Display helpers: `mmsi_to_vessel_reg()` generates deterministic VN vessel registration numbers from MMSI; `vessel_display_name()` prefers AIS name then falls back to registration number; `live_staleness_minutes()` returns minutes since last DB update for staleness banner. |
| `dashboard/main.py` | Streamlit entry point: page layout, sidebar, map orchestration. Auto-refresh always on (`st_autorefresh`). Staleness banner shown above map when data is > 5 min old. Map rendering is wrapped in `@st.fragment map_section()` — clicking a vessel triggers only a fragment re-run, not a full page reload. Calls the violation-history dialog while `modal_open_mmsi` is set; the dialog closes by clearing that key from inside the modal. No map source / timeline / historical_activity overlay. |
| `dashboard/styles.css` | All dashboard CSS: app chrome, sidebar, map viewport, shared components. Includes search overlay text-color fix, connection-status styles, and visible Streamlit multipage navigation. |
| `dashboard/sidebar.py` | Sidebar: one-column live controls (fleet overview + inline refresh, inline alert status/expanders, layer controls, status filter). Alert history renders a 5-row preview plus one modal-open button instead of 75 interactive cards. Footer shows connection status from `db_status`/`bundle_ok`. `render_sidebar(fleet_summary, db_status, bundle_ok, alert_data)`. |
| `dashboard/pages/1_Lich_su_Ngu_truong.py` | Streamlit multipage page for AIS 2024 historical fishing-ground analysis: quarter/custom date filters, vessel-class filter, fishing-only toggle, summary metrics, top-vessels table, and bar chart. |
| `dashboard/state.py` | Session state init. `STATUS_FILTER_MAP` has 4 entries: Tất cả / Đang hoạt động / Ngoài vùng EEZ / Vi phạm IUU. `hist_max_cells` hardcoded default 8000. `hist_quarter` default "Q4". Fragment-local keys: `layer_track_fragment`, `track_data_fragment`, `view_override_fragment`. Modal trigger key: `modal_open_mmsi`. Deferred flags `_request_track/_clear_selection/_disable_track` removed — obsolete. |
| `dashboard/vessel_panel.py` | Selected vessel overlay, map search, and violation-history dialog. Primary identifier is VN vessel registration number. Header shows status only (no raw MMSI). Technical details in 2 collapsed expanders: "Thông tin đăng ký" and "Phân tích hành vi". Trail toggle is 1 button; trail uses fragment-local state (`layer_track_fragment`, `track_data_fragment`). Action buttons call `st.rerun(scope="fragment")`. Map search writes `st.query_params["mmsi"]` and `view_override_fragment`. |
| `dashboard/queries.py` | DuckDB and Parquet query layer — all time-windowed live queries use event-time anchor (`MAX(timestamp)`) instead of `now()`. Includes `load_vessel_violations(mmsi, limit)` for modal event details. |
| `dashboard/data_loaders.py` | Streamlit-cached wrappers for geo/live/historical data. `load_vessels_prepared()` caches vessel + arrow list by `window_end` anchor (TTL 60 s); uses `_df_raw` prefix so `st.cache_data` does not hash the DataFrame. Modal-specific wrappers `load_vessel_trip()` and `load_vessel_violation_events()` cache per-vessel details for 30 seconds. |
| `dashboard/layers.py` | PyDeck layer builders. `prepare_vessel_data()` uses `itertuples(index=False)` + `getattr` (no `iterrows`). `build_h3_density_layer()` uses `value_counts()` instead of manual loop. All tooltips use vessel registration number. Includes `_BOUNDARY_STYLES` and `build_geo_line_layer_styled()` — used by `main.py` boundary loop. |
| `dashboard/geo_layers.py` | Geo boundary loading helpers for EEZ/FAO datasets. `FAO_DIR` and `build_fao_zone_paths` removed (plan-04) — 0 callers, FAO layer deferred. Only `build_geo_boundary_layers()` remains. Boundary line colors are softened for EEZ, territorial, contiguous, and internal-waters layers. |


Detailed feature documentation: `docs/implementation/dashboard-features.md`.

## Behavior

- Streamlit entrypoint: `dashboard/main.py`.
- Reads DuckDB in read-only mode.
- Uses retry logic around short DuckDB write locks.
- Auto-refreshes to show recent vessel positions.
- Demo-live defaults: vessel markers, maritime boundaries/restricted zones, and track/events enabled; H3 density disabled until user turns it on. Historical AIS analysis lives on the dedicated Streamlit page, not as a live-map sidebar layer.
- Separates query logic in `queries.py` and PyDeck layer construction in `layers.py`.
- FAO zone rendering is disabled in the active dashboard path because FAO layer / region selector work is deferred by `context/RULES.md`.

## UI Capabilities

- Latest vessel positions with standardised tooltip (vessel registration number e.g. `QNg-95739-TS`, status, speed, violation/outside-zone flags). Raw MMSI never exposed in UI.
- Vessel status styling (Underway / Fishing / IUU Suspect / Anchored / Outside Zone).
- **Alert section**: inline status banner in the one-column sidebar. Recent alerts open in an expanded section when present; alert history remains collapsed and renders only the first 5 rows plus one "Xem toàn bộ" button that opens the violation-history modal. Recent alert cards include vessel registration numbers, speed, timestamp, optional coordinates, a focus button that writes `st.query_params["mmsi"]`, and a history button that opens the modal.
- **Violation history modal**: two-column `st.dialog`; left side lists up to 75 violation-history vessels with search by registration number and an explicit "Đóng" button, right side shows selected vessel details plus recent violation/outside-zone events from `raw_vms`. Selecting another vessel reruns the modal without closing it.
- **Fleet overview** (expanded by default): Vi phạm | Đang khai thác | Đang hoạt động | Tổng tàu (Vi phạm top-left for Z-scan). Inline refresh button next to timestamp.
- **Layer controls**: Ranh giới & Vùng cấm / Mật độ H3 / Lộ trình & Sự kiện vùng. Vessel layer always on — no checkbox. The old `Ngư trường AIS 2024` live-map checkbox was removed from the sidebar because the live map no longer reads `layer_historical`.
- **Status filter radio**: 4 options — "Tất cả" / "Đang hoạt động" (Underway+Fishing) / "Ngoài vùng EEZ" (Outside Zone) / "Vi phạm IUU" (IUU Suspect).
- Auto-refresh always enabled. The sidebar no longer exposes an interval slider; `dashboard/main.py` still needs Claude follow-up to replace the legacy `autorefresh_secs` lookup with a fixed 60-second interval.
- Sidebar footer shows a green live status when the live bundle and DB status are healthy, or a red connection status with the DB error when unavailable.
- **Staleness banner**: `st.warning` above map when `live_staleness_minutes > 5`.
- Selected vessel detail panel: VN registration number, speed/heading/lat/lon, risk section (Mức rủi ro IUU + Trạng thái vùng + Hành vi), reason notes. Technical details in 2 collapsed expanders.
- Vessel routes/trip details with trail up to 300 historical points; 1 trail toggle button.
- Maritime boundary line layers (EEZ 200 nm, Territorial 12 nm, Contiguous 24 nm, Internal waters) from `data/geo/eez/`; each rendered with per-type width via `build_geo_line_layer_styled()`. TextLayer label "EEZ Việt Nam — 200 hải lý" always visible when EEZ boundary is shown.
- Restricted-zone H3 cell overlay from `data/seeds/restricted_zones_h3.json`. Display uses **res-6** coarsened cells; violation lookup uses full res-9 set.
- **Map selection via URL**: clicking a vessel sets `st.query_params["mmsi"]` — selection persists across page refresh. Fragment re-run on click keeps sidebar and data metrics stable.
- Historical AIS 2024: detailed top-vessel analysis lives in the dedicated `pages/1_Lich_su_Ngu_truong.py` page. No historical activity overlay on the live map.
- Fishing exploitation intensity layer: cells coloured/sized by `fishing_hours` from AIS 2024 Parquet.

## Map Layer Order (bottom → top)

1. `restricted_zones` — H3 restricted-zone overlay
2. Boundary lines — EEZ/territorial/contiguous/internal waters path layers (styled widths via `build_geo_line_layer_styled`)
3. `eez_label` — TextLayer label "EEZ Việt Nam — 200 hải lý" at lon=112.8, lat=14.5
4. `zone_events` — Live maritime-zone entry/exit alerts
5. `h3_density` — Fishing density H3 heatmap (available, off by default)
6. `selected_vessel_trail` / `selected_vessel_trail_points` — Selected vessel tracker
7. `vessels` — Live vessel markers
8. `vessel_ring` — Selected vessel highlight ring
9. `headings` — Heading arrow lines

## Data Sources

- Main DB: `data/db/ocean_guard.db`.
- Geo/zone assets: `data/geo/` and `data/seeds/`.
- Optional historical inputs: `data/seeds/Data_AIS_VN_2024_Filtered.parquet` and `data/seeds/Data_Vessels_VN_Filtered.parquet`.
