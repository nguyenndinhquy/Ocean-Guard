# Dashboard State — `dashboard`

> Purpose: Record the current behavior of the Streamlit dashboard module.
> Use when: You are changing UI, queries, map layers, or dashboard data access.

Status: implemented. Browser smoke verified 2026-06-06. UX overhaul verified 2026-06-08.

## File Summary

| File | Summary |
|---|---|
| `dashboard/config.py` | Dashboard paths, status colors, restricted-zone H3 records (opacity alpha=18), historical Parquet inputs, and map constants. `_MAP_DISPLAY_RESOLUTION = 7` controls H3 coarsening for the map layer. |
| `dashboard/formatters.py` | Display helpers: `mmsi_to_vessel_reg()` generates deterministic VN vessel registration numbers from MMSI; `vessel_display_name()` prefers AIS name then falls back to registration number. |
| `dashboard/main.py` | Streamlit entry point: page layout, sidebar, map orchestration. Auto-refresh always on (`st_autorefresh` unconditional). Timeline overlay rendered as floating container below map. |
| `dashboard/styles.css` | All dashboard CSS: app chrome, sidebar, map viewport, shared components. Includes search overlay text-color fix and timeline overlay absolute positioning. |
| `dashboard/sidebar.py` | Sidebar: "Giám sát Live" tab (metrics, bell popover, zone events, filter radio, auto-refresh slider) and "Lịch sử & Ngư trường" tab (map source selector, AIS 2024 section). Footer: layer checkboxes + data health. |
| `dashboard/state.py` | Session state init. `STATUS_FILTER_MAP` has 3 entries: Tất cả / Đang hoạt động / Cảnh báo. Migration resets obsolete filter values and removes deprecated keys. |
| `dashboard/vessel_panel.py` | Selected vessel overlay and map search — display uses vessel registration number as primary identifier. |
| `dashboard/queries.py` | DuckDB and Parquet query layer — all time-windowed live queries use event-time anchor (`MAX(timestamp)`) instead of `now()`. |
| `dashboard/layers.py` | PyDeck layer builders. `prepare_vessel_data()` adds `vessel_reg` field; tooltip titles use registration number format. |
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

- Latest vessel positions with standardised tooltip (vessel registration number [e.g. `QNg-95739-TS`], status, speed, H3, violation/outside-zone flags). Raw MMSI no longer exposed in UI.
- Vessel status styling (Underway / Fishing / IUU Suspect / Anchored / Outside Zone).
- Selected vessel detail panel: displays Vietnamese vessel registration number (`mmsi_to_vessel_reg()`), position, H3 index, violation/outside-zone flags (colour-coded), registry metadata.
- Vessel routes/trip details with trail up to 300 historical points; violation points coloured red.
- **Alert bell (🔔)**: `st.popover()` button in "Giám sát Live" tab. Badge shows recent violation count or "Không có cảnh báo mới". Popover contains recent alerts (last 3 min) + collapsible history (up to 75 entries). All rows display vessel registration numbers.
- Status filter radio: 3 options only — "Tất cả" / "Đang hoạt động" (Underway+Fishing) / "Cảnh báo" (IUU Suspect+Outside Zone). Deprecated "Khung thời gian" selectbox removed.
- Auto-refresh always enabled; no checkbox toggle. Only interval slider (10–300s, default 30s).
- Map source selector (Live mới nhất / Lộ trình Live / AIS 2024) moved into "Lịch sử & Ngư trường" tab.
- Timeline overlay: horizontal slider floating at bottom of map, visible only when map source is not "Live latest".
- Maritime boundary line layers (EEZ 200 nm, Territorial 12 nm, Contiguous 24 nm, Internal waters) from `data/geo/eez/`.
- Restricted-zone H3 cell overlay from `data/seeds/restricted_zones_h3.json`. Opacity reduced to alpha=18 for less visual noise.
  Display uses **res-7** coarsened cells (`_MAP_DISPLAY_RESOLUTION`); violation set lookup uses the full res-9 set (`RESTRICTED_ZONE_CELLS`). See §8 in `dashboard-features.md`.
- Historical AIS 2024 summaries, activity cells, top vessels, and timeline points when Parquet seeds exist.
- Quarter filter (Q1–Q4 presets) for historical AIS data; custom date range also available.
- Fishing exploitation intensity layer: cells coloured/sized by `fishing_hours` from AIS 2024 Parquet.
- Footer sidebar: "Lớp phủ bản đồ" + "Tình trạng dữ liệu" expanders (replaced old "Cấu hình nâng cao").
- Map layers renamed: "Vị trí tàu", "Mật độ H3 (tàu hiện tại)", "Ranh giới & Vùng cấm", "Lộ trình & Sự kiện vùng".
- Search bar CSS fixed: text visible in floating overlay (`st-key-map_search_overlay`).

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
