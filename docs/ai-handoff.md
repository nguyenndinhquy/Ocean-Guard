# AI Handoff Notes

> **Purpose:** Codex fills this in at the end of each thread. Claude reads it before reviewing a diff.
> Append new entries at the top (newest first). Keep entries concise.

---

## Template (copy this block for each thread)

```
## YYYY-MM-DD — Thread [ID]: [Short task name]

### Status
[ ] Done  [ ] Needs Claude review  [ ] Blocked

### Task completed
[1–2 sentences describing what was done]

### Files changed
- `path/to/file.py` — [why changed]
- `path/to/file.md` — [why changed]

### Files NOT touched (intentionally)
[List any core files that were scoped out, or write "n/a"]

### How to test
[Exact command or manual steps to verify the change works]

### Known risks / edge cases
[Anything Claude should look at closely, or write "none"]

### Needs Claude deep review?
[ ] Yes — [reason]  [ ] No, safe to merge as-is
```

---

## Handoff Log (newest first)

## 2026-07-11 — Thread grok: vessel track focus mode + time labels

### Status
[x] Done  [x] Needs Claude review  [ ] Blocked

### Task completed
Enhanced "Hiện lộ trình": focus map on selected vessel only, draw historical path + points from DB, show subsampled time labels (TextLayer), one-shot viewport fit, panel caption for time range.

### Files changed
- `dashboard/config.py` — TRAIL_LABEL_* constants
- `dashboard/layers.py` — prepare_trail_time_labels, build_trail_time_labels_layer, trail_viewport
- `dashboard/main.py` — track focus mode (solo vessel, hide arrows/zone events, wire labels, fit pending)
- `dashboard/vessel_panel.py` — empty-trail warning, track_fit_pending, caption N points / range
- `dashboard/state.py` — track_fit_pending default
- `docs/implementation/dashboard-state.md` — layer order + focus mode docs

### Files NOT touched (intentionally)
- `dashboard/queries.py` — kept load_vessel_trail(limit=300) as-is
- processor / sim-rust — n/a

### How to test
```bash
cd dashboard
python -c "import layers, config, vessel_panel, main; print('ok')"
python -c "
import pandas as pd
from layers import prepare_vessel_trail_data, prepare_trail_time_labels, trail_viewport
df = pd.DataFrame({
  'lat':[10.0,10.1,10.2], 'lon':[107.0,107.1,107.2],
  'speed':[3,4,5], 'heading':[90,90,90], 'nav_status':[0,0,0],
  'timestamp':['2026-06-01 08:00:00','2026-06-01 09:00:00','2026-06-01 10:00:00'],
  'trip_id':['t1']*3, 'is_violation':[False,True,False],
})
path, pts = prepare_vessel_trail_data(df)
assert len(path)==1 and len(pts)==3
labels = prepare_trail_time_labels(pts, max_labels=24)
assert len(labels)>=2 and all('text' in x for x in labels)
assert trail_viewport(pts) is not None
print('trail+labels ok', len(labels))
"
# Manual: streamlit run main.py → chọn tàu → Hiện lộ trình
```

### Known risks / edge cases
- main.py is Claude-only core — please deep-review focus-mode branch
- TextLayer label density at high zoom with long trails (capped at 24)
- Viewport fit is approximate (span→zoom heuristic), not exact bounds fit

### Needs Claude deep review?
[x] Yes — core file `dashboard/main.py` changed for track focus mode

<!-- Codex: append your entry here after each thread -->

## 2026-06-13 — Thread codex/plan-01-sidebar-safe: Plan-01 sidebar safe scope

### Status
[x] Done  [x] Needs Claude review  [ ] Blocked

### Task completed
Implemented the safe-file portion of Plan 01: the sidebar is now one column, the dead `Ngư trường AIS 2024` checkbox is gone from the sidebar, alert history renders a 5-row preview plus a single modal-open button, and the footer shows DB/live connection status instead of an interval slider.

### Files changed
- `dashboard/sidebar.py` — removed the two-tab structure, removed the dead historical layer checkbox, replaced the 75-row history card/button loop with a 5-row preview and one modal trigger, and added `_render_connection_status()`.
- `dashboard/styles.css` — added connection-status classes and stopped hiding Streamlit multipage navigation so the historical page remains reachable after removing the sidebar tab link.
- `docs/implementation/dashboard-state.md` — documented the safe-scope sidebar behavior and the remaining Claude follow-up.
- `context/TASK_BOARD.md` — recorded the completed safe-scope Codex thread.
- `docs/ai-handoff.md` — this entry.

### Files NOT touched (intentionally)
`dashboard/main.py` and `dashboard/state.py` were not touched because the owner requested safe files only. `dashboard/queries.py` and all processor/simulator core files were also left untouched.

### How to test
```powershell
$env:PYTHONPYCACHEPREFIX='.tmp\pycache'; python -m py_compile dashboard/sidebar.py; Remove-Item Env:PYTHONPYCACHEPREFIX
$env:PYTHONPATH='dashboard'; python -c "from sidebar import render_sidebar; print('OK')"; Remove-Item Env:PYTHONPATH
python -c "import ast, pathlib; src=pathlib.Path('dashboard/sidebar.py').read_text(encoding='utf-8'); tree=ast.parse(src); assert 'st.sidebar.tabs' not in src; assert 'layer_historical' not in src; assert '_render_autorefresh_footer' not in src; print('sidebar safe checks OK')"
$css = Get-Content -Raw dashboard/styles.css; if ($css -notmatch '\.og-conn-ok' -or $css -notmatch '\.og-conn-err') { throw 'missing og-conn classes' }; if ($css -match 'stSidebarNav') { throw 'stSidebarNav still hidden' }; 'css checks OK'
cd dashboard; streamlit run main.py
```

Manual smoke in browser should verify: sidebar has no tabs, Streamlit page navigation shows the historical page, recent alert focus/history buttons still work, history preview opens the existing modal, and DB unavailable state shows a red footer status.

### Known risks / edge cases
Plan 01 is not fully complete until Claude updates `dashboard/main.py` to fixed `st_autorefresh(interval=60_000, key="ais_refresh")` and updates `dashboard/state.py` to remove `layer_historical`/`autorefresh_secs` defaults and add both keys to `_obsolete`. Until then, auto-refresh still uses the legacy default from session state and `layer_historical` may remain as an unused stale session key.

### Needs Claude deep review?
[x] Yes — Plan 01 still has required core-file follow-up in `dashboard/main.py` and `dashboard/state.py`  [ ] No, safe to merge as-is

## 2026-06-11 — Thread codex/violation-history-modal-fix: Modal review fixes

### Status
[x] Done  [x] Needs Claude review  [ ] Blocked

### Task completed
Fixed the confirmed modal regressions from review: dialog no longer closes on internal reruns, modal alert button keys no longer collide, `load_vessel_violations()` closes DuckDB connections in `finally`, modal speed/lat/lon fall back when live values are `None`, and modal trip/event queries now use cached data-loader wrappers.

