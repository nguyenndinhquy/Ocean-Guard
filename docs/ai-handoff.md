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
