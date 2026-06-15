# Ocean Guard — Project State & Task List

> **Primary LLM context file.** Read this first every session.
> Last updated: 2026-06-15 (dashboard live refactor: map + sidebar-status moved to `@st.fragment(run_every="60s")` self-loading — no top-level `st_autorefresh`, viewport preserved across ticks (consume-and-clear view override, stable `_vs`, keyed deck); alert feed regrouped by severity (🔴 Nghiêm trọng / 🟠 Cảnh báo) with card-as-button → history (per-card 📋 merged into single "Lịch sử vi phạm" CTA); vessel search 500-option selectbox → text filter; H3 density layer removed from live map; markers re-seeded offshore into EEZ; sidebar polish: multipage nav styled + relabeled VN ("Bản đồ giám sát" / "Lịch sử ngư trường"), alert feed de-iconified (severity via colored header text + card border, emoji removed); fixed floating map-search overlay — no longer collides with the vessel panel and reflows (flex-wrap) instead of crushing its columns, toggle label nowrap, full-width on small screens); panel + history polish: selected-vessel "Thông tin đăng ký" expander now uses styled `og-info-row`s (was flat captions) and raw MMSI removed from it (Dashboard Display Rule), panel expanders themed to match the light card; the historical page (`pages/1_Lich_su_Ngu_truong.py`) now injects `styles.css` (was unstyled) so it shares the main dashboard theming); compacted the sidebar "Tổng quan tàu cá" overview block (~341px→283px): tighter metric cards (padding, label min-height, smaller value font), 8px vertical rhythm inside sidebar expanders, slimmer summary/details padding — no label/value clipping)

> **Remaining plan last updated: 2026-06-06** — see "Remaining Work Plan" section below.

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

| Component       | Status  | Notes                                                                                                               |
| --------------- | ------- | ------------------------------------------------------------------------------------------------------------------- |
| `sim-rust/`     | ✅ Done | Tokio simulator, AIS types 1/5/18/24/99, scenario mode, SIM_SEED, water-mask (res-9)                                |
| `processor-py/` | ✅ Done | TCP ingest, Polars validation, H3 res-9 enrichment, trip assignment, structured logging, vessel_static, zone_events |
| DuckDB          | ✅ Done | `raw_vms`, `vessels_registry`, `vessel_static`, `zone_events`, indexes                                              |
| `dashboard/`    | ✅ Done | Live map, violation panel, outside-zone view, trip detail, AIS 2024 historical, data health                         |
| Data seeds      | ✅ Done | Vessel registry, restricted zones (res-9), water mask (res-9), AIS 2024 Parquet                                     |
| `scripts/`      | ✅ Done | Zone/mask generators, scenario evaluator                                                                            |

---

## Task Status Legend

| Mark  | Meaning                                |
| ----- | -------------------------------------- |
| `[ ]` | Not started                            |
| `[~]` | In progress — mark when you pick it up |
| `[x]` | Done (code committed)                  |
| `[v]` | Verified end-to-end                    |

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

- `[v]` **Scenario mode end-to-end verification**
  - Run: `SIM_MODE=scenario cargo run` in sim-rust → confirm ground truth written to `logs/ground-truth/ground_truth.jsonl`
  - Run: `python scripts/evaluate_detector_scenarios.py --db data/db/ocean_guard.db --truth logs/ground-truth/ground_truth.jsonl`
  - Verified 2026-06-05: ran all 8 scenario JSON files with combined ground truth
    (`2367` records). Evaluator matched `2367/2367` records (100.0%) and all
    required scenario assertions passed.
  - Done when: evaluator outputs per-scenario PASS/FAIL with match rate; no crash

### P1 — Required for thesis/demo quality

- `[x]` **Analytics unit tests**
  - Run: `python -m unittest processor-py/test_analytics.py`
  - Cover: fishing-aware violation logic, invalid rows, H3 seed mismatch behavior
  - Done when: all tests pass; add at least 1 test for new `is_violation` semantics