### Files changed
- `dashboard/main.py` — stopped clearing `modal_open_mmsi` immediately after calling the dialog.
- `dashboard/sidebar.py` — changed modal button keys to use the full alert focus key.
- `dashboard/queries.py` — wrapped `load_vessel_violations()` connection lifecycle in `finally`.
- `dashboard/data_loaders.py` — added cached modal wrappers for trip summary and vessel violation events.
- `dashboard/vessel_panel.py` — added explicit close button, fixed selected-vessel reset/fallback logic, and switched modal queries to cached wrappers.
- `context/STATE.md`, `context/TASK_BOARD.md`, `docs/implementation/dashboard-state.md`, `docs/ai-handoff.md` — documented the bugfix pass.

### Files NOT touched (intentionally)
Processor and simulator files were not touched. Core dashboard files `dashboard/main.py` and `dashboard/queries.py` were touched because the review findings were in those files.

### How to test
```powershell
$env:PYTHONPYCACHEPREFIX='.tmp\pycache'; python -m py_compile dashboard/main.py dashboard/sidebar.py dashboard/queries.py dashboard/data_loaders.py dashboard/vessel_panel.py; Remove-Item Env:PYTHONPYCACHEPREFIX
$env:PYTHONPATH='dashboard'; python -c "from sidebar import render_sidebar; from vessel_panel import show_violation_history_modal; from data_loaders import load_vessel_trip, load_vessel_violation_events; import queries; assert hasattr(queries, 'load_vessel_violations'); print('OK')"; Remove-Item Env:PYTHONPATH
python -c "import ast, pathlib; tree=ast.parse(pathlib.Path('dashboard/sidebar.py').read_text(encoding='utf-8')); keys=[]\nfor n in ast.walk(tree):\n    if isinstance(n, ast.Call) and isinstance(getattr(n.func, 'attr', None), str) and n.func.attr == 'button':\n        for kw in n.keywords:\n            if kw.arg == 'key': keys.append(ast.unparse(kw.value))\nassert not any('[-12:]' in k and 'modal_open' in k for k in keys)"
$env:PYTHONPATH='dashboard'; python -c "from data_loaders import load_vessel_violation_events, load_vessel_trip; import queries; h=queries.load_violation_history(limit=1); m=int(h.iloc[0]['mmsi']) if not h.empty else None; print('events', len(load_vessel_violation_events.__wrapped__(m, 3)) if m else 0); print('trip_keys', sorted(load_vessel_trip.__wrapped__(m).keys()) if m else [])"; Remove-Item Env:PYTHONPATH
python scripts/run_demo_check.py
```

### Known risks / edge cases
Browser smoke is still needed to validate Streamlit `st.dialog` lifecycle with the X close affordance. The explicit "Đóng" button is the reliable close path because it clears `modal_open_mmsi`.

### Needs Claude deep review?
[x] Yes — this fixes review findings in core dashboard files (`main.py`, `queries.py`)  [ ] No, safe to merge as-is

---

## 2026-06-11 — Thread codex/violation-history-modal: Dashboard violation history modal

### Status
[x] Done  [x] Needs Claude review  [ ] Blocked

### Task completed
Implemented the approved violation-history modal plan. Sidebar alert cards now include a history button that opens a two-column dialog with searchable violation-history vessels and per-vessel violation/outside-zone event details.

### Files changed
- `dashboard/state.py` — added `modal_open_mmsi` session-state trigger.
- `dashboard/sidebar.py` — added history buttons next to existing alert focus buttons.
- `dashboard/vessel_panel.py` — added `show_violation_history_modal()` dialog and modal formatting helpers.
- `dashboard/main.py` — calls the modal after sidebar render when `modal_open_mmsi` is set.
- `dashboard/queries.py` — added `load_vessel_violations(mmsi, limit)` read-only DuckDB query.
- `dashboard/styles.css` — added modal list/event-row styles.
- `context/STATE.md`, `context/TASK_BOARD.md`, `docs/implementation/dashboard-state.md`, `docs/ai-handoff.md` — updated session/task documentation.

### Files NOT touched (intentionally)
Processor and simulator files were not touched. Core dashboard files `dashboard/main.py` and `dashboard/queries.py` were touched because the approved plan explicitly required them.

### How to test
```powershell
$env:PYTHONPYCACHEPREFIX='.tmp\pycache'; python -m py_compile dashboard/state.py dashboard/queries.py dashboard/sidebar.py dashboard/vessel_panel.py dashboard/main.py; Remove-Item Env:PYTHONPYCACHEPREFIX
$env:PYTHONPATH='dashboard'; python -c "from sidebar import render_sidebar; from vessel_panel import show_violation_history_modal, render_selected_vessel_overlay; import queries; assert hasattr(queries, 'load_vessel_violations'); print('OK')"; Remove-Item Env:PYTHONPATH
$env:PYTHONPATH='dashboard'; python -c "import queries; h=queries.load_violation_history(limit=1); print('history_rows', len(h)); m=int(h.iloc[0]['mmsi']) if not h.empty else None; df=queries.load_vessel_violations(m, limit=3) if m else None; print('event_rows', 0 if df is None else len(df)); print(list(df.columns) if df is not None else [])"; Remove-Item Env:PYTHONPATH
python scripts/run_demo_check.py
cd dashboard; streamlit run main.py
# Click 📋 on any sidebar alert, search/select vessels in the modal, then close it.
```

### Known risks / edge cases
`st.dialog` behavior needs a browser smoke test because import checks cannot validate modal lifecycle. The first `py_compile` attempt hit a Windows access-denied error on the existing `dashboard/__pycache__`; rerunning with `PYTHONPYCACHEPREFIX=.tmp\pycache` passed. The modal uses live in-memory vessel details when available and falls back to the latest alert row for speed/position.

### Needs Claude deep review?
[x] Yes — this task touched core dashboard files (`main.py`, `queries.py`) and adds a new modal flow  [ ] No, safe to merge as-is

---

## 2026-06-10 — Thread codex/sidebar-alert-key-fix: Streamlit duplicate alert keys

### Status
[x] Done  [ ] Needs Claude review  [ ] Blocked

### Task completed
Fixed duplicate Streamlit button keys in the sidebar alert cards when multiple alert rows share the same vessel and second-level timestamp. Alert focus buttons now receive keys generated from list scope, row index, MMSI, raw timestamp, and alert type.

### Files changed
- `dashboard/sidebar.py` — added scoped alert focus key helper and passed unique keys from recent/history loops.
- `docs/ai-handoff.md` — appended this handoff entry.

### Files NOT touched (intentionally)
`dashboard/main.py`, `dashboard/queries.py` — core dashboard files were not needed for this UI-only bug fix.

### How to test
```bash
cd dashboard
python -c "from sidebar import render_sidebar; print('OK')"

cd ..
python -c "import ast; tree=ast.parse(open('dashboard/sidebar.py', encoding='utf-8').read()); keys=[]\nfor n in ast.walk(tree):\n    if isinstance(n, ast.Call) and isinstance(getattr(n, 'func', None), ast.Attribute) and n.func.attr == 'button':\n        for kw in n.keywords:\n            if kw.arg == 'key': keys.append(ast.unparse(kw.value))\nassert not any('alert_focus_{mmsi_val}_{ts}' in k for k in keys)\nprint('button key check OK')"
```

### Known risks / edge cases
The row index makes keys unique within one rendered alert list. If alert ordering changes between reruns, Streamlit treats the buttons as new widgets, which is acceptable for momentary focus buttons.

### Needs Claude deep review?
[ ] Yes  [x] No, safe to merge as-is

