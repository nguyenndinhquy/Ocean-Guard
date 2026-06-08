# Ocean Guard — Parallel Task Board

> **Purpose:** Assign isolated tasks to Codex threads. Claude reads this when planning or reviewing.
> For overall project completion status, see `context/STATE.md`.
> Last updated: 2026-06-08 (session-h)

---

## How to Use (Codex)

1. Read this file -> find a task with status `[ ]` that fits your scope.
2. Mark it `[~]` and add your Thread ID.
3. Check **Allowed files** -- stay strictly within that scope.
4. Implement -> verify locally.
5. Fill in `docs/ai-handoff.md` with your thread summary.
6. Mark task `[x]` here when done.

> **Rule:** If your task requires touching a **Core file** (see ownership map below),
> stop. Add a note in `docs/ai-handoff.md` flagging it for Claude, and mark `[!]`.

---

## Active Threads

| Thread | Task | Allowed files | Do NOT touch | Status |
| ------ | ---- | ------------- | ------------ | ------ |
| -- | _(no active threads)_ | -- | -- | -- |

> **Max recommended parallel threads: 3-4.**
> Never assign two threads to the same file.

---

## Backlog (tasks suitable for Codex)

Add tasks here that are small, isolated, and don't require core logic changes.

| Task | Scope | Notes |
| ---- | ----- | ----- |
| ~~`scripts/reset_db.py`~~ | ~~`scripts/reset_db.py` (new)~~ | Done 2026-06-07 |
| ~~`processor-py/test_ingestor.py`~~ | ~~`processor-py/test_ingestor.py` (new)~~ | Done 2026-06-07 |
| ~~Dashboard query snapshot test~~ | ~~`scripts/test_dashboard_queries.py` (new)~~ | Done 2026-06-07 |
| ~~Add `verify_duckdb.py` step to DEMO_RUNBOOK~~ | ~~`DEMO_RUNBOOK.md`~~ | Done 2026-06-07 |
| ~~`processor-py/test_storage.py` -- DuckDBWriter unit tests~~ | ~~`processor-py/test_storage.py` (new)~~ | Done 2026-06-07 |
| ~~`scripts/test_formatters.py` -- dashboard formatter tests~~ | ~~`scripts/test_formatters.py` (new)~~ | Done 2026-06-08 |
| ~~`processor-py/test_trip.py` -- trip assignment unit tests~~ | ~~`processor-py/test_trip.py` (new)~~ | Done 2026-06-08 |
| ~~`sim-rust` -- water_mask unit tests~~ | ~~`sim-rust/src/water_mask.rs` (append `#[cfg(test)]` block)~~ | Done 2026-06-08 |
| ~~`scripts/check_prerequisites.py` -- pre-demo checklist~~ | ~~`scripts/check_prerequisites.py` (new)~~ | Done 2026-06-08 |
| ~~`scripts/export_violations.py` -- export violations to CSV~~ | ~~`scripts/export_violations.py` (new)~~ | Done 2026-06-08 |
| ~~`scripts/benchmark_ingest.py` -- transformer throughput benchmark~~ | ~~`scripts/benchmark_ingest.py` (new)~~ | Done 2026-06-08 |
| ~~`scripts/validate_seeds.py` -- seed file integrity check~~ | ~~`scripts/validate_seeds.py` (new)~~ | Done 2026-06-08 |
| ~~`scripts/profile_queries.py` -- dashboard query latency profiler~~ | ~~`scripts/profile_queries.py` (new)~~ | Done 2026-06-08 |
| ~~`dashboard/data_loaders.py` -- them `load_fleet_summary()`~~ | ~~`dashboard/data_loaders.py` (append 1 ham)~~ | Done 2026-06-08 |
| ~~`processor-py/run_ingest.py` -- LOG_LEVEL env var~~ | ~~`processor-py/run_ingest.py` (edit)~~ | Done 2026-06-08 |
| ~~`dashboard/data_loaders.py` -- fix `load_fleet_summary()` dead code~~ | ~~`dashboard/data_loaders.py` (edit)~~ | Done 2026-06-08 — removed function + `import duckdb` (owner chose Option B: delete) |
| ~~`processor-py/test_transformer.py` -- `_validate` stage unit tests~~ | ~~`processor-py/test_transformer.py` (new)~~ | Done 2026-06-08 — 5 tests cover Type 5 drop, required-field drop, out-of-range lat drop, bad timestamp drop, and H3 resolution 9. |
| ~~`scripts/run_demo_check.py` -- combined demo readiness check~~ | ~~`scripts/run_demo_check.py` (new)~~ | Done 2026-06-08 — subprocess checks prerequisites/seeds, inline DuckDB row check, prints `[1/3]...[2/3]...[3/3]`, exit 0/1/2. |
| `scripts/generate_thesis_numbers.py` -- performance report for thesis | `scripts/generate_thesis_numbers.py` (new) | Import `bench()` từ `benchmark_ingest.py` (batch 100/500/1k/5k). Import và time 4 queries từ `profile_queries.py` logic. Save `benchmarks/results/thesis_perf_YYYYMMDD.md` với 2 Markdown tables (throughput + query latency). Skip query section gracefully nếu DB không có. |
| `docs/implementation/processor-py-state.md` -- add LOG_LEVEL section | `docs/implementation/processor-py-state.md` (edit) | Add LOG_LEVEL env var section (DEBUG/INFO/WARNING/ERROR, default INFO, set in `run_ingest.py`). Update "Last updated" date. (`dashboard-state.md` đã được Claude cập nhật 2026-06-08.) |
| `scripts/test_formatters.py` -- extend với VN vessel reg tests | `scripts/test_formatters.py` (edit) | Thêm ≥3 test cases cho: `mmsi_to_vessel_reg()` (kiểm tra format `XX-NNNNN-TS`, tính deterministic, edge case mmsi=0), `vessel_display_name()` (ưu tiên vessel_name, fallback biển số), `fmt_alert_mmsi()` (None → "N/A", valid int → biển số). Chạy `python -m unittest scripts/test_formatters.py -v` phải pass. |

