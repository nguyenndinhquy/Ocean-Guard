# Ocean Guard — Parallel Task Board

> **Purpose:** Assign isolated tasks to Codex threads. Claude reads this when planning or reviewing.
> For overall project completion status, see `context/STATE.md`.
> Last updated: 2026-06-08 (session-i)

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
| codex/thesis-numbers | `scripts/generate_thesis_numbers.py` -- performance report for thesis | `scripts/generate_thesis_numbers.py`, `context/TASK_BOARD.md`, `docs/ai-handoff.md` | Core files; `sim-rust/src/config.rs`; untracked guide/context files | [~] |

> **Max recommended parallel threads: 3-4.**
> Never assign two threads to the same file.

---

## Backlog (tasks suitable for Codex)

Add tasks here that are small, isolated, and don't require core logic changes.

| Task | Scope | Notes |
| ---- | ----- | ----- |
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

> Chi tiết đầy đủ xem `docs/ai-handoff.md`. Chỉ giữ 5 entries gần nhất ở đây.

| Date | Thread | Task | Result |
| ---- | ------ | ---- | ------ |
| 2026-06-08 | Claude (session-i) | Dashboard UX wave-2: bell popover, Vi phạm filter, VN alerts, zone tooltips, H3 timeline, timeline slider | Sidebar + map hoạt động ổn; 501 tàu, 453 active; DOM verified |
| 2026-06-08 | codex/run-demo-check | `scripts/run_demo_check.py` | Combined readiness script; exit 0 with all checks passing |
| 2026-06-08 | codex/test-transformer | `processor-py/test_transformer.py` | 5 validation tests; all pass |
| 2026-06-08 | 019ea17d (Codex) | 10 script/test tasks (benchmark, validate_seeds, export, profile, water_mask, test_trip, test_formatters, LOG_LEVEL, check_prerequisites, run_demo_check) | All verified; see ai-handoff.md for details |
| 2026-06-06–07 | Claude + Codex | Demo runbook, DuckDB verify, is_violation tests, reset_db, test_ingestor, test_storage, README | Sessions C–F complete; all 7 MVP criteria ✅ |