---

## 2026-06-10 — Thread Claude (session-i5): UX-08 map fragment + query params + view fix

### Status
[x] Done  [ ] Needs Claude review  [ ] Blocked

### Task completed
Wrapped the entire map rendering pipeline in a `@st.fragment` function (`map_section`), so clicking a vessel on the map triggers only a fragment re-run instead of a full page reload. Migrated `selected_mmsi` from `session_state` to `st.query_params["mmsi"]` for URL-persistent selection. Fixed the viewport-jump bug by popping `view_override_fragment` after `_vs` is saved. Updated vessel trail and clear buttons to use fragment-local state (`layer_track_fragment`, `track_data_fragment`) and `st.rerun(scope="fragment")`. Replaced `build_geo_line_layer()` boundary loop with `build_geo_line_layer_styled()`. Added `TextLayer` for EEZ 200nm label. Removed `historical_activity` overlay block (moved to dedicated page in UX-07).

### Files changed
- `dashboard/main.py` — removed deferred state block, added `@st.fragment map_section()`, updated boundary loop and TextLayer EEZ, removed historical_activity block
- `dashboard/vessel_panel.py` — buttons use fragment-local state + `scope="fragment"`; search bar writes to `query_params` + `view_override_fragment`
- `dashboard/state.py` — added 3 fragment-local keys, removed 3 deferred flag keys from defaults, added them to `_obsolete` migration list
- `context/TASK_BOARD.md` — marked UX-08 done and added completed-thread row
- `context/STATE.md` — updated session marker
- `docs/ai-handoff.md` — this entry

### Files NOT touched (intentionally)
`dashboard/sidebar.py`, `dashboard/layers.py`, `dashboard/geo_layers.py` — no changes needed.

### How to test
```bash
cd dashboard && streamlit run main.py
# 1. Click tàu → sidebar không rebuild (metrics giữ nguyên)
# 2. Click tàu → URL thay đổi ?mmsi=5XXXXXXX
# 3. Refresh trang → tàu vẫn được chọn (query_params persist)
# 4. Alert → button → URL thay đổi, panel hiện tàu
# 5. Zoom out → TextLayer EEZ hiện ở vị trí đúng
```

### Known risks / edge cases
- Fragment arg caching: khi fragment re-run do click tàu, `vessels_all` reused từ lần full-render trước — đây là hành vi đúng.
- `render_map_search()` nằm ngoài fragment → search selection gây full rerun (acceptable, ít dùng).

### Needs Claude deep review?
[ ] Yes  [x] No, safe to merge as-is

---

## 2026-06-10 — Thread codex/ux-07-sidebar-wave3: UX-07 sidebar alerts + historical page

### Status
[x] Done  [ ] Needs Claude review  [ ] Blocked

### Task completed
Replaced the sidebar alert popover with inline status banners and recent/history expanders, adding coordinates and map-focus buttons to alert cards. Moved the historical AIS 2024 sidebar content to a dedicated Streamlit page and left the sidebar tab as a navigation link.

### Files changed
- `dashboard/sidebar.py` — replaced `_render_alert_card()` and `_render_alerts()`, removed `_render_historical_tab()`, replaced the history tab body with `st.page_link()`, and removed now-unused historical imports
- `dashboard/styles.css` — appended alert status banner and coordinate-line CSS classes
- `dashboard/pages/1_Lich_su_Ngu_truong.py` — new Streamlit page for AIS 2024 historical fishing-ground analysis
- `context/TASK_BOARD.md` — marked UX-07 done and added completed-thread row
- `context/STATE.md` — updated session marker
- `docs/implementation/dashboard-state.md` — documented the new sidebar alert behavior and historical page
- `docs/ai-handoff.md` — this entry

### Files NOT touched (intentionally)
`dashboard/main.py` and `dashboard/state.py` were not touched; UX-08 will read the `mmsi` query param and handle map fragment behavior.

### How to test
```powershell
python -c "import ast; ast.parse(open('dashboard/pages/1_Lich_su_Ngu_truong.py', encoding='utf-8').read()); print('OK')"
$env:PYTHONPATH='dashboard'; python -c "from sidebar import render_sidebar; print('OK')"; Remove-Item Env:PYTHONPATH
python -c "import ast; tree = ast.parse(open('dashboard/sidebar.py', encoding='utf-8').read()); calls = [n.func.attr for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(getattr(n, 'func', None), ast.Attribute)]; assert 'popover' not in calls, 'popover vẫn còn trong sidebar.py'; print('popover removed OK')"
python -m py_compile dashboard/sidebar.py dashboard/pages/1_Lich_su_Ngu_truong.py
```

Observed: page AST parse passed, sidebar import passed, `popover` check passed, and Python compile passed. A mistaken `py_compile dashboard/styles.css` was also tried and failed as expected because CSS is not Python.

### Known risks / edge cases
The alert focus buttons only write `st.query_params["mmsi"]`; selection behavior depends on UX-08. The new page filename follows the TASK_BOARD/link spelling `1_Lich_su_Ngu_truong.py`.

### Needs Claude deep review?
[x] Yes — UX-08 must wire query-param vessel selection and remove the old historical map block from `main.py`  [ ] No, safe to merge as-is

## 2026-06-10 — Thread codex/ux-06-boundary-styles: UX-06 boundary line styling

### Status
[x] Done  [ ] Needs Claude review  [ ] Blocked

### Task completed
Softened the four maritime boundary colors and added a styled PathLayer builder that selects width/min/max pixels by boundary type. The legacy `build_geo_line_layer()` remains unchanged for the current `main.py` call path.

### Files changed
- `dashboard/geo_layers.py` — updated EEZ, territorial, contiguous, and internal-waters boundary colors
- `dashboard/layers.py` — added `_BOUNDARY_STYLES` and `build_geo_line_layer_styled()`
- `context/TASK_BOARD.md` — marked UX-06 done and added completed-thread row
- `docs/implementation/dashboard-state.md` — documented the new boundary styling helper and color update
- `docs/ai-handoff.md` — this entry

### Files NOT touched (intentionally)
`dashboard/main.py` was not touched; UX-08 will switch the call path to `build_geo_line_layer_styled()` and add the EEZ TextLayer.

### How to test
```powershell
$env:PYTHONPATH='dashboard'; python -c "from layers import build_geo_line_layer_styled, _BOUNDARY_STYLES; print(list(_BOUNDARY_STYLES.keys()))"; Remove-Item Env:PYTHONPATH
$env:PYTHONPATH='dashboard'; python -c "from geo_layers import build_geo_boundary_layers"; Remove-Item Env:PYTHONPATH
python -m py_compile dashboard/layers.py dashboard/geo_layers.py
```

Observed: styled boundary keys printed `['eez', 'territorial', 'contiguous', 'internal']`; imports and compile checks passed.

### Known risks / edge cases
The root-level import form `from dashboard.layers import ...` still fails because `layers.py` imports sibling modules as top-level names (`import config`), an existing dashboard import convention. Use `PYTHONPATH=dashboard` or run from the dashboard app context.

### Needs Claude deep review?
[x] Yes — UX-08 still needs to wire the styled builder into `main.py` and add the EEZ TextLayer  [ ] No, safe to merge as-is