- `[v]` **Dashboard browser smoke**
  - Verify manually: map renders, vessel markers + heading arrows visible, selected vessel ring/trail works, active violations and outside-zone panels render, data health warnings show when seed/geo missing
  - Verified 2026-06-06: map + vessel markers + zones + violation alerts all render with seeded data;
    no browser console errors; `use_container_width` deprecations fixed → `width="stretch"`;
    empty metric label fixed; 3 orphaned state keys removed from defaults.
  - Done when: no console errors, all panels render correctly with live simulator data

- `[x]` **Evaluator thesis-friendly output**
  - Output: match rate, field accuracy, per-scenario PASS/FAIL, top mismatches
  - Files: `scripts/evaluate_detector_scenarios.py`
  - Done 2026-06-05: evaluator parses DuckDB/ISO timestamps, uses scenario-level
    acceptance criteria, requires all 8 scenario types, and prints citable match
    rate, field accuracy, PASS/FAIL rows, and top mismatches.
  - Done when: evaluator output can be cited directly in thesis without reformatting

- `[v]` **Rust scenario unit tests**
  - Cover: ground truth count == AIS count, sim clock advances by `tick_seconds`, course matches direction, position-jump scenario emits expected anomaly
  - Verified 2026-06-06: `cargo test` 24/24 pass — `test_gt_count_equals_ais_count`, `test_sim_clock_advances_by_tick_seconds`, `test_transit_course_matches_bearing`, `test_derive_jump_anomaly` all in `scenario::tests`
  - Done when: `cargo test` passes including new scenario tests

- `[x]` **Fix simulator restricted-zone land marker**
  - Root cause: `Vinh_Bac_Bo` restricted seed polygon and V1 target included a land cell near the Leizhou peninsula (`20.8, 110.0`)
  - Files: `data/seeds/restricted_zones.geojson`, `data/seeds/restricted_zones_h3.json`, `sim-rust/src/config.rs`, `sim-rust/src/simulator.rs`, `sim-rust/src/water_mask.rs`
  - Done 2026-06-06: tightened Vinh Bac Bo offshore polygon, moved V1 target to `(20.55, 109.15)`, snapped V3 jump positions before emit
  - Verify: `cargo check`, `cargo clippy -- -D warnings`, `CARGO_TARGET_DIR=target-codex-test cargo test` (25/25 pass)

### P2 — Polish

- `[x]` **scripts/run_all_scenarios.py** — multi-scenario runner
  - Chạy tất cả 8 kịch bản trong `sim-rust/scenarios/` sequentially, merge ground truth
  - Require processor đang chạy; fail fast nếu 1 scenario crash
  - Done 2026-06-05: script mới, CLI `--tick-scale`, check processor socket trước khi chạy
  - Done when: `logs/ground-truth/ground_truth.jsonl` chứa records từ cả 8 kịch bản

- `[x]` **Thêm Violator 2 + 3 vào sim-rust Random Mode**
  - V2: tàu đánh bắt ra ngoài EEZ (`is_outside_zone=true`) — simulate_outside_eez_vessel()
  - V3: tàu tắt AIS giữa biển, vị trí nhảy đột ngột (`position_quality=unreliable`) — simulate_ais_gap_vessel()
  - Files: `sim-rust/src/simulator.rs`, `sim-rust/src/main.rs`, `sim-rust/src/config.rs`, `sim-rust/src/vessel.rs`
  - Done 2026-06-05: `cargo test` 24/24 pass, `cargo clippy -- -D warnings` clean

- `[x]` **scripts/seed_history.py** — historical seed data generator
  - Fills gap từ `MAX(raw_vms.timestamp)` đến now với realistic vessel movement + full analytics
  - Fleet: 500 tàu (configurable `--vessels`) + 3 violators; viết thẳng DuckDB, không cần processor
  - `is_seeded BOOLEAN DEFAULT FALSE` column added to `raw_vms` — processor rows = FALSE, seed rows = TRUE
  - Done 2026-06-05: 3,991 seeded rows in ~0.7s; V1 307/307 violations, V2 307/307 outside, V3 15/307 unreliable
  - CLI: `python scripts/seed_history.py [--vessels 500] [--tick-secs 30] [--from ISO_TS] [--db PATH]`

