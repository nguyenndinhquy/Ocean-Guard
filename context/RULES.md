# Ocean Guard — Rules, Constraints & Decisions

> Load this file when: implementing features, reviewing code, or checking if a pattern is allowed.
> Last updated: 2026-06-15 (dashboard live refactor + sidebar polish — fragment refresh, severity alert feed, styled/relabeled multipage nav, de-iconified sidebar)

---

## Coding Rules

### Rust (`sim-rust/`)

- Use standard `rustfmt` style.
- **No `.unwrap()`/`.expect()`** in network/runtime paths — use `Result` and explicit error handling.
- Use Tokio async tasks; do not add OS thread-per-vessel logic.
- Reconnect TCP clients with exponential backoff.
- Before committing Rust changes:

```bash
cd sim-rust
cargo fmt
cargo check
cargo test
cargo clippy -- -D warnings
```

### Python (`processor-py/`, `dashboard/`, `scripts/`)

- 4-space indentation, `snake_case` for functions/variables.
- **`processor-py/`: Polars only** for DataFrame work — pandas is forbidden here.
- `dashboard/`: pandas allowed where Streamlit/PyDeck requires it.
- Keep config constants in `config.py` — no hardcoded literals.
- Validate incoming AIS records: bad rows drop + log, never crash the pipeline.
- Keep DuckDB write connections short-lived (avoid lock contention with dashboard reader).

### General

- Keep pipeline responsibilities separated: ingest → transform → storage → query → map layers.
- Prefer focused tests or smoke checks around changed behavior.
- **Update `context/STATE.md` and `docs/implementation/` after every feature change** (see "After Implementing" rule in STATE.md).
- Commit style: `feat:`, `fix:`, `refactor:`, `docs:` — one module/concern per commit.

### Dashboard Display Rules

- **Never show raw MMSI in any UI element** (tooltip, label, search, alert row, header). Always call `mmsi_to_vessel_reg(mmsi)` from `dashboard/formatters.py` to generate the Vietnamese vessel registration number (`QNg-95739-TS` format, per Thông tư 23/2018/TT-BNNPTNT). MMSI is backend/DB only.
- `vessel_display_name(mmsi, vessel_name)` is the canonical display function: uses AIS static name if available, falls back to `mmsi_to_vessel_reg()`.
- Dashboard auto-refresh is **fragment-scoped**, not full-page: the live map and the sidebar status block each carry `@st.fragment(run_every="60s")` and self-load cached data. There is **no** top-level `st_autorefresh` and no interval slider — the 60s tick re-runs only those fragments so the map viewport is preserved.
- Status filter has **exactly 4 options**: "Tất cả", "Đang hoạt động" (Underway+Fishing), "Ngoài vùng EEZ" (Outside Zone), "Vi phạm IUU" (IUU Suspect). Do not add/remove options without updating `STATUS_FILTER_MAP` in `state.py`.
- Map layer labels (sidebar checkboxes): "Ranh giới & Vùng cấm", "Cảnh báo vào/ra vùng". Vessel layer is always on — no checkbox. The H3 density layer was removed from the live map (no "Mật độ H3" checkbox).
- Restricted zone display opacity: forced to `RESTRICTED_ZONE_DISPLAY_ALPHA = 90` in `dashboard/config.py` (overrides the too-faint ~55 JSON alpha). Do not change without owner approval.
- **Sidebar is intentionally low-icon.** The alert feed conveys severity via colored group-header text ("Nghiêm trọng" red / "Cảnh báo" orange) + the card's colored left border — **no per-card emoji** (no 🚢/📍/🕐/📋/✅). The only retained glyphs are the functional `↺` refresh button and the single 🟢/🔴 connection-status dot. Do not reintroduce decorative emoji.
- **Multipage nav is relabeled in CSS** (not via `st.navigation`): the auto page list shows "Bản đồ giám sát" / "Lịch sử ngư trường" under a "Trang" heading. If a page file is added/renamed, add a matching `span[label="…"] ::after` rule in `styles.css` (or migrate to `st.navigation()` with `st.Page(title=…)`).

### Git Workflow

**Before every implementation or refactor:**
```bash
git status
```
- Nếu working tree **sạch** → tiến hành bước tiếp theo.
- Nếu có **changes chưa commit** → hỏi owner trước. Chỉ tạo checkpoint commit khi owner xác nhận. Không gom bừa changes không rõ nguồn gốc.

**Sau khi git status sạch — bắt buộc vào Plan Mode:**
1. Mô tả sơ bộ từng phần sẽ thay đổi: file nào, logic nào, tại sao
2. Nếu có điểm chưa rõ về behavior, edge case, hoặc scope → hỏi owner, không tự giả định
3. Chờ owner trả lời và approve plan
4. Chỉ exit Plan Mode và viết code sau khi được xác nhận

Không được bắt đầu sửa code khi còn câu hỏi chưa được trả lời.

**After implementation:**
```bash
# 1. Verify (cargo test / pytest / smoke check)
# 2. Update context/STATE.md ([x] hoặc [v])
# 3. Update docs/implementation/<component>-state.md nếu behavior thay đổi
git add <specific files>        # không dùng git add -A trừ khi đã review toàn bộ
git commit -m "feat: [task]"
# git push → CHỈ khi owner yêu cầu hoặc xác nhận
```

**Commit message convention:**

| Prefix | When |
|--------|------|
| `feat:` | New feature or behavior |
| `fix:` | Bug fix |
| `refactor:` | Code restructure, no behavior change |
| `docs:` | Docs/context files only |
| `chore:` | Checkpoint, config, tooling |
| `test:` | Adding or fixing tests |