## 2026-06-10 — Thread codex/ux-04-sidebar: UX-04 sidebar restructure

### Status
[x] Done  [ ] Needs Claude review  [ ] Blocked

### Task completed
Restructured the sidebar into focused live and historical controls. Removed the map source/data health sidebar sections, moved layer checkboxes into the Live tab, kept `coerce_date_range`, and added the historical top-vessels list.

### Files changed
- `dashboard/sidebar.py` — updated `render_sidebar()` signature/body, fleet metric ordering, layer controls, live filters, historical tab, and autorefresh footer
- `context/TASK_BOARD.md` — marked UX-04 done and added completed-thread row
- `docs/ai-handoff.md` — this entry

### Files NOT touched (intentionally)
`dashboard/main.py` was not touched; it still needs UX-05 to update the `render_sidebar()` call site. Core files and other dashboard files were left untouched for this task.

### How to test
```powershell
python -m py_compile dashboard/sidebar.py
$env:PYTHONPATH='dashboard'; python -c "from sidebar import render_sidebar"
$env:PYTHONPATH='dashboard'; python -c "import inspect; from sidebar import render_sidebar; params=list(inspect.signature(render_sidebar).parameters.keys()); assert params == ['fleet_summary', 'db_status', 'bundle_ok', 'alert_data']; print('Signature OK:', params)"
$env:PYTHONPATH='dashboard'; python -c "import sidebar as s
for fn in ['_render_map_source_section','_render_timeline_source','_load_map_source','_render_map_source_playback','_render_map_layers','_render_data_health_footer','_render_data_health']:
    assert not hasattr(s, fn), f'{fn} still exists'
print('Deleted functions OK')"
```

Observed: compile/import/signature checks passed; removed-function check passed. Streamlit emitted expected cache warnings when imported outside a runtime.

### Known risks / edge cases
The dashboard app will still need UX-05 because `main.py` has not been updated to the new `render_sidebar()` signature or to remove map_source usage.

### Needs Claude deep review?
[x] Yes — sidebar API changed and requires UX-05 integration  [ ] No, safe to merge as-is

## 2026-06-10 — Thread codex/ux-03-vessel-panel: UX-03 vessel panel restructure

### Status
[x] Done  [ ] Needs Claude review  [ ] Blocked

### Task completed
Simplified the selected-vessel overlay by removing raw MMSI from the header, showing only key risk rows upfront, moving technical details into collapsed expanders, compacting the trip section, and replacing two trail buttons with one toggle.

### Files changed
- `dashboard/vessel_panel.py` — refactored `render_selected_vessel_overlay()` per UX-03
- `context/TASK_BOARD.md` — marked UX-03 done and added completed-thread row
- `docs/ai-handoff.md` — this entry

### Files NOT touched (intentionally)
`render_map_search()` and all other files were left untouched for this task.

### How to test
```powershell
python -m py_compile dashboard/vessel_panel.py
$env:PYTHONPATH='dashboard'; python -c "from vessel_panel import render_selected_vessel_overlay, render_map_search"
Select-String -Path dashboard/vessel_panel.py -Pattern 'btn_overlay_show_track','btn_overlay_hide_track','MMSI \{mmsi\}','h3_index'
```

Observed: compile/import checks passed; the `Select-String` check returned no matches for old keys/raw header/H3 field.

### Known risks / edge cases
MMSI remains in the collapsed "Thông tin đăng ký" expander as requested by the UX-03 plan for debug visibility.

### Needs Claude deep review?
[x] Yes — part of dashboard UX batch review  [ ] No, safe to merge as-is

## 2026-06-10 — Thread codex/ux-02-layers: UX-02 layers tooltip cleanup

### Status
[x] Done  [ ] Needs Claude review  [ ] Blocked

### Task completed
Replaced raw MMSI in zone-event and historical-route tooltips with generated vessel registration labels, and removed the three obsolete timeline layer helpers.

### Files changed
- `dashboard/layers.py` — updated tooltip display strings and removed `prepare_timeline_data()`, `build_timeline_points_layer()`, and `build_timeline_path_layer()`
- `context/TASK_BOARD.md` — marked UX-02 done and added completed-thread row
- `docs/ai-handoff.md` — this entry

### Files NOT touched (intentionally)
`dashboard/main.py` was not touched; any remaining map_source references there are for UX-05.

### How to test
```powershell
python -m py_compile dashboard/layers.py
$env:PYTHONPATH='dashboard'; python -c "from layers import prepare_vessel_data, prepare_zone_events_data, build_h3_density_layer, build_vessel_layer, build_heading_layer"
$env:PYTHONPATH='dashboard'; python -c "from layers import prepare_timeline_data"
Select-String -Path dashboard/layers.py -Pattern 'MMSI \{','prepare_timeline_data','build_timeline_points_layer','build_timeline_path_layer'
```

Observed: compile/import checks passed; `prepare_timeline_data` import raised the expected `ImportError`; `Select-String` returned no matches for removed symbols/raw MMSI format.

### Known risks / edge cases
Timeline helpers are intentionally removed before UX-05 finishes deleting map_source usage in `main.py`.

### Needs Claude deep review?
[x] Yes — part of dashboard UX batch review  [ ] No, safe to merge as-is

## 2026-06-10 — Thread codex/ux-01-state-formatters: UX-01 state + formatters + RULES

### Status
[x] Done  [ ] Needs Claude review  [ ] Blocked

### Task completed
Updated dashboard state defaults and status filter options for the UX overhaul, removed the obsolete map_source cache helper, and synchronized dashboard display rules with the new sidebar/filter plan.

### Files changed
- `dashboard/state.py` — changed `STATUS_FILTER_MAP` to four explicit options, bumped historical defaults, removed map_source defaults/constant, and added old map_source keys to migration cleanup
- `dashboard/formatters.py` — removed `clear_map_source_cache()` and the `MAP_SOURCE_LIVE_LATEST` import
- `context/RULES.md` — updated status-filter and map-layer display rules and removed the map-source selector rule
- `context/TASK_BOARD.md` — claimed and closed UX-01, added completed-thread row
- `docs/ai-handoff.md` — this entry

### Files NOT touched (intentionally)
Core files, `dashboard/main.py`, `dashboard/sidebar.py`, `dashboard/layers.py`, `dashboard/vessel_panel.py`, and other UX tasks were left untouched.

### How to test
```powershell
$env:PYTHONIOENCODING='utf-8'; python -c "from dashboard.state import STATUS_FILTER_MAP, MAP_MIN_ZOOM; print(list(STATUS_FILTER_MAP.keys()))"
$env:PYTHONPATH='dashboard'; python -c "from dashboard.formatters import mmsi_to_vessel_reg, fmt_count"
python -c "from dashboard.state import MAP_SOURCE_LIVE_LATEST"
```

Observed: first command printed `['Tất cả', 'Đang hoạt động', 'Ngoài vùng EEZ', 'Vi phạm IUU']`; second command had no import error; third command raised the expected `ImportError`.

### Known risks / edge cases
`dashboard/main.py` and `dashboard/sidebar.py` may still reference map_source concepts until later UX tasks remove them. That is expected by the UX-01 plan and should be resolved before final smoke testing the whole dashboard.

### Needs Claude deep review?
[x] Yes — this is part of the dashboard UX overhaul batch and temporarily leaves downstream references for later tasks  [ ] No, safe to merge as-is