- `[x]` **Demo runbook** (`DEMO_RUNBOOK.md` in project root)
  - Sections: data prerequisites, reset DB, run processor, run scenario simulator, run evaluator, run dashboard, expected outputs/screenshots
  - Done 2026-06-06: DEMO_RUNBOOK.md written with 7 sections, exact commands, expected outputs, troubleshooting guide
  - Done when: another person can follow it cold and reproduce the demo

- `[x]` **Dashboard alert panel: vừa phát hiện + lịch sử**
  - Section 1 "Vừa phát hiện": 3-5 distinct MMSI vi phạm trong 3 phút gần nhất
  - Section 2 "Lịch sử (N cảnh báo)": collapsible, 75 distinct MMSI mới nhất theo thời gian
  - Files: `dashboard/queries.py`, `dashboard/data_loaders.py`, `dashboard/main.py`, `dashboard/sidebar.py`
  - Done 2026-06-06: queries verified — violation_history 75 rows, recent_alerts 5 rows (V1+V2 present)

- `[v]` **Analytics labels in dashboard vessel detail** (optional)
  - Show `activity_label_vi`, `risk_label_vi`, `position_quality_label_vi`, `risk_reason` in selected-vessel panel only
  - Files: `dashboard/main.py`, `dashboard/queries.py`
  - Verified 2026-06-06: selected-vessel panel already renders `activity_label_vi`,
    `risk_label_vi`, `position_quality_label_vi`, `risk_reason`, and
    `zone_status_label_vi`; query path includes NULL-safe fallback for older schemas.

- `[v]` **Metrics logging in Rust simulator**
  - Log total messages sent every 60 successful writes and reconnect count using existing `log` + `fern`
  - Files: `sim-rust/src/simulator.rs`
  - Verified 2026-06-06: counters added to all four vessel loops; Rust validation passes; temporary TCP sink spot-check produced `MMSI=574000099 metrics: sent=60 msgs total, reconnects=0` in `sim.log`.

- `[x]` **Performance benchmark scripts** (`benchmarks/`)
  - 5 scripts đo: Throughput, E2E Latency, CPU/RAM, Reconnect Time, Logic Conformance
  - `bench_conformance.py` verified: 140/140 test cases = 100% match
  - `bench_latency.py`: dùng `datediff('millisecond', timestamp, ingest_time)` — cần processor đang chạy
  - `bench_throughput.py` + `bench_reconnect.py`: tự spawn/kill sim-rust binary
  - `bench_resources.py`: dùng psutil — cần `pip install psutil`
  - `run_all_benchmarks.py`: master script, in bảng Markdown + CSV vào `benchmarks/results/`
  - Chạy offline (conformance + throughput + reconnect): `python benchmarks/run_all_benchmarks.py`
  - Chạy đầy đủ (cần processor + sim đang chạy): `python benchmarks/run_all_benchmarks.py --with-live`
  - Done 2026-06-08; results measured 2026-06-09 → `benchmarks/results/summary.md`

- `[x]` **Dashboard violation history modal**
  - Sidebar alert cards now include a history button that opens a two-column modal.
  - Modal left column lists recent violation-history vessels with search; right column shows selected vessel details and recent violation/outside-zone events.
  - Fix 2026-06-11: modal trigger now persists across modal reruns, history button keys use full alert keys, DuckDB connection cleanup uses `finally`, modal speed/lat/lon fall back when live values are `None`, and modal trip/event queries use cached data-loader wrappers.
  - Files: `dashboard/state.py`, `dashboard/sidebar.py`, `dashboard/vessel_panel.py`, `dashboard/styles.css`, plus core dashboard files `dashboard/main.py`, `dashboard/queries.py`
  - Verify: `python -m py_compile dashboard/state.py dashboard/queries.py dashboard/sidebar.py dashboard/vessel_panel.py dashboard/main.py`; dashboard smoke should confirm modal open/select/close behavior.

