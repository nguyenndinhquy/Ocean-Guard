# Compliance Rules Specification

> Purpose: Define compliance/geofencing rules and clarify implemented versus intended logic.
> Use when: You are changing violation detection, fishing heuristics, or trip segmentation.

Status: owner-approved target; implementation alignment may still be pending.

## Related Code Files

| File | Responsibility |
|---|---|
| `processor-py/transformer.py` | Computes `is_violation`, `is_outside_zone`, and `trip_id`. |
| `processor-py/config.py` | Loads `RESTRICTED_ZONES`, `WATER_CELLS`, H3 resolution, and trip gap. |
| `dashboard/queries.py` | Resolves display status and loads active violation/outside-zone rows. |
| `dashboard/layers.py` | Prepares map data and visual status styling. |
| `sim-rust/src/vessel.rs` | Emits movement/nav-status behavior that drives compliance demos. |

## Target Runtime Rules

The processor should store two compliance flags:

| Flag | Logic |
|---|---|
| `is_violation` | Vessel is fishing or suspected fishing and `h3_index in RESTRICTED_ZONES` |
| `is_outside_zone` | `h3_index` is outside both water-mask cells and restricted-zone cells |

H3 resolution for runtime restricted/water masks is **9** (~350 m precision). Migration from res-7 completed 2026-06-06. Processor config (`H3_RESOLUTION = 9`) and seed files (`*_res9.json`) are in sync. Dashboard map display coarsens to res-7 only for WebSocket rendering — detection always uses res-9.

## AIS Fishing Semantics

AIS `nav_status == 7` means the vessel declares fishing activity. The detector may also infer suspected fishing from behavior analytics.

Use this stricter IUU semantic:

```text
is_fishing = nav_status == 7 OR activity_state == "suspected_fishing"
is_violation = is_fishing AND h3_index in RESTRICTED_ZONES
```

This change should update:

- `processor-py/transformer.py`
- `docs/spec/system-spec.md`
- `docs/implementation/processor-py-state.md`
- dashboard status logic if UI labels change

## Trip Segmentation

Current processor behavior:

- A vessel keeps its current trip while updates arrive within `TRIP_GAP_HOURS`.
- A new `trip_id` is assigned after a longer gap.
- Current `trip_id` format is implementation-defined by `processor-py/transformer.py`.