## 2026-06-09 — Thread codex/docs-and-tests: Processor LOG_LEVEL docs + formatter tests

### Status
[x] Done  [ ] Needs Claude review  [ ] Blocked

### Task completed
Documented `LOG_LEVEL` behavior in `docs/implementation/processor-py-state.md` and extended formatter coverage for Vietnamese vessel registration display. Fixed stale `fmt_alert_mmsi()` expectations to match current dashboard formatter behavior.

### Files changed
- `docs/implementation/processor-py-state.md` — added `## Environment Variables` section for `LOG_LEVEL` and updated status date
- `scripts/test_formatters.py` — added VN vessel registration tests and updated `fmt_alert_mmsi()` assertions
- `context/TASK_BOARD.md` — closed both backlog tasks and added completed-thread row
- `docs/ai-handoff.md` — this entry

### Files NOT touched (intentionally)
Core files, `dashboard/formatters.py`, `processor-py/run_ingest.py`, `sim-rust/src/config.rs`, `LIVE_DEMO_GUIDE.md`, `Context_Claude/`, and other dashboard files were left untouched.

### How to test
```powershell
python -m unittest scripts/test_formatters.py -v
```

Observed result: 9 tests passed, 0 failures.

### Known risks / edge cases
The formatter tests pin the current deterministic fake vessel-registration mapping in `dashboard/formatters.py`. If province ordering changes intentionally, the exact expected registration for `574000001` must be updated.

### Needs Claude deep review?
[ ] Yes  [x] No, safe to merge as-is

## 2026-06-09 — Thread codex/thesis-numbers: Thesis performance report generator

### Status
[x] Done  [ ] Needs Claude review  [ ] Blocked

### Task completed
Added `scripts/generate_thesis_numbers.py`, a CLI that imports `benchmark_ingest.bench()` for transformer throughput and runs `profile_queries.py` through a subprocess for dashboard query latency. The script renders thesis-citable Markdown and saves it to `benchmarks/results/thesis_perf_YYYYMMDD.md`.

### Files changed
- `scripts/generate_thesis_numbers.py` — new report generator with `--runs`, `--db`, and `--no-queries`
- `context/TASK_BOARD.md` — closed `codex/thesis-numbers` and moved task to completed
- `docs/ai-handoff.md` — this handoff entry

### Files NOT touched (intentionally)
Core files, `dashboard/config.py`, `sim-rust/src/config.rs`, `Context_Claude/`, `LIVE_DEMO_GUIDE.md`, `context/SESSION_I_CONTEXT.md`, and `benchmarks/results/` were left untouched.

### How to test
```powershell
python -c "import ast, pathlib; ast.parse(pathlib.Path('scripts/generate_thesis_numbers.py').read_text(encoding='utf-8'))"
$env:PYTHONDONTWRITEBYTECODE='1'; python scripts/generate_thesis_numbers.py --help; Remove-Item Env:PYTHONDONTWRITEBYTECODE
python scripts/generate_thesis_numbers.py --no-queries
python scripts/generate_thesis_numbers.py --runs 5
```

### Known risks / edge cases
The full generator command writes `benchmarks/results/thesis_perf_YYYYMMDD.md`. Codex did not run it because the owner allowed editing only `scripts/generate_thesis_numbers.py`, `context/TASK_BOARD.md`, and `docs/ai-handoff.md` in this turn. Query profiling is skipped gracefully when the DB is missing or `profile_queries.py` exits nonzero.

### Needs Claude deep review?
[ ] Yes  [x] No, safe to merge as-is

## 2026-06-08 — Claude session-h: Dashboard UX overhaul

### Status
[x] Done  [ ] Needs Claude review  [ ] Blocked

### Task completed
Full UX overhaul of the Streamlit dashboard across 8 files. Key changes: Vietnamese vessel
registration numbers (`mmsi_to_vessel_reg()`) replace raw MMSI everywhere in UI; alert panel
replaced with `st.popover()` bell button; status filter reduced to 3 options (removed
"Khung thời gian"); auto-refresh always enabled (interval-only slider); map source selector
moved to Lịch sử tab; timeline overlay added as floating slider at bottom of map; restricted
zone opacity reduced; layer names renamed; search bar CSS fixed; safe-file list and display
rules documented in RULES.md + SPEC.md.

### Files changed
- `dashboard/formatters.py` — `mmsi_to_vessel_reg()`, `vessel_display_name()`, `fmt_alert_mmsi()`
- `dashboard/sidebar.py` — bell popover, 3-option filter, auto-refresh slider, layer renames, map source in Lịch sử tab
- `dashboard/state.py` — `STATUS_FILTER_MAP` 3 entries, remove `live_autorefresh` key, migration
- `dashboard/main.py` — `st_autorefresh` unconditional, timeline overlay floating container
- `dashboard/layers.py` — `vessel_reg` field added, tooltip titles use biển số
- `dashboard/vessel_panel.py` — search labels and overlay header use biển số
- `dashboard/config.py` — restricted zone opacity alpha 55 → 18
- `dashboard/styles.css` — search overlay text-color fix, timeline overlay `position:absolute`
- `context/RULES.md` — Dashboard Display Rules section, updated safe-files list
- `context/SPEC.md` — Display Layer section (vessel reg format, province codes, functions)
- `context/STATE.md` — Last updated date
- `docs/implementation/dashboard-state.md` — full rewrite of UI Capabilities + File Summary

### Files NOT touched (intentionally)
`dashboard/queries.py`, `dashboard/main.py` query logic, all `processor-py/` pipeline files,
all `sim-rust/` files, `context/TASK_BOARD.md` (updated separately in same session).

### How to test
```bash
cd dashboard && streamlit run main.py
# 1. Click bell → popover shows "Không có vi phạm mới trong 3 phút qua" or N recent violations
# 2. Alert history rows show biển số format (e.g. "BL-97504-TS · Ngoài vùng EEZ")
# 3. LỌC & TÙY CHỈNH → exactly 3 radio options, no "Khung thời gian" selectbox
# 4. Slider "Tự động làm mới" present, no checkbox
# 5. Tab "Lịch sử & Ngư trường" → "Nguồn điểm bản đồ" section present
# 6. Switch to "Lộ trình Live" → timeline slider floats at bottom of map
# 7. Map tooltips/zone events show e.g. "ST-97503-TS"
```

### Known risks / edge cases
- `mmsi_to_vessel_reg()` is purely deterministic/fake — DB has no real VN registration numbers.
  This is intentional for demo purposes. Real registry integration is deferred.
- Timeline overlay relies on `st.container(key="timeline_overlay")` + CSS `position:absolute`.
  Works in Streamlit ≥1.31; earlier versions may not support the key parameter.
- Bell popover uses `st.popover()` which requires Streamlit ≥1.31.

### Needs Claude deep review?
[ ] Yes  [x] No, safe to merge as-is — browser-verified on 2026-06-08, all 8 checks passed.

## 2026-06-08 — Thread codex/run-demo-check: Combined demo readiness check

### Status
[x] Done  [ ] Needs Claude review  [ ] Blocked

### Task completed
Added `scripts/run_demo_check.py`, a single pre-demo command that runs prerequisite and seed checks in isolated subprocesses, performs an inline read-only DuckDB row/violation check, prints `[1/3]...[2/3]...[3/3]`, and returns exit 0/1/2 for ready/warn/critical.