### Deferred — Do not reopen without explicit owner decision

- Blockchain / trip-hash / immutable anchoring
- Kafka / RabbitMQ
- PostGIS migration
- FAO layer / region selector
- Exportable violation reports
- Complex analytics dashboard UI
- Production / Docker deployment

---

## Remaining Work Plan

> Execution order để đạt MVP Ready. Mỗi session pick đúng task được assign, verify
> "Done when", rồi mark task và update file này trước khi kết thúc.

### Session A — P0: Scenario end-to-end + Evaluator output (unblock thesis) — DONE 2026-06-05

**Mục tiêu:** có evaluator output PASS/FAIL citable trong thesis.

Tasks thuộc session này:

- `[v]` P0 **Scenario mode end-to-end verification**
- `[x]` P1 **Evaluator thesis-friendly output**

Các bước:

1. Kiểm tra `logs/ground-truth/` có file chưa; nếu không có → chạy `SIM_MODE=scenario cargo run`
2. Chạy evaluator đến hết, không interrupt
3. Nếu crash hoặc output không đọc được → fix `scripts/evaluate_detector_scenarios.py`
4. Output cần có: match rate, per-scenario PASS/FAIL, top mismatches
5. Mark P0 `[v]`, P1 evaluator output `[x]`

**Critical path:** unblocks completion criteria #2 và #7.

Verified output summary:

- Ground truth: `2367` records across 8 scenarios.
- Detector match rate: `2367/2367` (100.0%) within `+/-45s`.
- Scenario acceptance: 8/8 PASS.
- Evaluator output includes field accuracy and top mismatches.

---

### Session B — Sim-Rust Demo Defaults + Scenario Runner — DONE 2026-06-05

**Mục tiêu:** random mode có đủ violator để demo, script chạy tất cả 8 kịch bản.

Tasks thuộc session này:

- `[x]` P2 **Thêm Violator 2 + 3 vào sim-rust Random Mode**
- `[x]` P2 **scripts/run_all_scenarios.py**

Các bước:

1. Đọc `sim-rust/src/simulator.rs` và `config.rs` — hiểu cấu trúc violator hiện có
2. Thêm V2 (`simulate_outside_eez_vessel`): tàu đánh bắt ra ngoài EEZ
3. Thêm V3 (`simulate_ais_gap_vessel`): tàu nhảy vị trí đột ngột (tắt AIS)
4. Thêm 2 MMSI constant mới trong `config.rs`, spawn 2 task trong `main.rs`
5. `cargo fmt && cargo check && cargo clippy -- -D warnings`
6. Viết `scripts/run_all_scenarios.py` (xem plan file tingly-bubbling-river.md)
7. Mark tasks `[x]`

**Done when:**

- 3 violator lines trong log khi `VESSEL_COUNT=500 cargo run`
- `logs/ground-truth/ground_truth.jsonl` sinh ra đúng với records từ 8 kịch bản

---

### Session C — P1: Dashboard browser smoke + layer_track bug fix — DONE 2026-06-06

**Mục tiêu:** dashboard chạy clean trên live data từ simulator.

Tasks thuộc session này:

- `[v]` P1 **Dashboard browser smoke**
- Cleanup: `layer_track` / `layer_track_and_events` split already correct; `layer_fao` + `load_fao_zone_paths` already removed
- Cleanup: removed 3 orphaned old layer keys from state.py defaults (`layer_boundaries`, `layer_restricted`, `layer_zone_events`)
- Fix: `use_container_width=True` → `width="stretch"` in `main.py`, `sidebar.py`, `vessel_panel.py`
- Fix: empty metric label `tcol4.metric("", "")` → `label_visibility="hidden"` in `vessel_panel.py`

