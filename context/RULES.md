# Ocean Guard — Rules, Constraints & Decisions

> Load this file when: implementing features, reviewing code, or checking if a pattern is allowed.
> Last updated: 2026-06-05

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