---

## File Ownership Map

### Core files -- Claude only

> Codex **must not edit** these without explicit owner/Claude approval.

| File | Reason |
| ---- | ------ |
| `processor-py/transformer.py` | Core is_violation / is_fishing logic |
| `processor-py/ingestor.py` | TCP ingest pipeline |
| `processor-py/config.py` | Config constants (H3 res, zone paths) |
| `sim-rust/src/simulator.rs` | Vessel simulation loops |
| `sim-rust/src/main.rs` | Simulator entry point + task spawning |
| `sim-rust/src/scenario.rs` | Scenario evaluation logic |
| `dashboard/main.py` | Dashboard UI orchestration |
| `dashboard/queries.py` | DuckDB query logic |

### Safe files -- Codex OK

| Files | Notes |
| ----- | ----- |
| `docs/` | All documentation |
| `README.md`, `DEMO_RUNBOOK.md` | Runbooks, setup guides |
| `scripts/` (non-pipeline) | Helper/seed/eval scripts |
| `processor-py/test_*.py` | Test files |
| `sim-rust/src/*.rs` tests only | Unit tests appended inside existing files |
| `context/TASK_BOARD.md` | This file -- Codex updates thread status |
| `docs/ai-handoff.md` | Handoff log -- Codex appends entries |
| `dashboard/data_loaders.py` | Data fetch helpers (non-query logic) |
| `dashboard/formatters.py` | Display formatters |
| `processor-py/run_ingest.py` | Entry point config only |

---

## Merge Protocol

```
Codex thread done
  => fill docs/ai-handoff.md
  => mark [x] in TASK_BOARD.md

Claude review
  => read docs/ai-handoff.md (latest entry)
  => run git diff on changed files
  => check core file integrity
  => flag issues or approve

Owner
  => manual smoke test
  => git add <specific files> && git commit
```

---

## Completed Threads

