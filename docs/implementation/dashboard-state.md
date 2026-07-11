# Dashboard State — `dashboard`

> Purpose: Record the current behavior of the Streamlit dashboard module.
> Use when: You are changing UI, queries, map layers, or dashboard data access.

Status: implemented. UX overhaul (UX-01→08) complete 2026-06-10. Violation history modal added and bug-fixed 2026-06-11. Plan-01–04 complete 2026-06-13: sidebar cleanup, map legend/layers, performance optimizations, dead-code removal.

## File Summary

| File | Summary |
|---|---|
| `dashboard/config.py` | Dashboard paths, status colors, restricted-zone H3 records, historical Parquet inputs, and map constants. `RESTRICTED_ZONE_DISPLAY_ALPHA = 90` overrides the (too-faint ~55) JSON alpha so restricted zones stay visible at full-region zoom. `_MAP_DISPLAY_RESOLUTION = 6` controls H3 coarsening for the map layer. Trail label constants: `TRAIL_LABEL_MAX=24`, `TRAIL_LABEL_SIZE`, `TRAIL_LABEL_COLOR`, `TRAIL_LABEL_OFFSET_Y`. |
| `dashboard/formatters.py` | Display helpers: `mmsi_to_vessel_reg()` generates deterministic VN vessel registration numbers from MMSI; `vessel_display_name()` prefers AIS name then falls back to registration number; `live_staleness_minutes()` returns minutes since last DB update for staleness banner. |
| `dashboard/main.py` | Streamlit entry point: page layout, sidebar, map orchestration. **No top-level `st_autorefresh`** — live refresh is owned by two `@st.fragment(run_every="60s")` fragments (map + sidebar status) that self-load cached data, so the 60s tick re-runs only those fragments, not the whole page. `map_section()` takes no args and self-loads `load_live_bundle` / `load_vessels_prepared` / `load_live_zone_events` / `load_all_boundary_layers`. When track is on: solo selected vessel, trail path/points/time labels, hide arrows + zone events, one-shot fit via `track_fit_pending`. Viewport is preserved across ticks: `view_override_fragment` is consume-and-cleared after one apply, `_vs` stays value-stable, and `st.pydeck_chart(..., key="live_map_deck")` keeps the deck.gl canvas mounted. Top-level still loads vessels + violation_history for the search bar + modal. Staleness banner shown above map when data is > 5 min old. Calls the violation-history dialog while `modal_open_mmsi` is set. |
| `dashboard/styles.css` | All dashboard CSS: app chrome, sidebar, map viewport, shared components. Includes search overlay text-color fix, connection-status styles, and the **styled + relabeled multipage navigation** (the auto Streamlit page list under a "Trang" heading; filename labels are replaced via CSS `::after` → "Bản đồ giám sát" / "Lịch sử ngư trường", with active/hover states — no page icons). **Floating map-search overlay** (`st-key-map_search_overlay`) docks left when the selected-vessel panel is open (`section[data-testid="stMain"]:has(...)` + `.block-container:has(...)` so it survives the fragment refactor), width `min(560px, calc(100% - 430px))` to clear the 380px panel; its inner `stHorizontalBlock` uses `flex-wrap` + per-column `flex: 1 1 150px` so controls **reflow to extra rows instead of crushing**, the toggle label is `nowrap`, and a `@media (max-width:900px)` rule makes the bar full-width when the panel docks to the bottom. |
| `dashboard/sidebar.py` | Sidebar: one-column live controls. `render_sidebar(fleet_summary, db_status, bundle_ok)` — fleet overview + alert feed live inside `_render_live_status()`, a `@st.fragment(run_every="60s")` that self-loads fleet/alerts and refreshes without a full-page rerun. Alert feed is grouped by severity (Nghiêm trọng = violation/both, Cảnh báo = outside_zone) with a per-bucket header whose **text color** carries severity (red/orange — no emoji) and ≤5 hot cards; each card is a clickable button (whole card opens that vessel's history modal) with a small `→` map-focus button. Cards are icon-free text (title + biển số · tốc độ · toạ độ · giờ); severity shows via the colored left border. The per-card 📋 button is gone — a single CTA "Lịch sử vi phạm (N tàu)" is the one entry to the full searchable modal. Layer controls + status/time filters stay outside the fragment (changing them triggers a normal full rerun). Footer shows connection status from `db_status`/`bundle_ok` (the one retained status dot 🟢/🔴). |
| `dashboard/pages/1_Lich_su_Ngu_truong.py` | Streamlit multipage page for AIS 2024 historical fishing-ground analysis: quarter/custom date filters, vessel-class filter, fishing-only toggle, summary metrics, top-vessels table, and bar chart. |
| `dashboard/state.py` | Session state init. `STATUS_FILTER_MAP` has 4 entries: Tất cả / Đang hoạt động / Ngoài vùng EEZ / Vi phạm IUU. `hist_max_cells` hardcoded default 8000. `hist_quarter` default "Q4". Fragment-local keys: `layer_track_fragment`, `track_data_fragment`, `track_fit_pending`, `view_override_fragment`. Modal trigger key: `modal_open_mmsi`. Deferred flags `_request_track/_clear_selection/_disable_track` removed — obsolete. |
| `dashboard/vessel_panel.py` | Selected vessel overlay, map search, and violation-history dialog. Primary identifier is VN vessel registration number. Header shows status only (no raw MMSI). Technical details in 2 collapsed expanders: "Thông tin đăng ký" and "Phân tích hành vi". Trail toggle is 1 button; trail uses fragment-local state (`layer_track_fragment`, `track_data_fragment`, `track_fit_pending`). When trail is on, caption shows point count + time range. Empty trail shows a warning (no focus mode). Action buttons call `st.rerun(scope="fragment")`. Map search is a **text filter** (`vessel_search_query` text_input) that builds a short matched-results selectbox on demand — no 500-option dropdown rebuilt every rerun. `_focus_vessel()` writes `st.query_params["mmsi"]` and `view_override_fragment`. |
| `dashboard/queries.py` | DuckDB and Parquet query layer — all time-windowed live queries use event-time anchor (`MAX(timestamp)`) instead of `now()`. Includes `load_vessel_violations(mmsi, limit)` for modal event details. |
| `dashboard/data_loaders.py` | Streamlit-cached wrappers for geo/live/historical data. `load_vessels_prepared()` caches vessel + arrow list by `window_end` anchor (TTL 60 s); uses `_df_raw` prefix so `st.cache_data` does not hash the DataFrame. Modal-specific wrappers `load_vessel_trip()` and `load_vessel_violation_events()` cache per-vessel details for 30 seconds. |
| `dashboard/layers.py` | PyDeck layer builders. `prepare_vessel_data()` uses `itertuples(index=False)` + `getattr` (no `iterrows`). Trail helpers: `prepare_vessel_trail_data`, `build_selected_trail_layer`, `build_trail_points_layer`, `prepare_trail_time_labels`, `build_trail_time_labels_layer` (TextLayer), `trail_viewport`. `build_h3_density_layer()` removed — H3 density layer dropped from the live map. All tooltips use vessel registration number. Includes `_BOUNDARY_STYLES` and `build_geo_line_layer_styled()` — used by `main.py` boundary loop. |
| `dashboard/geo_layers.py` | Geo boundary loading helpers for EEZ/FAO datasets. `FAO_DIR` and `build_fao_zone_paths` removed (plan-04) — 0 callers, FAO layer deferred. Only `build_geo_boundary_layers()` remains. Boundary line colors are softened for EEZ, territorial, contiguous, and internal-waters layers. |


Detailed feature documentation: `docs/implementation/dashboard-features.md`.

## Behavior

- Streamlit entrypoint: `dashboard/main.py`.
- Reads DuckDB in read-only mode.
- Uses retry logic around short DuckDB write locks.
- Auto-refreshes to show recent vessel positions via per-fragment `run_every="60s"` (map + sidebar status), not a full-page `st_autorefresh`.
- Demo-live defaults: vessel markers, maritime boundaries/restricted zones, and track/events enabled. The H3 density layer has been removed from the live map. Historical AIS analysis lives on the dedicated Streamlit page, not as a live-map sidebar layer.
- Separates query logic in `queries.py` and PyDeck layer construction in `layers.py`.
- FAO zone rendering is disabled in the active dashboard path because FAO layer / region selector work is deferred by `context/RULES.md`.

## UI Capabilities

- Latest vessel positions with standardised tooltip (vessel registration number e.g. `QNg-95739-TS`, status, speed, violation/outside-zone flags). Raw MMSI never exposed in UI.
- Vessel status styling (Underway / Fishing / IUU Suspect / Anchored / Outside Zone).
- **Alert section** (inside the `_render_live_status` fragment): recent distinct-MMSI violations (~last 3 min) grouped by severity under **color-coded text** headers "Nghiêm trọng (N)" (violation/both, red) and "Cảnh báo (N)" (outside_zone, orange) — emoji removed, severity conveyed by header color + the card's colored left border. Capped at ~5 hot cards with a "+N nữa" overflow note. Each card is an icon-free clickable button (severity-colored left border via `st-key-ogcard-<sev>-*` CSS; muted meta text, darker title) that opens that vessel's history modal, plus a small `→` map-focus button. Empty state shows "Không có vi phạm mới". A single CTA "Lịch sử vi phạm (N tàu)" is the only entry to the full centered searchable modal (the per-card 📋 was merged away).
- **Violation history modal** (`@st.dialog`, width large, centered): two-pane layout. Left: proper searchable **bảng** (st.dataframe with row selection + on_select) of history records (Biển số / Loại / Thời gian / Tốc độ), plus text search by biển số and select filter for alert type ("Tất cả" / "Vùng cấm" / "Ngoài EEZ" / "Cả hai"). Clicking a row updates the right pane live. Right: rich vessel header (display name + reg + risk badge), key metrics, info rows, explicit "**Lỗi vi phạm & tình trạng**" block (risk_reason + is_violation / is_outside_zone flags), plus the list of recent per-vessel events. Close button clears modal state. Pre-selection from sidebar preview cards or CTA still works.
- **Fleet overview** (expanded by default): Vi phạm | Đang khai thác | Đang hoạt động | Tổng tàu (Vi phạm top-left for Z-scan). Inline refresh button next to timestamp.
- **Layer controls**: Ranh giới & Vùng cấm / Cảnh báo vào/ra vùng. Vessel layer always on — no checkbox. The "Mật độ H3" checkbox was removed (H3 density layer dropped from the live map; `layer_h3` is now an obsolete session key). The old `Ngư trường AIS 2024` live-map checkbox was removed earlier because the live map no longer reads `layer_historical`.
- **Status filter radio**: 4 options — "Tất cả" / "Đang hoạt động" (Underway+Fishing) / "Ngoài vùng EEZ" (Outside Zone) / "Vi phạm IUU" (IUU Suspect).
- Auto-refresh is fragment-scoped: the map and sidebar-status fragments each carry `run_every="60s"` and self-load cached data, so refreshes happen in place without re-running the whole script or resetting the map viewport. No interval slider; no top-level `st_autorefresh`.
- Sidebar footer shows a green live status when the live bundle and DB status are healthy, or a red connection status with the DB error when unavailable.
- **Staleness banner**: `st.warning` above map when `live_staleness_minutes > 5`.
- Selected vessel detail panel: VN registration number, speed/heading/lat/lon, risk section (Mức rủi ro IUU + Trạng thái vùng + Hành vi), reason notes. Technical details in 2 collapsed expanders.
- Vessel routes/trip details with trail up to 300 historical points; 1 trail toggle button. **Track focus mode:** when "Hiện lộ trình" is on, the map shows only the selected vessel marker (+ ring), historical trail path/points from `raw_vms`, and subsampled time labels (`TextLayer`, max `TRAIL_LABEL_MAX=24`); other fleet markers, heading arrows, and zone-event dots are hidden. Boundaries/restricted zones stay per sidebar. One-shot viewport fit on open (`track_fit_pending`). Caption under toggle shows point count and time range.
- Maritime boundary line layers (EEZ 200 nm, Territorial 12 nm, Contiguous 24 nm, Internal waters) from `data/geo/eez/`; each rendered with per-type width via `build_geo_line_layer_styled()`. TextLayer label "EEZ Việt Nam — 200 hải lý" always visible when EEZ boundary is shown.
- Restricted-zone H3 cell overlay from `data/seeds/restricted_zones_h3.json`. Display uses **res-6** coarsened cells; violation lookup uses full res-9 set.
- **Map selection via URL**: clicking a vessel sets `st.query_params["mmsi"]` — selection persists across page refresh. Fragment re-run on click keeps sidebar and data metrics stable.
- Historical AIS 2024: detailed top-vessel analysis lives in the dedicated `pages/1_Lich_su_Ngu_truong.py` page. No historical activity overlay on the live map.
- Fishing exploitation intensity layer: cells coloured/sized by `fishing_hours` from AIS 2024 Parquet.

## Map Layer Order (bottom → top)

1. `restricted_zones` — H3 restricted-zone overlay
2. Boundary lines — EEZ/territorial/contiguous/internal waters path layers (styled widths via `build_geo_line_layer_styled`)
3. `zone_events` — Live maritime-zone entry/exit alerts (hidden while track focus mode is on)
4. `selected_vessel_trail` — Path connecting historical points
5. `selected_vessel_trail_points` — Scatter points along the trail
6. `selected_vessel_trail_labels` — Time labels (subsampled TextLayer)
7. `vessels` — Live vessel markers (solo selected vessel when track focus mode is on)
8. `vessel_ring` — Selected vessel highlight ring
9. `headings` — Heading arrow lines (hidden while track focus mode is on)

Fragment keys for track: `layer_track_fragment`, `track_data_fragment`, `track_mmsi_fragment` (identity when live window drops selected vessel), `track_fit_pending`.

## Data Sources

- Main DB: `data/db/ocean_guard.db`.
- Geo/zone assets: `data/geo/` and `data/seeds/`.
- Optional historical inputs: `data/seeds/Data_AIS_VN_2024_Filtered.parquet` and `data/seeds/Data_Vessels_VN_Filtered.parquet`.
