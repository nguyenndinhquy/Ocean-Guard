# Repository Guidelines — Ocean Guard

## Agent Roles

| Agent | Primary role |
|-------|-------------|
| **Claude Code** | Plan Mode + core implementation + deep review before merge |
| **Grok Build**  | Parallel execution via subagents + worktree isolation (safe files only) |
| **Codex** | Single-file implementation + mandatory verify loop (safe files only) |

---

## Grok Build Protocol

> Follow this when running as Grok Build.

### 1 — Find your task plan
Plans are saved by Claude Code in `docs/plans/` (one `.md` per approved task). Load the assigned plan file:
```
/plan @docs/plans/YYYY-MM-DD-<task-slug>.md
```
Do not start implementing until you have confirmed the plan and the owner has approved.

### 2 — Safe files only
Grok Build is restricted to the same safe files as Codex (see list below).
**Never touch core files** — if your task requires them, stop and flag to Claude Code.

### 3 — Recommended execution flags
```bash
# Sandbox to prevent writes outside project directory
grok --sandbox workspace

# For parallel exploration
# Use spawn_subagent with capability_mode="read-write" + isolation="worktree"
# Assign one subagent per independent file/module
```

### 4 — Verification before handoff
Run the exact `verify` command from the plan file before marking done.
Show diff output and verification result to the owner.

### 5 — Handoff
Append entry to `docs/ai-handoff.md`. Mark task `[x]` in `context/TASK_BOARD.md`.

---

## Codex Thread Protocol

> Follow this when running as a Codex thread (parallel worker).

### 1 — Claim a task
- Read `context/TASK_BOARD.md` → find a task with status `[ ]`.
- Mark it `[~]` and add your Thread ID in the table.
- Check the **Allowed files** and **Do NOT touch** columns — these are your hard boundaries.

### 2 — Core file protection rule
The following files are **Claude-only** (applies to Codex AND Grok Build). Do not edit them without flagging first:

```
processor-py/transformer.py    processor-py/ingestor.py
processor-py/config.py         sim-rust/src/simulator.rs
sim-rust/src/main.rs           sim-rust/src/scenario.rs
dashboard/main.py              dashboard/queries.py
```

Safe files (Codex and Grok Build may edit freely):
```
docs/                          context/TASK_BOARD.md
README.md  DEMO_RUNBOOK.md     docs/ai-handoff.md
scripts/  (non-pipeline)       processor-py/test_*.py
dashboard/formatters.py        dashboard/styles.css
dashboard/sidebar.py           dashboard/state.py
dashboard/vessel_panel.py      dashboard/data_loaders.py
dashboard/layers.py            dashboard/config.py
dashboard/geo_layers.py        dashboard/pages/
benchmarks/                    docs/plans/
```

If your task requires a core file → **stop**, add a note to
`docs/ai-handoff.md` requesting Claude review, and mark the thread `[!]` in TASK_BOARD.md.

### 3 — Implement (stay in scope)
- Only edit files listed under "Allowed files" for your task.
- If a change would be cleaner in a core file, note it in handoff.md instead.

### 4 — Write handoff note
When done, append an entry to `docs/ai-handoff.md` using the template at the top of that file:
- Files changed + why
- How to test
- Known risks
- Whether Claude deep review is needed

### 5 — Mark task done
Set thread status to `[x]` in `context/TASK_BOARD.md`.

---

## Session Start (all agents)

Before writing any code, load in this order:

1. `context/STATE.md` — current stage, task list (pick `[~]` or highest P0 `[ ]`)
2. `context/RULES.md` — coding rules, scope constraints, business logic
3. Task-specific:
   - processor → `docs/implementation/processor-py-state.md` (ingest/transform implementation state) + `context/SPEC.md` (wire protocol, DuckDB schema, compliance rules)
   - simulator → `docs/implementation/sim-rust-state.md` (Rust sim decisions + vessel/scenario state)
   - dashboard → `docs/implementation/dashboard-state.md` (UI component state, layer config)
   - thesis → `context/THESIS.md` (defense requirements, research context)
4. Analyze this feature request and propose an implementation plan. Do not edit files. Only read and analyze. Wait for owner to confirm plan before writing code.

After every session: mark task `[x]`/`[v]` in `context/STATE.md`, update relevant `docs/implementation/` file.

---

## Project Structure & Module Organization

`ocean-guard` is split into three runnable modules:

- `sim-rust/`: Rust AIS simulator (`src/main.rs` entry point, vessel/message/simulator logic under `src/`).
- `processor-py/`: Python ingest + transform + DuckDB storage (`run_ingest.py` entry point).
- `dashboard/`: Streamlit monitoring UI (`main.py` entry point, query/layer helpers in sibling files).

Data assets live in `data/`:

- `data/seeds/`: seed JSON/CSV inputs.
- `data/geo/eez` and `data/geo/fao`: required geospatial files (not fully tracked in git).

## Build, Test, and Development Commands

- `pip install -r requirements.txt`: install Python dependencies for processor and dashboard.
- `cd processor-py; python run_ingest.py`: start TCP ingest pipeline and DuckDB writer.
- `cd sim-rust; cargo run`: start AIS simulator — default 500 vessels (supports `SERVER_ADDR`, `VESSEL_COUNT`, `SIM_SEED`, `TICK_INTERVAL_SCALE`).
- `cd dashboard; streamlit run main.py`: launch monitoring dashboard.
- `cd sim-rust; cargo check && cargo test`: Rust compile/test pass before PRs.
- `cd sim-rust; cargo fmt && cargo clippy -- -D warnings`: enforce Rust formatting/lint quality.

## Coding Style & Naming Conventions

- Python: 4-space indentation, `snake_case` for functions/variables, descriptive module names (`ingestor.py`, `transformer.py`).
- Rust: standard `rustfmt`, `snake_case` for functions/modules, `UpperCamelCase` for structs/enums.
- Keep pipeline stages separated by responsibility (ingest, transform, storage, query, map layers).
- Prefer config constants in each module’s `config.py`/`config.rs` over hardcoded literals.

## Testing Guidelines

- Current coverage is minimal; prioritize smoke and integration checks:

1. Start `processor-py`, then `sim-rust`, confirm records are written to DuckDB.
2. Start `dashboard` and verify live vessel updates and zone rendering.

- For Rust changes, add focused unit tests near changed logic and run `cargo test`.
- Name tests by behavior (example: `test_trip_id_rollover`, `violator_generates_alert`).

## Commit & Pull Request Guidelines

- Follow existing Conventional Commit style seen in history: `feat: ...` (also use `fix:`, `refactor:`, `docs:`).
- Keep commits scoped to one module or concern.
- PRs should include:

1. What changed and why.
2. How to run/verify locally (exact commands).
3. Screenshots/GIFs for dashboard UI changes.
4. Any data prerequisites (geo files, seeds, env vars).

## Security & Configuration Tips

- Do not commit generated DB files, large geo datasets, or secrets.
- Use environment variables for runtime endpoints/settings; document defaults in code comments.
