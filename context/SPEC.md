# Ocean Guard — Technical Specs (Summary + Links)

> Load this file when: changing message fields, DuckDB schema, compliance logic, or wire protocol.
> Full specs live in `docs/spec/` — this file is a quick-reference index.
> Last updated: 2026-07-06 (ETL labeling + raw_vms naming note)

---

## Wire Protocol — `docs/spec/wire-protocol.md`

**Transport:** TCP socket, `127.0.0.1:5000`, UTF-8, newline-delimited JSON (NDJSON).

**Key files:**

| File | Role |
|------|------|
| `sim-rust/src/messages.rs` | Message structs |
| `sim-rust/src/simulator.rs` | TCP sender + reconnect |
| `processor-py/ingestor.py` | TCP reader + NDJSON framer |
| `processor-py/transformer.py` | Type filter + field validation |

**Message types:**

| `msg_type` | Name | Processor target |
|------------|------|-----------------|
| `1`, `18` | Position Report | → `raw_vms` |
| `5`, `24` | Static/Voyage | → `vessel_static` |
| `99` | Zone Alert (custom) | → `zone_events` |

→ Full field shapes and framing rules: **`docs/spec/wire-protocol.md`**

---

## DuckDB Schema — `docs/spec/system-spec.md`

**DB path:** `data/db/ocean_guard.db`

**Tables:**

| Table | Owner | Key columns |
|-------|-------|-------------|
| `raw_vms` | `processor-py/storage.py` + `scripts/seed_history.py` | `mmsi`, `timestamp`, `lat`, `lon`, `h3_index`, `trip_id`, `is_violation`, `is_outside_zone`, `is_seeded` |
| `vessels_registry` | `processor-py/init_vessels_registry.py` | `mmsi`, `vessel_name`, `vessel_type` |
| `vessel_static` | `processor-py/storage.py` | `mmsi`, `vessel_name`, `destination`, `draught` |
| `zone_events` | `processor-py/storage.py` | `mmsi`, `timestamp`, `zone_id`, `event_type` |

**`is_seeded` flag:** `FALSE` for live processor rows, `TRUE` for `scripts/seed_history.py` rows.
Backend separation: `WHERE NOT COALESCE(is_seeded, FALSE)` selects only real data.

**`raw_vms` naming:** the table holds *validated + enriched* rows (H3, trip_id, behavior/risk
columns computed by the processor before insert) — "raw" means message-level, not unprocessed.
Pipeline is **micro-batch ETL**, not ELT. See `docs/spec/system-spec.md` for rationale.

**Key config in `processor-py/config.py`:** DB path, `H3_RESOLUTION = 9`, batch size, seed paths.

→ Full column types and migration rules: **`docs/spec/system-spec.md`**

## Cold-Start Seed Script

```bash
# Fill DB gap from last timestamp to now (run with processor stopped)
python scripts/seed_history.py [--vessels 500] [--tick-secs 30]
```

Generates realistic historical vessel movement with full analytics columns.
See **`docs/spec/system-spec.md`** → Seed History Script for details.

---

## Compliance Rules — `docs/spec/compliance-rules.md`

**Target `is_violation` rule (owner-approved):**

```
is_fishing   = nav_status == 7  OR  activity_state == "suspected_fishing"
is_violation = is_fishing  AND  h3_index IN RESTRICTED_ZONES
```

**`is_outside_zone`** — separate flag, always computed independently:

```
is_outside_zone = h3_index NOT IN WATER_CELLS
```

**Key files:**

| File | Role |
|------|------|
| `processor-py/transformer.py` | Computes both flags |
| `processor-py/config.py` | Loads `RESTRICTED_ZONES`, `WATER_CELLS`, H3 resolution |
| `dashboard/queries.py` | Resolves display status |

→ Full trip segmentation rules and edge cases: **`docs/spec/compliance-rules.md`**

---

## Scenario Evaluation

**Run order:**

```bash
# 1. Start processor
cd processor-py && python run_ingest.py

# 2. Run scenario simulator
cd sim-rust && SIM_MODE=scenario cargo run

# 3. Run evaluator
python scripts/evaluate_detector_scenarios.py \
  --db data/db/ocean_guard.db \
  --truth logs/ground-truth/ground_truth.jsonl
```

**Scenario files:** `sim-rust/scenarios/`
**Ground truth output:** `logs/ground-truth/ground_truth.jsonl`
**Evaluator output:** match rate, field accuracy, per-scenario PASS/FAIL, top mismatches.

Evaluator acceptance is scenario-level rather than exact per-row equality:

- all 8 scenario types are required by default;
- DuckDB timestamp strings and ISO ground-truth timestamps are both parsed as UTC;
- restricted-fishing scenarios must produce critical risk during restricted fishing;
- legal fishing / near-restricted turn-away scenarios must not reach critical risk;
- jump scenarios must produce at least one unreliable position at the jump point;
- slow-transit false-positive suspected-fishing rate must stay at or below 10%.

---

## Display Layer — `dashboard/formatters.py`

**Vessel identification in UI:**

Raw MMSI is a backend identifier only. All UI surfaces (tooltips, alert rows, search, vessel panel) use the Vietnamese fishing vessel registration number.

```
Format:   [Province]-[5 digits]-TS
Example:  QNg-95739-TS   BĐ-92046-TS   KG-90309-TS
Standard: Thông tư 23/2018/TT-BNNPTNT
Digits:   90001–99999  (offshore fishing fleet / tàu xa bờ)
```

**Key functions:**

| Function | Behaviour |
|---|---|
| `mmsi_to_vessel_reg(mmsi)` | Deterministic: `province = PROVINCES[mmsi % 28]`, `number = 90001 + (mmsi % 9999)` |
| `vessel_display_name(mmsi, vessel_name)` | Returns AIS static name if non-empty, else `mmsi_to_vessel_reg()` |
| `fmt_alert_mmsi(value, vessel_name)` | `None → "N/A"`, valid int → `vessel_display_name()` |

**28 coastal province codes** (index order determines province assignment):

```
QN HP TB NĐ NB TH NA HT QB QT TTH ĐNa QNa QNg BĐ PY KH NT BTh BRVT TG BeT TV ST BL CM KG
```

> These codes come from the 28 coastal provinces in Thông tư 23/2018. The mapping is
> deterministic — same MMSI always produces same province code. Do not reorder the list.