### Files changed
- `scripts/run_demo_check.py` — new combined readiness checker
- `context/TASK_BOARD.md` — claimed, closed, moved to Completed Threads, and cleared Active Threads
- `docs/ai-handoff.md` — this entry

### Files NOT touched (intentionally)
`scripts/check_prerequisites.py`, `scripts/validate_seeds.py`, `scripts/verify_duckdb.py`, all core files, `Context_Claude/`, and `LIVE_DEMO_GUIDE.md` were left untouched.

### How to test
```powershell
python scripts/run_demo_check.py
```

Observed result: prerequisites PASS, seed files PASS, database PASS (`558,958 rows, 2,615 violations`), exit code 0.

### Known risks / edge cases
The two subprocess checks use their existing exit contracts, so this wrapper maps any nonzero subprocess exit to a critical FAIL. The database check treats missing `raw_vms` or empty `raw_vms` as WARN, and DuckDB connection/query errors as FAIL.

### Needs Claude deep review?
[ ] Yes  [x] No, safe to merge as-is

## 2026-06-08 — Thread codex/test-transformer: Transformer validation tests

### Status
[x] Done  [ ] Needs Claude review  [ ] Blocked

### Task completed
Added focused public-API tests for `VmsTransformer.process()` validation behavior: static Type 5 drop, required-field drop, out-of-range latitude drop, bad timestamp drop, and H3 res-9 output.

### Files changed
- `processor-py/test_transformer.py` — new unittest file pinning `_validate` behavior and H3 resolution through the public transformer API
- `context/TASK_BOARD.md` — claimed, closed, moved to Completed Threads, and cleared Active Threads
- `docs/ai-handoff.md` — this entry

### Files NOT touched (intentionally)
`processor-py/transformer.py`, `processor-py/config.py`, and all core files were read only. `Context_Claude/` and `LIVE_DEMO_GUIDE.md` were left untouched.

### How to test
```powershell
cd processor-py
python -m unittest test_transformer.py -v
```

### Known risks / edge cases
Tests exercise validation through `process()`, so failures may also surface regressions in later transformer stages that depend on the minimal valid record shape.

### Needs Claude deep review?
[ ] Yes  [x] No, safe to merge as-is

## 2026-06-08 — Thread 019ea17d-903c-7593-be66-8e3c71db7d48: Processor LOG_LEVEL env var

### Status
[x] Done  [ ] Needs Claude review  [ ] Blocked

### Task completed
Verified `processor-py/run_ingest.py` logging level is controlled by `LOG_LEVEL`, accepting DEBUG/INFO/WARNING/ERROR case-insensitively and falling back to INFO for invalid values.

### Files changed
- `processor-py/run_ingest.py` — current HEAD already contains the LOG_LEVEL implementation; verified behavior with import-only checks
- `context/TASK_BOARD.md` — claimed, closed, moved to Completed Threads, and cleared Active Threads
- `docs/ai-handoff.md` — this entry

### Files NOT touched (intentionally)
`processor-py/config.py`, `processor-py/ingestor.py`, `processor-py/transformer.py`, and `LIVE_DEMO_GUIDE.md` were left untouched.

### How to test
```powershell
cd processor-py
$env:LOG_LEVEL='DEBUG'; python -c "import logging, run_ingest; print('ROOT_LEVEL', logging.getLevelName(logging.getLogger().level))"; Remove-Item Env:LOG_LEVEL
$env:LOG_LEVEL='WARNING'; python -c "import logging, run_ingest; print('ROOT_LEVEL', logging.getLevelName(logging.getLogger().level))"; Remove-Item Env:LOG_LEVEL
$env:LOG_LEVEL='ERROR'; python -c "import logging, run_ingest; print('ROOT_LEVEL', logging.getLevelName(logging.getLogger().level))"; Remove-Item Env:LOG_LEVEL
$env:LOG_LEVEL='VERBOSE'; python -c "import logging, run_ingest; print('ROOT_LEVEL', logging.getLevelName(logging.getLogger().level))"; Remove-Item Env:LOG_LEVEL
python -c "import logging, run_ingest; print('ROOT_LEVEL', logging.getLevelName(logging.getLogger().level))"
```

### Known risks / edge cases
Verification used import-only commands to avoid starting the blocking TCP ingest loop. Startup logging uses the configured level for WARNING/ERROR so the startup line remains visible even when INFO logs are suppressed. There is no remaining `git diff` for `processor-py/run_ingest.py` because the current HEAD already includes this implementation.

### Needs Claude deep review?
[ ] Yes  [x] No, safe to merge as-is

## 2026-06-08 — Thread 019ea17d-903c-7593-be66-8e3c71db7d48: Fleet summary data loader

### Status
[x] Done  [ ] Needs Claude review  [ ] Blocked

### Task completed
Added cached `load_fleet_summary()` to `dashboard/data_loaders.py`, using a read-only DuckDB query anchored to `MAX(timestamp)` and returning `total_vessels`, `active_5min`, and `violations_today` integer counts.

### Files changed
- `dashboard/data_loaders.py` — added `duckdb` import and appended `load_fleet_summary()`
- `context/TASK_BOARD.md` — claimed, closed, moved to Completed Threads, and cleared Active Threads
- `docs/ai-handoff.md` — this entry

### Files NOT touched (intentionally)
Core files were not edited. `dashboard/queries.py` and `dashboard/main.py` were left untouched. `LIVE_DEMO_GUIDE.md` was left untouched.

### How to test
```bash
cd dashboard
python -c "import sys; sys.path.insert(0,'.'); import data_loaders; result = data_loaders.load_fleet_summary.__wrapped__(); print(result); assert set(result) == {'total_vessels','active_5min','violations_today'}; assert all(isinstance(v, int) for v in result.values())"
```

### Known risks / edge cases
Importing cached Streamlit functions outside a Streamlit runtime prints expected `No runtime found` cache warnings; the direct `.__wrapped__()` verification returned integer counts successfully.

### Needs Claude deep review?
[ ] Yes  [x] No, safe to merge as-is

## 2026-06-08 — Thread 019ea17d-903c-7593-be66-8e3c71db7d48: Seed file integrity validator

### Status
[x] Done  [ ] Needs Claude review  [ ] Blocked

### Task completed
Added `scripts/validate_seeds.py`, a seed integrity checker for restricted-zone H3 JSON, water-mask JSON, vessel registry CSV, and the two AIS/Vessels parquet files.

### Files changed
- `scripts/validate_seeds.py` — new seed validation CLI script
- `context/TASK_BOARD.md` — claimed, closed, moved to Completed Threads, and cleared Active Threads
- `docs/ai-handoff.md` — this entry

### Files NOT touched (intentionally)
Core files were not edited. Seed JSON/CSV/parquet files were read only. `LIVE_DEMO_GUIDE.md` was left untouched.

### How to test
```bash
python scripts/validate_seeds.py
```

### Known risks / edge cases
`vietnam_vessels.csv` has a leading-space header (`" mmsi"`), so the validator strips headers before checking required columns. Water-mask validation checks non-empty res-9 metadata without sampling all H3 cells to keep runtime short.