Verified outputs:

- Map: maritime zones, EEZ/territorial boundaries, restricted-zone hexes, vessel dots, selected ring ✅
- Fleet overview + violation alert panels populate from seeded data ✅
- No browser console errors; no server-side warnings after fixes ✅

**Prerequisite:** Session B xong để có violators + 500-tàu demo ready.

---

### Session D — P1: Rust scenario unit tests — DONE 2026-06-06

**Mục tiêu:** `cargo test` pass với scenario coverage.

Tasks thuộc session này:

- `[v]` P1 **Rust scenario unit tests**

Tests đã có trong `sim-rust/src/scenario.rs::tests`:

- `test_gt_count_equals_ais_count` — GT records == AIS count per scenario
- `test_sim_clock_advances_by_tick_seconds` — clock advances by tick_secs
- `test_transit_course_matches_bearing` — course matches movement direction
- `test_derive_jump_anomaly` — position-jump emits `position_quality=unreliable`

Verified output: `cargo test` 24/24 pass.

**Có thể làm song song với Session C.**

---

### Session E — P2: Demo runbook — DONE 2026-06-06

**Mục tiêu:** người khác chạy được demo cold mà không cần hỏi.

Tasks thuộc session này:

- `[x]` P2 **Demo runbook** (`DEMO_RUNBOOK.md` in project root)

Sections bắt buộc (đều có trong file):

1. Prerequisites (Python 3.10+, Rust 1.75+, pip install, geo data, env vars)
2. Pre-Run Checklist + Reset DB (Option A: delete file, Option B: DELETE rows)
3. Run order với exact commands (processor → seed → simulator 500 tàu → scenario runner → evaluator → dashboard)
4. Expected outputs — 3 violator lines in log, 8/8 PASS evaluator (2367/2367 100.0%), dashboard panels list
5. Troubleshooting (TCP port conflict, DuckDB lock, missing Parquet, empty map, cargo issues)
6. Quick Reference — all commands on one page

**Prerequisite:** Sessions A + B + C xong để biết exact expected outputs.

---

### Session F — Docs cleanup + simulator metrics logging — DONE 2026-06-06

**Mục tiêu:** dọn stale state, bổ sung metrics log cho simulator, và hoàn thiện tài liệu bảo vệ đồ án.

Tasks thuộc session này:

- `[v]` P2 **Analytics labels in dashboard vessel detail**
- `[v]` P2 **Metrics logging in Rust simulator**
- `docs/thesis/defense-arguments.md` expanded to 8 Q&A items + evaluation framing + limitations/future work

Completed work:

1. Confirmed analytics labels were already implemented end-to-end and corrected the stale task marker.
2. Added `msgs_sent` and `reconnect_count` counters to all four async vessel task loops in `sim-rust/src/simulator.rs`.
3. Added periodic `info!` metrics logs every 60 successful writes, using the existing `log`/`fern` stack.
4. Expanded thesis defense material with Rust/Tokio, micro-batch Polars, scenario evaluation, single-node scope, and data-integrity/tamper-evidence answers.

Verification:

- `cargo check`
- `cargo test`
- `cargo clippy -- -D warnings`
- End-to-end runtime spot-check succeeded with a temporary TCP sink: `MMSI=574000099 metrics: sent=60 msgs total, reconnects=0`

---

### Completion checkpoint

Sau Session A–F, verify ALL 7 completion criteria trước khi declare MVP Ready:

| #   | Criteria                           | Session      |
| --- | ---------------------------------- | ------------ |
| 1   | `is_violation` fishing-aware       | ✅ done      |
| 2   | Scenario mode + evaluator readable | ✅ Session A |
| 3   | Risk enum clean                    | ✅ done      |
| 4   | Dashboard smoke pass               | ✅ Session C |
| 5   | No blockchain docs active          | ✅ done      |
| 6   | Demo runbook exists                | ✅ Session E |
| 7   | Thesis can cite evaluator output   | ✅ Session A |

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
