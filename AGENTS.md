# Repository Guidelines — Ocean Guard

## Session Start (all agents)

Before writing any code, load in this order:

1. `context/STATE.md` — current stage, task list (pick `[~]` or highest P0 `[ ]`)
2. `context/RULES.md` — coding rules, scope constraints, business logic
3. Task-specific: processor → `docs/implementation/processor-py-state.md` + `context/SPEC.md`; simulator → `docs/implementation/sim-rust-state.md`; dashboard → `docs/implementation/dashboard-state.md`; thesis → `context/THESIS.md`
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