| Date | Thread | Task | Result |
| ---- | ------ | ---- | ------ |
| 2026-06-08 | codex/run-demo-check | `scripts/run_demo_check.py` -- combined demo readiness check | Added combined readiness script; `python scripts/run_demo_check.py` passes with exit 0 |
| 2026-06-08 | codex/test-transformer | `processor-py/test_transformer.py` -- `_validate` stage unit tests | Added 5 public-API validation tests; `python -m unittest test_transformer.py -v` passes |
| 2026-06-08 | Claude | `dashboard/data_loaders.py` -- remove `load_fleet_summary()` dead code | Deleted 41-line function + `import duckdb`; sidebar fleet summary unchanged (uses live bundle from queries.py) |
| 2026-06-08 | 019ea17d (Codex) | `processor-py/run_ingest.py` -- LOG_LEVEL env var | LOG_LEVEL DEBUG/INFO/WARNING/ERROR + invalid fallback verified via import-only checks |
| 2026-06-08 | 019ea17d (Codex) | `dashboard/data_loaders.py` -- them `load_fleet_summary()` | Cached read-only fleet summary loader added; direct import verify returned int counts |
| 2026-06-08 | 019ea17d (Codex) | `scripts/validate_seeds.py` -- seed file integrity check | Seed integrity validator added; `python scripts/validate_seeds.py` passes 5/5 checks |
| 2026-06-08 | 019ea17d (Codex) | `scripts/profile_queries.py` -- dashboard query latency profiler | Dashboard query profiler added; default, `--runs 10`, and missing DB checks verified |
| 2026-06-08 | 019ea17d (Codex) | `scripts/benchmark_ingest.py` -- transformer throughput benchmark | Synthetic VmsTransformer benchmark added; default and `--runs 5` runs verified with all 4 batch sizes |
| 2026-06-08 | 019ea17d (Codex) | `scripts/export_violations.py` -- export violations to CSV | Read-only CSV exporter added; exported 2,615 rows on default DB; `--since` and missing DB checks verified |
| 2026-06-08 | 019ea17d (Codex) | `scripts/check_prerequisites.py` -- pre-demo checklist | Pre-demo PASS/WARN/INFO checker added; `python scripts/check_prerequisites.py` exits 0 with 7/7 critical checks |
| 2026-06-08 | 019ea17d (Codex) | `sim-rust` -- water_mask unit tests | 4 tests appended to existing water_mask test module; `cargo test water_mask -- --nocapture` 12/12 pass |
| 2026-06-08 | 019ea17d (Codex) | `processor-py/test_trip.py` -- trip assignment unit tests | 6 tests: first trip, within gap, exact 6h boundary, over-gap rollover, invalid timestamp drop, cross-batch state; 6/6 pass |
| 2026-06-08 | 019ea17d (Codex) | `scripts/test_formatters.py` -- dashboard formatter tests | 4 tests for existing formatter functions; 4/4 pass |
| 2026-06-07 | 019ea17d (Codex) | `processor-py/test_storage.py` -- DuckDBWriter unit tests | 3 tests: schema init, migration data-safe, write_batch; 3/3 pass |
| 2026-06-07 | codex/verify-duckdb-runbook | Add verify_duckdb.py step to DEMO_RUNBOOK | Documented in Quick Reference + Expected Outputs; spot-check passed |
| 2026-06-07 | codex/reset-db-worker | test_ingestor.py + test_dashboard_queries.py | 5 ingestor tests + 3 query snapshot tests; all pass |
| 2026-06-07 | codex/reset-db-worker | scripts/reset_db.py | Reset script; --skip-seed verified; merged to main |
| 2026-06-06 | Claude | Update README setup section | Prerequisites, correct run order, Scenario Eval + Tests sections |
| 2026-06-06 | Claude | Add DuckDB verification SQL | scripts/verify_duckdb.py; verified 558k rows, 2,615 violations |
| 2026-06-06 | Claude | is_violation edge case tests | test_analytics.py +2 tests; 12/12 pass |
