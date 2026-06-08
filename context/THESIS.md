# Ocean Guard — Thesis & Defense Context

> Load this file when: writing report sections, preparing defense answers, or explaining design choices.
> Last updated: 2026-06-05

---

## Student Context

- Final-year IT student, Data Engineering orientation.
- Comfortable with Python/SQL; Rust and system-design trade-offs need clearer explanation.
- Goal: finish graduation project and defend engineering choices convincingly.

---

## Writing Style Guide

- Use **formal academic Vietnamese** for all report/defense content.
- Avoid slang, hype, conversational filler.
- Structure: Problem → Proposed Method → Implementation/Evaluation → Limitations & Future Work.
- Start from first principles before going technical.

---

## Core Thesis Themes

| Theme | Key point to defend |
|-------|-------------------|
| IUU fishing & EU yellow-card | Vietnamese fisheries under pressure; need automated detection |
| Single-node vs distributed | Demo scope; Kafka overhead unnecessary; argue based on latency/simplicity |
| H3 spatial indexing | O(1) geofence membership vs polygon join; res-9 ~0.5 km precision |
| DuckDB as OLAP store | Embedded, columnar, analytical reads without server setup |
| Rust/Tokio simulator | Controlled high-throughput telemetry; deterministic via SIM_SEED |
| Micro-batch processing | Polars for validation/enrichment; trade-off vs true streaming |
| Scenario evaluation | False positive/negative evidence; reproducible via ground truth JSONL |

---

## Problem Statement (summary)

Vietnamese fisheries face EU yellow-card pressure due to IUU fishing detection gaps:
fragmented voyage data, delayed monitoring, weak tamper evidence.

Ocean Guard demonstrates a local data-engineering platform for:
- Near real-time AIS/VMS ingestion over TCP
- Automated geofence-based compliance detection (H3 res-9)
- Analytical storage in DuckDB
- Live Streamlit dashboard for vessel/zone/violation monitoring
- Scenario-based detector evaluation with false positive/negative evidence

---

## Defense Arguments (key points)

**"Why not Kafka?"**
→ Single-node demo; TCP is sufficient and simpler. Broker overhead adds latency without benefit at this scale.

**"Why DuckDB and not PostgreSQL?"**
→ Embedded, zero-config, columnar for analytical reads. No server setup needed for local demo.

**"Why H3 over polygon intersection?"**
→ O(1) set membership vs O(n) polygon scan. At vessel update frequency (seconds), H3 lookup is significantly faster.

**"Why Rust for simulator?"**
→ Tokio async enables concurrent per-vessel tasks without OS threads. Safe async runtime reduces race condition risk.

**"Why not a mobile app / production deployment?"**
→ Thesis scope is data engineering proof-of-concept, not production rollout. Complexity would obscure the core contribution.

---

## Source Material

- Business context detail: `docs/thesis/business-context.md`
- Full defense arguments: `docs/thesis/defense-arguments.md`
- Project state for citing what's implemented: `context/STATE.md`
- Technical specs for citing architecture: `context/SPEC.md`
