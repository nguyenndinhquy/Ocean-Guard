# Ocean Guard — Project State & Task List

> **Primary LLM context file.** Read this first every session.
> Last updated: 2026-12-15 (repo polish: EN/VI README, MIT license, GitHub CI + templates)

---

## Current Stage

**MVP Ready** — all pipeline components operational, scenario evaluation verified, thesis/demo material complete.

```text
sim-rust ──TCP NDJSON :5000──▶ processor-py ──▶ DuckDB ──▶ dashboard (Streamlit)
```

Start order: processor → simulator → dashboard.

---

## Implemented Components

| Component       | Status  | Notes                                                                                                               |
| --------------- | ------- | ------------------------------------------------------------------------------------------------------------------- |
| `sim-rust/`     | ✅ Done | Tokio simulator, AIS types 1/5/18/24/99, scenario mode, SIM_SEED, water-mask (res-9), 3 violators, metrics logging |
| `processor-py/` | ✅ Done | TCP ingest, Polars validation, H3 res-9 enrichment, trip assignment, structured logging, vessel_static, zone_events |
| DuckDB          | ✅ Done | `raw_vms`, `vessels_registry`, `vessel_static`, `zone_events`, indexes                                              |
| `dashboard/`    | ✅ Done | Live map, violation panel, outside-zone view, trip detail, AIS 2024 historical, data health, violation history modal |
| Data seeds      | ✅ Done | Vessel registry, restricted zones (res-9), water mask (res-9), AIS 2024 Parquet                                     |
| `scripts/`      | ✅ Done | Zone/mask generators, scenario evaluator, seed_history, run_all_scenarios                                           |
| `benchmarks/`   | ✅ Done | Throughput, latency, CPU/RAM, reconnect time, logic conformance (140/140 = 100%)                                    |

---

## Completion Criteria — All Met

| # | Criteria                           | Status       |
|---|------------------------------------|--------------|
| 1 | `is_violation` fishing-aware       | ✅ verified  |
| 2 | Scenario mode + evaluator readable | ✅ 2367/2367 |
| 3 | Risk enum `normal/watch/warning/critical` only | ✅ verified |
| 4 | Dashboard smoke pass               | ✅ verified  |
| 5 | No blockchain docs active          | ✅ verified  |
| 6 | Demo runbook exists (`DEMO_RUNBOOK.md`) | ✅ done |
| 7 | Thesis can cite evaluator output   | ✅ verified  |

---

## Deferred — Do not reopen without explicit owner decision

- Blockchain / trip-hash / immutable anchoring
- Kafka / RabbitMQ
- PostGIS migration
- FAO layer / region selector
- Exportable violation reports
- Complex analytics dashboard UI
- Production / Docker deployment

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