**Về `git push`:** Chỉ thực hiện khi owner yêu cầu hoặc xác nhận. Push đẩy thay đổi ra remote — không làm ngầm.

---

## Multi-Agent Workflow

### Roles

| Agent | Does | Does NOT |
|-------|------|----------|
| **Claude Code** | Plan Mode, core implementation, deep review before merge | Small isolated docs/test tasks |
| **Codex** | Parallel small tasks (docs, tests, UI tweaks, seed scripts) | Core pipeline logic, architecture decisions |

### Core files — Claude only

Codex must **not** edit these without explicit flagging in `docs/ai-handoff.md`:

```
processor-py/transformer.py      ← is_violation / is_fishing logic
processor-py/ingestor.py         ← TCP ingest pipeline
processor-py/config.py           ← H3 resolution, zone paths
sim-rust/src/simulator.rs        ← vessel simulation loops
sim-rust/src/main.rs             ← simulator entry point
sim-rust/src/scenario.rs         ← scenario evaluation
dashboard/main.py                ← dashboard orchestration
dashboard/queries.py             ← DuckDB query logic
```

### Safe files — Codex OK

```
docs/                  context/TASK_BOARD.md     docs/ai-handoff.md
README.md              DEMO_RUNBOOK.md            scripts/ (non-pipeline)
processor-py/test_*.py sim-rust tests (appended)
dashboard/formatters.py   dashboard/styles.css
dashboard/sidebar.py      dashboard/state.py
dashboard/vessel_panel.py dashboard/data_loaders.py
dashboard/layers.py       dashboard/config.py
```

> Note: `dashboard/main.py` and `dashboard/queries.py` are **Claude-only** (core orchestration + query logic).

### Merge protocol

```
Codex thread completes
  → appends entry to docs/ai-handoff.md
  → marks [x] in context/TASK_BOARD.md

Claude reviews
  → reads docs/ai-handoff.md (latest entry)
  → git diff HEAD on changed files
  → checks core file integrity + logic correctness
  → approves or flags issues

Owner
  → manual smoke test (run app, check output)
  → git add <specific files> && git commit
```

### Task assignment rules

- Max 3–4 parallel Codex threads.
- No two threads on the same file.
- Claude = planner: if scope is unclear for a Codex task, Claude writes the task spec in TASK_BOARD.md first.

---

## Project Scope Constraints

### In Scope

- AIS/VMS simulator (Rust)
- TCP ingest + Polars validation + H3 enrichment (Python)
- DuckDB analytical storage
- Streamlit/PyDeck monitoring dashboard
- Scenario-based detector evaluation
- Thesis explanation and defense material

### Out of Scope — Do Not Implement Unless Owner Reopens

| Pattern | Reason |
|---------|--------|
| Kafka / RabbitMQ | Single-node demo; broker overhead unnecessary |
| Kubernetes / Docker orchestration | Graduation scope, not production |
| PostGIS | H3 covers current geofence use case with O(1) lookup |
| Blockchain / trip-hash | Dropped from active scope; do not reintroduce |
| Mobile app / user management | Not thesis scope |
| FAO layer / region selector | Deferred; not core |
| Complex analytics dashboard | Keep UI simple — live map + violations + trip detail |

---

## Settled Technical Decisions

| Decision | Stance | Rationale |
|----------|--------|-----------|
| Storage | DuckDB | Embedded, columnar, simple local analytics |
| Ingest transport | TCP NDJSON | Low overhead, single-node is enough |
| Stream processing | Python + Polars micro-batches | Fast, easy to express validation/enrichment |
| Spatial indexing | H3 set lookup (res-9) | O(1) geofence checks, ~0.5 km hex precision |
| Simulator | Rust + Tokio | High-concurrency async, safe runtime |
| Dashboard | Streamlit + PyDeck | Fast data-app delivery, map visualization |
| Deployment | Manual local processes | Demo/graduation scope |
| Maritime zones fill | Option A: Line boundaries only (No fill) | Jagged H3 hexes removed to improve payload size, cold start, and map clarity; legend explains colors. |

**Do not re-litigate without a new ADR:**
- Replacing TCP with Kafka/RabbitMQ
- Replacing DuckDB with PostgreSQL
- Moving `processor-py/` transforms from Polars to pandas

Full ADR history: `docs/adr/`

---

## Business Rules (Domain)

**What Ocean Guard detects:**

```
is_fishing     = nav_status == 7  OR  activity_state == "suspected_fishing"
is_violation   = is_fishing  AND  h3_index IN RESTRICTED_ZONES
is_outside_zone = h3_index NOT IN WATER_CELLS  (separate flag, always computed)
```

**Risk enum** — only four values allowed:

| Value | Meaning |
|-------|---------|
| `normal` | No concern |
| `watch` | Low-level signal |
| `warning` | Moderate concern |
| `critical` | Active violation / high confidence |

> `low` is **not** a valid value — remove/replace wherever it appears.

**H3 resolution:** `9` (~0.5 km hexagons). Seed files and `processor-py/config.py` must match.

**AIS message types handled:**

| Type | Name | Storage |
|------|------|---------|
| 1, 18 | Position Report | `raw_vms` |
| 5, 24 | Static/Voyage | `vessel_static` |
| 99 | Zone Alert (custom) | `zone_events` |

---

## LLM Guardrails

Before implementing anything, confirm:

- [ ] The feature is in scope (see "Out of Scope" above)
- [ ] H3 resolution matches in both config.py and seed files
- [ ] `is_violation` uses fishing-aware semantics, not simple zone membership
- [ ] No pandas introduced into `processor-py/`
- [ ] No `.unwrap()` introduced into Rust networking/runtime paths
- [ ] `context/STATE.md` will be updated before ending the session
