# TCP Wire Protocol Specification

> Purpose: Define the TCP NDJSON message contract between simulator and processor.
> Use when: You are changing AIS message fields, validation, or socket framing.

## Transport

- Protocol: TCP socket.
- Default address: `127.0.0.1:5000` from simulator to processor.
- Encoding: UTF-8.
- Framing: newline-delimited JSON (NDJSON), one JSON object per line.

## Related Code Files

| File | Responsibility |
|---|---|
| `sim-rust/src/messages.rs` | Defines serializable message structs. |
| `sim-rust/src/simulator.rs` | Sends serialized NDJSON over TCP and reconnects. |
| `processor-py/ingestor.py` | Reads TCP bytes, splits NDJSON frames, parses JSON. |
| `processor-py/transformer.py` | Filters supported message types and validates position fields. |

## Supported Message Types

The simulator may emit AIS-like messages:

| `msg_type` | Name | Processor behavior |
|---|---|---|
| `1` | Position Report Class A | Ingested into `raw_vms` |
| `5` | Static/Voyage Class A | Normalized and merged into `vessel_static` |
| `18` | Position Report Class B | Ingested into `raw_vms` |
| `24` | Static Data Class B | Normalized and merged into `vessel_static` |
| `99` | Ocean Guard Zone Alert | Appended to `zone_events`, not stored in `raw_vms` |

## Position Message Shape

```json
{
  "msg_type": 18,
  "mmsi": 574000099,
  "timestamp": "2026-05-25T10:00:00Z",
  "lat": 20.5,
  "lon": 109.8,
  "speed": 3.2,
  "course": 180.0,
  "heading": 182,
  "nav_status": 7
}
```

Required for ingestion:

| Field | Type | Validation |
|---|---|---|
| `msg_type` | integer | Must be `1` or `18` for storage |
| `mmsi` | integer | Required |
| `timestamp` | string | Parseable ISO timestamp |
| `lat` | number | `-90..90` |
| `lon` | number | `-180..180` |
| `speed` | number | `0..102.2` knots in current processor |
| `course` | number | Optional |
| `heading` | integer | Optional |
| `nav_status` | integer | Optional, `0..15` by AIS convention |

Invalid rows are dropped by the processor instead of failing the whole batch.