### Needs Claude deep review?
[ ] Yes  [x] No, safe to merge as-is

## 2026-06-08 — Thread 019ea17d-903c-7593-be66-8e3c71db7d48: Dashboard query latency profiler

### Status
[x] Done  [ ] Needs Claude review  [ ] Blocked

### Task completed
Added `scripts/profile_queries.py`, a read-only dashboard query profiler that patches `dashboard/config.DB_PATH` before importing `queries.py`, runs four live query paths, and reports average/max latency plus row counts.

### Files changed
- `scripts/profile_queries.py` — new profiler CLI script
- `context/TASK_BOARD.md` — claimed, closed, moved to Completed Threads, and cleared Active Threads
- `docs/ai-handoff.md` — this entry

### Files NOT touched (intentionally)
Core files were not edited. `dashboard/queries.py` and `dashboard/config.py` were read only. `LIVE_DEMO_GUIDE.md` was left untouched.

### How to test
```bash
python scripts/profile_queries.py
python scripts/profile_queries.py --runs 10
python scripts/profile_queries.py --db nonexistent.db
```

### Known risks / edge cases
Task board names differ from source names. The profiler maps them to current functions: `load_live_dashboard_bundle(30)`, `load_active_violations()`, `load_violation_history(limit=75)`, and `load_live_zone_events(limit=20, minutes=10)`. Missing DB returns exit code 1.

### Needs Claude deep review?
[ ] Yes  [x] No, safe to merge as-is

## 2026-06-08 — Thread 019ea17d-903c-7593-be66-8e3c71db7d48: Transformer throughput benchmark

### Status
[x] Done  [ ] Needs Claude review  [ ] Blocked

### Task completed
Added `scripts/benchmark_ingest.py`, a synthetic throughput benchmark for `VmsTransformer.process()` across batch sizes 100, 500, 1,000, and 5,000 with configurable runs per size.

### Files changed
- `scripts/benchmark_ingest.py` — new benchmark CLI script
- `context/TASK_BOARD.md` — claimed, closed, moved to Completed Threads, and cleared Active Threads
- `docs/ai-handoff.md` — this entry

### Files NOT touched (intentionally)
Core files were not edited. `processor-py/transformer.py` and `processor-py/config.py` were read only. `LIVE_DEMO_GUIDE.md` was left untouched.

### How to test
```bash
python scripts/benchmark_ingest.py
python scripts/benchmark_ingest.py --runs 5
```

### Known risks / edge cases
Importing `transformer.py` also imports `config.py`, which loads seed sets before the benchmark starts; benchmark timing only wraps `VmsTransformer.process(records)`. Reported throughput is synthetic and uses empty restricted/water sets, as requested.

### Needs Claude deep review?
[ ] Yes  [x] No, safe to merge as-is

## 2026-06-08 — Thread 019ea17d-903c-7593-be66-8e3c71db7d48: Export violations CSV

### Status
[x] Done  [ ] Needs Claude review  [ ] Blocked

### Task completed
Added `scripts/export_violations.py`, a read-only DuckDB CSV exporter for `raw_vms WHERE is_violation = TRUE` with default DB path, required `--out`, optional parameterized `--since`, and fixed 8-column output.

### Files changed
- `scripts/export_violations.py` — new CLI exporter script
- `context/TASK_BOARD.md` — claimed, closed, moved to Completed Threads, and cleared Active Threads
- `docs/ai-handoff.md` — this entry

### Files NOT touched (intentionally)
Core files were not edited. `scripts/verify_duckdb.py`, `scripts/reset_db.py`, and current DuckDB contents were read only. `LIVE_DEMO_GUIDE.md` was left untouched.

### How to test
```bash
python scripts/export_violations.py --out "$env:TEMP\all_violations.csv"
python scripts/export_violations.py --out "$env:TEMP\recent_violations.csv" --since 2026-06-08T00:00:00
python scripts/export_violations.py --db nonexistent.db --out "$env:TEMP\x.csv"
```

### Known risks / edge cases
The sample CSV includes Vietnamese text in `risk_reason`; printing raw rows to a Windows cp1252 console can raise an encoding error, but the CSV is written as UTF-8. Missing DB returns exit code 1. Zero matching rows still writes a header-only CSV and exits 0.

### Needs Claude deep review?
[ ] Yes  [x] No, safe to merge as-is

## 2026-06-08 — Thread 019ea17d-903c-7593-be66-8e3c71db7d48: Pre-demo prerequisite checker

### Status
[x] Done  [ ] Needs Claude review  [ ] Blocked

### Task completed
Added `scripts/check_prerequisites.py`, a pre-demo checklist that prints PASS/WARN/INFO lines, exits 1 only for critical failures, and checks Python, ETL/dashboard packages, required seed files, optional dashboard data files, port 5000, and Cargo.

### Files changed
- `scripts/check_prerequisites.py` — new CLI checklist script
- `context/TASK_BOARD.md` — claimed, closed, moved to Completed Threads, and cleared Active Threads
- `docs/ai-handoff.md` — this entry

### Files NOT touched (intentionally)
Core files were not edited. `requirements.txt`, `data/seeds/`, and `data/geo/` were read only. `LIVE_DEMO_GUIDE.md`, `benchmarks/`, Rust source, and processor/dashboard Python files were left untouched.

### How to test
```bash
python scripts/check_prerequisites.py
```

### Known risks / edge cases
Current critical count is 7/7: Python version, 3 ETL packages, and 3 seed files. Dashboard packages, historical/geo seed files, port 5000, and Cargo are non-fatal warnings/info per the approved plan.

### Needs Claude deep review?
[ ] Yes  [x] No, safe to merge as-is

## 2026-06-08 — Thread 019ea17d-903c-7593-be66-8e3c71db7d48: Water mask unit tests

### Status
[x] Done  [ ] Needs Claude review  [ ] Blocked

### Task completed
Appended four focused tests to the existing `water_mask.rs` test module covering real seed loading, missing-file permissive fallback, deterministic one-cell mask true/false behavior, and the restricted-zone water exception.

### Files changed
- `sim-rust/src/water_mask.rs` — appended unit tests only; production water-mask logic unchanged
- `context/TASK_BOARD.md` — claimed, closed, moved to Completed Threads, and cleared Active Threads
- `docs/ai-handoff.md` — this entry

### Files NOT touched (intentionally)
No other Rust source files were edited. `sim-rust/src/config.rs` and `data/seeds/vietnam_water_h3_res9.json` were read only. `LIVE_DEMO_GUIDE.md`, `benchmarks/`, and Python files were left untouched.

### How to test
```bash
cd sim-rust
cargo test water_mask -- --nocapture
```

### Known risks / edge cases
The first sandboxed `cargo test` attempt failed with `Access is denied` writing under `sim-rust/target`; rerunning with approved escalation succeeded. The real seed-load test depends on `../data/seeds/vietnam_water_h3_res9.json` existing from the `sim-rust/` working directory.

### Needs Claude deep review?
[ ] Yes  [x] No, safe to merge as-is

## 2026-06-08 — Thread 019ea17d-903c-7593-be66-8e3c71db7d48: Trip assignment tests

### Status
[x] Done  [ ] Needs Claude review  [ ] Blocked

