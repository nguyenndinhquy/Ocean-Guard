# Ocean Guard — Project State & Task List

> **Primary LLM context file.** Read this first every session.
> Last updated: 2026-06-05

---

## Current Stage

**Integration & Evaluation Stage** — core pipeline is operational; main work is
aligning detector semantics, running scenario evaluation, and preparing thesis/demo.

```text
sim-rust ──TCP NDJSON :5000──▶ processor-py ──▶ DuckDB ──▶ dashboard (Streamlit)
```

Start order: processor → simulator → dashboard.

---

## Implemented Components

| Component | Status | Notes |
|-----------|--------|-------|
| `sim-rust/` | ✅ Done | Tokio simulator, AIS types 1/5/18/24/99, scenario mode, SIM_SEED, water-mask (res-9) |
| `processor-py/` | ✅ Done | TCP ingest, Polars validation, H3 res-9 enrichment, trip assignment, structured logging, vessel_static, zone_events |
| DuckDB | ✅ Done | `raw_vms`, `vessels_registry`, `vessel_static`, `zone_events`, indexes |
| `dashboard/` | ✅ Done | Live map, violation panel, outside-zone view, trip detail, AIS 2024 historical, data health |
| Data seeds | ✅ Done | Vessel registry, restricted zones (res-9), water mask (res-9), AIS 2024 Parquet |
| `scripts/` | ✅ Done | Zone/mask generators, scenario evaluator |

---

## Task Status Legend

| Mark | Meaning |
|------|---------|
| `[ ]` | Not started |
| `[~]` | In progress — mark when you pick it up |
| `[x]` | Done (code committed) |
| `[v]` | Verified end-to-end |

---

## Task List

> **LLM instruction:** Pick the highest-priority `[ ]` task, mark `[~]`, implement,
> verify per "Done when", mark `[x]`. Update this file + relevant `docs/implementation/`
> files before ending the session.

### P0 — Required for project correctness

- `[x]` **Align `is_violation` with owner-approved semantics**
  - Rule: `is_fishing = (nav_status == 7 OR activity_state == "suspected_fishing")` → `is_violation = is_fishing AND h3_index IN RESTRICTED_ZONES`
  - Files: `processor-py/transformer.py`, `processor-py/config.py`, `dashboard/queries.py`
  - Verify: `is_outside_zone` stays separate; dashboard IUU/outside-zone panels still visually distinct
  - Done when: unit test confirms new rule, dashboard smoke shows correct vessel counts

- `[v]` **H3 res-9 migration** — verified: `processor-py/config.py` line 37: `H3_RESOLUTION = 9`; seeds at res-9

- `[x]` **Risk enum cleanup — remove `low`, use `normal/watch/warning/critical` only**
  - Files: `processor-py/transformer.py`, `scripts/evaluate_detector_scenarios.py`, any config emitting `low`
  - Done when: grep for `"low"` in risk-related paths returns zero results; evaluator runs without key errors

- `[~]` **Scenario mode end-to-end verification**
  - Run: `SIM_MODE=scenario cargo run` in sim-rust → confirm ground truth written to `logs/ground-truth/ground_truth.jsonl`
  - Run: `python scripts/evaluate_detector_scenarios.py --db data/db/ocean_guard.db --truth logs/ground-truth/ground_truth.jsonl`
  - Note 2026-06-05: scenario runner reached scenario mode and wrote live rows, but the
    evaluator run was interrupted before completion; do not mark verified yet.
  - Done when: evaluator outputs per-scenario PASS/FAIL with match rate; no crash

### P1 — Required for thesis/demo quality

- `[x]` **Analytics unit tests**
  - Run: `python -m unittest processor-py/test_analytics.py`
  - Cover: fishing-aware violation logic, invalid rows, H3 seed mismatch behavior
  - Done when: all tests pass; add at least 1 test for new `is_violation` semantics

- `[~]` **Dashboard browser smoke**
  - Verify manually: map renders, vessel markers + heading arrows visible, selected vessel ring/trail works, active violations and outside-zone panels render, data health warnings show when seed/geo missing
  - Note 2026-06-05: demo-live UI/performance defaults updated; manual browser smoke
    still needs to be run before marking `[v]`.
  - Done when: no console errors, all panels render correctly with live simulator data

- `[ ]` **Evaluator thesis-friendly output**
  - Output: match rate, field accuracy, per-scenario PASS/FAIL, top mismatches
  - Files: `scripts/evaluate_detector_scenarios.py`
  - Done when: evaluator output can be cited directly in thesis without reformatting

- `[ ]` **Rust scenario unit tests**
  - Cover: ground truth count == AIS count, sim clock advances by `tick_seconds`, course matches direction, position-jump scenario emits expected anomaly
  - Done when: `cargo test` passes including new scenario tests

### P2 — Polish

- `[ ]` **Demo runbook** (`DEMO_RUNBOOK.md` in project root)
  - Sections: data prerequisites, reset DB, run processor, run scenario simulator, run evaluator, run dashboard, expected outputs/screenshots
  - Done when: another person can follow it cold and reproduce the demo

- `[ ]` **Analytics labels in dashboard vessel detail** (optional)
  - Show `activity_label_vi`, `risk_label_vi`, `position_quality_label_vi`, `risk_reason` in selected-vessel panel only
  - Files: `dashboard/main.py`, `dashboard/queries.py`

- `[ ]` **Metrics logging in Rust simulator**
  - Log messages sent per vessel/minute and reconnect count using `tracing` crate
  - Files: `sim-rust/src/vessel.rs`, `sim-rust/src/main.rs`

### Deferred — Do not reopen without explicit owner decision

- Blockchain / trip-hash / immutable anchoring
- Kafka / RabbitMQ
- PostGIS migration
- FAO layer / region selector
- Exportable violation reports
- Complex analytics dashboard UI
- Production / Docker deployment

---

## Completion Definition (MVP Ready)

Project is ready for final demo/report when ALL of the following are true:

1. `is_violation` is fishing-aware in code and confirmed by scenario evaluation
2. Scenario mode runs deterministically and evaluator produces readable results
3. Risk enum uses only `normal/watch/warning/critical` — no `low`
4. Dashboard smoke confirms map, markers, alerts, and trail render correctly
5. No active docs claim blockchain/trip-hash as implemented
6. README or demo runbook covers exact run order and data prerequisites
7. Final report can cite scenario evaluation evidence

---

## Source of Truth Rules

When docs disagree, priority order:

1. **Current code** — describes what is implemented
2. **Owner decisions in this file** — describe target direction
3. **`docs/spec/`** — intended contracts (compliance, schema, wire protocol)
4. **`docs/implementation/`** — current module behavior (update after each change)
5. Old plans / audits — may be stale; treat as background only

**Critical:** Do not claim a target behavior is implemented until code + test confirm it.

---

## After Implementing a Feature (mandatory)

After every implementation session, before ending:

1. Mark task `[x]` (done) or `[v]` (verified) in this file
2. Update "Last updated" date above
3. Update the relevant `docs/implementation/` file if behavior changed
4. Update `docs/spec/` if a contract changed
5. Commit: `git add context/STATE.md docs/implementation/<file>.md && git commit -m "docs: update state after [feature]"`
