# Ocean Guard — Parallel Task Board

> **Purpose:** Assign isolated tasks to Codex threads. Claude reads this when planning or reviewing.
> For overall project completion status, see `context/STATE.md`.
> Last updated: 2026-06-06

---

## How to Use (Codex)

1. Read this file → find a task with status `[ ]` that fits your scope.
2. Mark it `[~]` and add your Thread ID.
3. Check **Allowed files** — stay strictly within that scope.
4. Implement → verify locally.
5. Fill in `docs/ai-handoff.md` with your thread summary.
6. Mark task `[x]` here when done.

> **Rule:** If your task requires touching a **Core file** (see ownership map below),
> stop. Add a note in `docs/ai-handoff.md` flagging it for Claude, and mark `[!]`.

---.

## Active Threads

| Thread | Task                  | Allowed files | Do NOT touch | Status |
| ------ | --------------------- | ------------- | ------------ | ------ |
| —      | _(no active threads)_ | —             | —            | —      |

> **Max recommended parallel threads: 3–4.**
> Never assign two threads to the same file.

---

## Backlog (tasks suitable for Codex)

Add tasks here that are small, isolated, and don't require core logic changes.

| Task                                                        | Scope                                     | Notes                                                                                                                                                          |
| ----------------------------------------------------------- | ----------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| ~~`scripts/reset_db.py` — DB reset script~~                 | ~~`scripts/reset_db.py` (new)~~           | ✅ Done — merged 2026-06-07                                                                                                                                    |
| ~~`processor-py/test_ingestor.py` — ingestor validation tests~~ | ~~`processor-py/test_ingestor.py` (new)~~     | ✅ Done — merged 2026-06-07 |
| ~~Dashboard query snapshot test~~                               | ~~`scripts/test_dashboard_queries.py` (new)~~ | ✅ Done — merged 2026-06-07 |
| `processor-py/test_storage.py` — DuckDBWriter unit tests | `processor-py/test_storage.py` (new) | Test: schema init tạo đủ 4 tables; migration thêm cột mới không xóa dữ liệu cũ; write_batch thành công. Không dùng pandas |
| Add `verify_duckdb.py` step to DEMO_RUNBOOK | `DEMO_RUNBOOK.md` | Thêm bước "python scripts/verify_duckdb.py" vào section "Quick Reference" và "Expected Outputs". Chỉ đọc + edit DEMO_RUNBOOK.md |
| `scripts/test_formatters.py` — dashboard formatter tests | `scripts/test_formatters.py` (new) | Test `dashboard/formatters.py`: format_speed, format_risk_badge, format_vessel_flag, format_timestamp. Import trực tiếp, không cần Streamlit |

---

## File Ownership Map

### Core files — Claude only

> Codex **must not edit** these without explicit owner/Claude approval.

| File                          | Reason                                   |
| ----------------------------- | ---------------------------------------- |
| `processor-py/transformer.py` | Core `is_violation` / `is_fishing` logic |
| `processor-py/ingestor.py`    | TCP ingest pipeline                      |
| `processor-py/config.py`      | Config constants (H3 res, zone paths)    |
| `sim-rust/src/simulator.rs`   | Vessel simulation loops                  |
| `sim-rust/src/main.rs`        | Simulator entry point + task spawning    |
| `sim-rust/src/scenario.rs`    | Scenario evaluation logic                |
| `dashboard/main.py`           | Dashboard UI orchestration               |
| `dashboard/queries.py`        | DuckDB query logic                       |

### Safe files — Codex OK

| Files                          | Notes                                     |
| ------------------------------ | ----------------------------------------- |
| `docs/`                        | All documentation                         |
| `README.md`, `DEMO_RUNBOOK.md` | Runbooks, setup guides                    |
| `scripts/` (non-pipeline)      | Helper/seed/eval scripts                  |
| `processor-py/test_*.py`       | Test files                                |
| `sim-rust/src/*.rs` tests only | Unit tests appended inside existing files |
| `context/TASK_BOARD.md`        | This file — Codex updates thread status   |
| `docs/ai-handoff.md`           | Handoff log — Codex appends entries       |

---

## Merge Protocol

```
Codex thread done
  → fill docs/ai-handoff.md
  → mark [x] in TASK_BOARD.md

Claude review
  → read docs/ai-handoff.md (latest entry)
  → run git diff on changed files
  → check core file integrity
  → flag issues or approve

Owner
  → manual smoke test
  → git add <specific files> && git commit
```

---

## Completed Threads

| Date       | Thread                   | Task                           | Result                                                                                               |
| ---------- | ------------------------ | ------------------------------ | ---------------------------------------------------------------------------------------------------- |
| 2026-06-07 | codex/reset-db-worker    | `processor-py/test_ingestor.py` + `scripts/test_dashboard_queries.py` | 5 ingestor tests + 3 dashboard query snapshot tests; all pass; merged to main |
| 2026-06-07 | codex/reset-db-worker    | `scripts/reset_db.py`          | Reset script created; `--skip-seed` verified; sys.path guard added by Claude review; merged to main  |
| 2026-06-06 | Claude                   | Update README setup section    | `README.md` updated: prerequisites, correct run order, Scenario Eval section, Tests section          |
| 2026-06-06 | Claude                   | Add DuckDB verification SQL    | `scripts/verify_duckdb.py` created; verified on live DB (558k rows, 2,615 violations)                |
| 2026-06-06 | Claude                   | `is_violation` edge case tests | `test_analytics.py` +2 tests: fishing-outside-zone→False, suspected_fishing-in-zone→True; 12/12 pass |
