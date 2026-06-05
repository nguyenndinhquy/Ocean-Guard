# Simulator State — `sim-rust`

> Purpose: Record the current behavior of the Rust AIS simulator.
> Use when: You are changing simulator messages, vessel behavior, networking, or config.

Status: implemented. Violator 2 (outside-EEZ) và Violator 3 (AIS-gap) đang trong kế hoạch
thêm vào — xem "Planned additions" bên dưới.

---

## Hai chế độ vận hành

### Random Mode (mặc định)

```bash
cd sim-rust && cargo run
# Hoặc tuỳ chỉnh:
VESSEL_COUNT=500 TICK_INTERVAL_SCALE=1.0 cargo run
```

- Sinh `VESSEL_COUNT` tàu ngẫu nhiên + các violator cố định.
- State machine mỗi tàu: `AtPort → TransitToGround → Fishing → TransitToPort → lặp`.
- Chạy liên tục cho đến khi Ctrl+C.
- **Không có ground truth** — dùng để demo dashboard trực quan.
- Kết hợp với `processor-py` đang chạy để populate DuckDB real-time.

### Scenario Mode

```bash
cd sim-rust
SIM_MODE=scenario SCENARIO_FILE=scenarios/restricted_fishing.json cargo run
# Chạy tất cả 8 kịch bản qua script:
python scripts/run_all_scenarios.py
```

- Chạy 1 file JSON kịch bản tại một thời điểm (8 kịch bản trong `sim-rust/scenarios/`).
- Mỗi kịch bản: 1–2 tàu có hành trình lập trình sẵn + ground truth JSONL.
- **Tự exit** sau khi gửi hết điểm — không cần Ctrl+C.
- Ground truth bị **overwrite** mỗi run; dùng `run_all_scenarios.py` để merge cả 8.
- Dùng để đo độ chính xác detector (PASS/FAIL, match rate) cho luận văn.

---

## File Summary

| File | Summary |
|---|---|
| `sim-rust/src/main.rs` | Simulator entry point: reads env vars, loads MMSI seed/water mask, builds fleet, starts vessel tasks. |
| `sim-rust/src/config.rs` | Runtime constants: server defaults, fleet defaults, geographic bounds, ports, fishing grounds, violator zone, tick scaling. |
| `sim-rust/src/messages.rs` | Serializable AIS/Ocean Guard message structs: Type 1, 5, 18, 24, and Type 99 zone alert. |
| `sim-rust/src/vessel.rs` | Vessel state machine and movement/domain behavior for trawlers, gillnet, squid boats, patrol, and violator. |
| `sim-rust/src/simulator.rs` | Per-vessel async loop and TCP writer/reconnect behavior. |
| `sim-rust/src/water_mask.rs` | H3 water-mask loader and membership checks used to reduce land-crossing movement. |

## Violators trong Random Mode

| # | MMSI | Hành vi | Detector flag |
|---|------|---------|--------------|
| V1 (hiện có) | `VIOLATOR_MMSI` (config.rs) | Luôn đánh bắt trong vùng cấm Vịnh Bắc Bộ | `is_violation=true` |
| V2 (planned) | `VIOLATOR_OUTSIDE_EEZ_MMSI` | Đi ra ngoài đường EEZ 200 hải lý khi đánh bắt | `is_outside_zone=true` |
| V3 (planned) | `VIOLATOR_AIS_GAP_MMSI` | Đang di chuyển rồi đột ngột "nhảy" vị trí (tắt AIS giữa biển) | `position_quality=unreliable` |

V2 và V3 sẽ được thêm vào `sim-rust/src/simulator.rs` và spawn trong `main.rs`.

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
- `SIM_MODE`: `random` (default) hoặc `scenario`.
- `SCENARIO_FILE`: đường dẫn file JSON kịch bản (chỉ dùng khi `SIM_MODE=scenario`).
- `GROUND_TRUTH_OUT`: đường dẫn file JSONL ground truth output (chỉ `scenario` mode).
- `TICK_INTERVAL_SCALE` (scenario): 0.01 ≈ 10 phút tổng cho 8 kịch bản; floor 50ms/tick.

## Planned Additions

| Task | File | Mô tả |
|------|------|-------|
| Violator 2 — Outside EEZ | `simulator.rs`, `main.rs`, `config.rs` | Tàu thoát ra ngoài EEZ khi đánh bắt |
| Violator 3 — AIS Gap/Jump | `simulator.rs`, `vessel.rs`, `config.rs` | Tàu nhảy vị trí đột ngột (tắt AIS) |
| `scripts/run_all_scenarios.py` | scripts/ | Chạy 8 kịch bản, merge GT, in lệnh evaluator |
| Evaluator thesis output | `scripts/evaluate_detector_scenarios.py` | Header song ngữ, `--output`, verdict to stdout |
