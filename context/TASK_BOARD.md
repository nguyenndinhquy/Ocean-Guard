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

---

## Active Threads

| Thread | Task | Allowed files | Do NOT touch | Status |
|--------|------|---------------|--------------|--------|
| — | *(no active threads)* | — | — | — |

> **Max recommended parallel threads: 3–4.**
> Never assign two threads to the same file.

---

## Backlog (tasks suitable for Codex)

Add tasks here that are small, isolated, and don't require core logic changes.

| Task | Scope | Notes |
|------|-------|-------|
| Update README setup section | `README.md` | Verify commands match DEMO_RUNBOOK.md |
| Add DuckDB verification SQL | `scripts/verify_duckdb.py` (new) | Query raw_vms, zone_events row counts |
| Write processor-py unit test for `is_violation` edge case | `processor-py/test_analytics.py` | Must not import pandas |
| Review DEMO_RUNBOOK.md for accuracy | `DEMO_RUNBOOK.md` | Read-only review + inline edits |

---

## File Ownership Map

### Core files — Claude only

> Codex **must not edit** these without explicit owner/Claude approval.

| File | Reason |
|------|--------|
| `processor-py/transformer.py` | Core `is_violation` / `is_fishing` logic |
| `processor-py/ingestor.py` | TCP ingest pipeline |
| `processor-py/config.py` | Config constants (H3 res, zone paths) |
| `sim-rust/src/simulator.rs` | Vessel simulation loops |
| `sim-rust/src/main.rs` | Simulator entry point + task spawning |
| `sim-rust/src/scenario.rs` | Scenario evaluation logic |
| `dashboard/main.py` | Dashboard UI orchestration |
| `dashboard/queries.py` | DuckDB query logic |

### Safe files — Codex OK

| Files | Notes |
|-------|-------|
| `docs/` | All documentation |
| `README.md`, `DEMO_RUNBOOK.md` | Runbooks, setup guides |
| `scripts/` (non-pipeline) | Helper/seed/eval scripts |
| `processor-py/test_*.py` | Test files |
| `sim-rust/src/*.rs` tests only | Unit tests appended inside existing files |
| `context/TASK_BOARD.md` | This file — Codex updates thread status |
| `docs/ai-handoff.md` | Handoff log — Codex appends entries |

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

| Date | Thread | Task | Result |
|------|--------|------|--------|
| — | — | *(none yet)* | — |
