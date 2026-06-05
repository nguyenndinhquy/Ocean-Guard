# Simulator State — `sim-rust`

> Purpose: Record the current behavior of the Rust AIS simulator.
> Use when: You are changing simulator messages, vessel behavior, networking, or config.

Status: implemented.

## File Summary

| File | Summary |
|---|---|
| `sim-rust/src/main.rs` | Simulator entry point: reads env vars, loads MMSI seed/water mask, builds fleet, starts vessel tasks. |
| `sim-rust/src/config.rs` | Runtime constants: server defaults, fleet defaults, geographic bounds, ports, fishing grounds, violator zone, tick scaling. |
| `sim-rust/src/messages.rs` | Serializable AIS/Ocean Guard message structs: Type 1, 5, 18, 24, and Type 99 zone alert. |
| `sim-rust/src/vessel.rs` | Vessel state machine and movement/domain behavior for trawlers, gillnet, squid boats, patrol, and violator. |
| `sim-rust/src/simulator.rs` | Per-vessel async loop and TCP writer/reconnect behavior. |
| `sim-rust/src/water_mask.rs` | H3 water-mask loader and membership checks used to reduce land-crossing movement. |

## Behavior

- Uses Tokio async runtime.
- Spawns vessels as async tasks.
- Emits AIS-like JSON messages over TCP.
- Reconnects to the processor with exponential backoff.
- Supports deterministic runs through `SIM_SEED`.
- Uses water-mask H3 data to reduce land-crossing movement.
- Loads real MMSI seeds from `vietnam_vessels.csv` when available, with sequential fallback.

## Messages

- Type 1: Class A position report.
- Type 5: Class A static/voyage data.
- Type 18: Class B position report, including `nav_status`.
- Type 24: Class B static data.
- Type 99: Ocean Guard zone boundary alert.

## Configuration

- `SERVER_ADDR`: processor address.
- `VESSEL_COUNT`: fleet size.
- `SIM_SEED`: deterministic random seed.
- `START_AT_SEA_RATIO`: percentage of vessels initialized at sea.
- `INITIAL_SPREAD_DEG`: initial spread around fishing grounds.
- `TICK_INTERVAL_SCALE`: speed up/down simulator ticks for demos.
  Scenario mode accepts very small values down to `0.001`; actual per-tick sleep
  is still floored at 50 ms in `scenario.rs` to keep end-to-end verification fast
  without busy-looping.
- `VESSELS_CSV_PATH`: optional MMSI seed CSV path.
- `WATER_MASK_PATH`: optional water-mask JSON path.
