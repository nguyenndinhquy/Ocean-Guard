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

<!-- Codex: append your entry here after each thread -->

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