### Task completed
Added public-API tests for `VmsTransformer.process()` trip assignment covering first-trip format, within-gap reuse, exact 6-hour boundary, over-gap rollover, invalid timestamp drop, and cross-batch state retention.

### Files changed
- `processor-py/test_trip.py` — new unittest file for trip assignment behavior
- `context/TASK_BOARD.md` — claimed, closed, moved to Completed Threads, and cleared Active Threads
- `docs/ai-handoff.md` — this entry

### Files NOT touched (intentionally)
Core files were not edited. `processor-py/transformer.py` and `processor-py/config.py` were read only. `LIVE_DEMO_GUIDE.md` was left untouched.

### How to test
```bash
python -m unittest processor-py/test_trip.py
```

### Known risks / edge cases
Task board note mentioned a 4-hour gap and `>=` rollover, but current source uses `config.TRIP_GAP_HOURS = 6` and creates a new trip only when the gap is strictly greater than 6 hours. Tests pin the current source behavior. `timestamp=None` is dropped by validation before trip assignment, so it is tested through the public `process()` result returning `None`.

### Needs Claude deep review?
[ ] Yes  [x] No, safe to merge as-is

## 2026-06-08 — Thread 019ea17d-903c-7593-be66-8e3c71db7d48: Dashboard formatter tests

### Status
[x] Done  [ ] Needs Claude review  [ ] Blocked

### Task completed
Added standalone tests for the existing dashboard formatter helpers covering alert speed formatting, risk badge class mapping, vessel identifier formatting, and timestamp formatting/parsing.

### Files changed
- `scripts/test_formatters.py` — new unittest script importing `dashboard/formatters.py` read-only
- `context/TASK_BOARD.md` — claimed and closed this Codex task
- `docs/ai-handoff.md` — this entry

### Files NOT touched (intentionally)
Core files were not edited. `dashboard/formatters.py` was read only. `LIVE_DEMO_GUIDE.md` was left untouched.

### How to test
```bash
python scripts/test_formatters.py
```

### Known risks / edge cases
Task spec named `format_speed`, `format_risk_badge`, `format_vessel_flag`, and `format_timestamp`, but those exact functions do not exist in `dashboard/formatters.py`. Tests target the current equivalents: `fmt_alert_speed`, `risk_badge_class`, `fmt_alert_mmsi`, `fmt_alert_time`, and `parse_timestamp`.

### Needs Claude deep review?
[ ] Yes  [x] No, safe to merge as-is

## 2026-06-07 — Thread 019ea17d-903c-7593-be66-8e3c71db7d48: DuckDBWriter unit tests

### Status
[x] Done  [ ] Needs Claude review  [ ] Blocked

### Task completed
Added focused `DuckDBWriter` unit tests covering schema initialization, raw_vms migration without deleting existing rows, and successful Polars `write_batch` inserts.

### Files changed
- `processor-py/test_storage.py` — new unittest file for DuckDBWriter storage behavior
- `context/TASK_BOARD.md` — claimed and closed this Codex task
- `docs/ai-handoff.md` — this entry

### Files NOT touched (intentionally)
Core files were not edited. `processor-py/storage.py` was read only. `LIVE_DEMO_GUIDE.md` was left untouched.

### How to test
```bash
python -m unittest processor-py/test_storage.py
```

### Known risks / edge cases
The migration test asserts representative migrated columns rather than every raw_vms column.

### Needs Claude deep review?
[ ] Yes  [x] No, safe to merge as-is

## 2026-06-07 — Thread codex/verify-duckdb-runbook: Add DuckDB verifier to demo runbook

### Status
[x] Done  [ ] Needs Claude review  [ ] Blocked

### Task completed
Documented `python scripts/verify_duckdb.py` in `DEMO_RUNBOOK.md` Quick Reference and Expected Outputs so demo users can verify DuckDB row counts and summary metrics.

### Files changed
- `DEMO_RUNBOOK.md` — added DuckDB verification command and expected output description
- `context/TASK_BOARD.md` — claimed and closed the Codex task
- `docs/ai-handoff.md` — this entry

### Files NOT touched (intentionally)
Core files not edited. `scripts/verify_duckdb.py` was read and executed only.

### How to test
```bash
python scripts/verify_duckdb.py
```

### Known risks / edge cases
None.

### Needs Claude deep review?
[ ] Yes  [x] No, safe to merge as-is

## 2026-06-07 — Thread codex/reset-db-worker: Ingestor + dashboard query tests

### Status
[x] Done  [ ] Needs Claude review  [ ] Blocked

### Task completed
Added `processor-py/test_ingestor.py` (5 unittest cases via `VmsTransformer.process()`) and
`scripts/test_dashboard_queries.py` (3 test classes covering all major query functions against
a temp DuckDB). All tests pass. No core files touched.

### Files changed
- `processor-py/test_ingestor.py` — new; 5 cases: missing field, lat/lon range, invalid msg_type, all-invalid batch
- `scripts/test_dashboard_queries.py` — new; snapshot tests for live bundle, alerts, zone events, trip, trail, timeline
- `context/TASK_BOARD.md` — marked both tasks done
- `docs/ai-handoff.md` — this entry

### Files NOT touched (intentionally)
`processor-py/transformer.py`, `processor-py/ingestor.py`, `dashboard/queries.py` — read only.

### How to test
```bash
python -m unittest processor-py/test_ingestor.py
python scripts/test_dashboard_queries.py
```

### Known risks / edge cases
`test_dashboard_queries.py` patches `queries._MAX_RETRIES = 1` — fragile if that attribute
is renamed in queries.py. Dashboard test uses pandas (OK — in scripts/, not processor-py/).

### Claude review notes
- No code changes needed. Both files approved as-is.
- `sys.path.insert` in test_ingestor.py is module-level (runs once) — no guard needed.
- `test_dashboard_queries.py` uses try/finally sys.path cleanup correctly.
- `pandas` import in scripts/test_dashboard_queries.py — allowed (not in processor-py/).
- Merged to main 2026-06-07.

## 2026-06-07 — Thread codex/reset-db-worker: DB reset script

### Status
[x] Done  [ ] Needs Claude review  [ ] Blocked

### Task completed
Added `scripts/reset_db.py`, which clears `raw_vms`, `vessel_static`, and `zone_events` while
preserving `vessels_registry`. Script initializes/migrates schema first, supports
`--db PATH [--skip-seed]`, and runs `scripts/seed_history.py` by default.

### Files changed
- `scripts/reset_db.py` — new reset CLI script
- `context/TASK_BOARD.md` — marked task done
- `docs/ai-handoff.md` — this entry

### Files NOT touched (intentionally)
Core files not edited. `processor-py/storage.py` imported by new script only to initialize schema.

### How to test
```bash
python scripts/reset_db.py --db .tmp/reset_test.db --skip-seed
python scripts/reset_db.py --db data/db/ocean_guard.db   # full path with seed files
```

### Known risks / edge cases
Full seed path not run in Codex worktree (no `data/` dir). If `seed_history.py` fails,
reset has already completed — DB will be empty. Use `--skip-seed` then seed manually if needed.

### Claude review notes
- `sys.path.insert` guard added (`if str(PROCESSOR_DIR) not in sys.path`) — minor fix applied before merge.
- DuckDBWriter connection lifecycle verified safe (local conn, closed in try/finally).
- Approved and merged to main 2026-06-07.
