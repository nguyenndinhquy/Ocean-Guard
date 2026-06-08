# Simulator State — `sim-rust`

> Purpose: Record the current behavior of the Rust AIS simulator.
> Use when: You are changing simulator messages, vessel behavior, networking, or config.

Status: implemented. Violator 2 (outside-EEZ) và Violator 3 (AIS-gap) đã được thêm vào
random mode — xem "Violators trong Random Mode" bên dưới. Vùng demo Vịnh Bắc Bộ
đã được siết lại ngoài khơi để marker không xuất hiện trên đất liền gần bán đảo
Lôi Châu.

**Metrics logging (2026-06-06):** Mỗi loop tàu trong `simulator.rs` hiện duy trì
`msgs_sent` và `reconnect_count`. Sau mỗi 60 lần ghi thành công lên TCP stream,
simulator phát `info!` theo mẫu `MMSI=... metrics: sent=... msgs total,
reconnects=...`, dùng trực tiếp stack `log` + `fern` hiện có.

**Regional port↔ground matching (2026-06-06):** Hàm `pick_regional_ground_idx()`
đảm bảo cảng phía Tây (lon < 106°E: Rạch Giá, Cà Mau) chỉ đến ngư trường Vịnh
Thái Lan, cảng phía Đông (lon ≥ 106°E) chỉ đến ngư trường Biển Đông. Ngăn đường
transit cắt qua bán đảo Việt Nam → không còn marker xuất hiện trên đất liền.

---

## Hai chế độ vận hành

### Random Mode (mặc định)

```bash
cd sim-rust && cargo run                             # mặc định 500 tàu
# Tuỳ chỉnh fleet size hoặc tốc độ:
VESSEL_COUNT=500 TICK_INTERVAL_SCALE=1.0 cargo run
```

- Sinh `VESSEL_COUNT` tàu ngẫu nhiên (mặc định **500**) + 3 violator cố định.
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
| V1 | `574_000_099` | Luôn đánh bắt trong vùng cấm Vịnh Bắc Bộ ngoài khơi tại `(20.55, 109.15)` | `is_violation=true` |
| V2 | `574_000_098` | Vòng tròn đánh bắt tại (15.5°N, 117°E) — ngoài EEZ (lon > 115°E) | `is_outside_zone=true` |
| V3 | `574_000_097` | Trawler bình thường trong EEZ, nhảy vị trí ~3° mỗi 20 tick | `position_quality=unreliable` |

V2 dùng custom loop (không gọi `tick()/snap_if_land()`) để tránh water-mask snap kéo về EEZ.
V3 dùng `tick()` bình thường + ghi đè `state.lat/lon` sau mỗi JUMP_EVERY tick,
sau đó snap lại water-mask trước khi emit AIS để không có marker một tick trên đất.

Hàm tương ứng trong `simulator.rs`:
- `simulate_violator_vessel()` — V1
- `simulate_outside_eez_vessel()` — V2
- `simulate_ais_gap_vessel()` — V3

## Behavior

- Uses Tokio async runtime.
- Spawns vessels as async tasks.
- Emits AIS-like JSON messages over TCP.
- Reconnects to the processor with exponential backoff.
- Tracks per-task successful writes and reconnects for periodic metrics logging.
- Supports deterministic runs through `SIM_SEED`.
- Uses water-mask H3 data to reduce land-crossing movement.
- Treats only the tightened offshore Vinh Bac Bo restricted demo bounds as navigable
  even though that contested restricted seed is outside the Vietnam EEZ water mask.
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

## Completed Additions (Session B)

| Task | File | Trạng thái |
|------|------|-----------|
| Violator 2 — Outside EEZ | `simulator.rs`, `main.rs`, `config.rs`, `vessel.rs` | ✅ Done 2026-06-05 |
| Violator 3 — AIS Gap/Jump | `simulator.rs`, `main.rs`, `config.rs`, `vessel.rs` | ✅ Done 2026-06-05 |
| `scripts/run_all_scenarios.py` | `scripts/` | ✅ Done 2026-06-05 |

## Verified (Session E — 2026-06-06)

`cargo check`, `cargo clippy -- -D warnings`, and
`CARGO_TARGET_DIR=target-codex-test cargo test` pass. Current Rust tests: 25/25.
Scenario unit tests confirmed in `sim-rust/src/scenario.rs`:

| Test | Verifies |
|------|---------|
| `test_gt_count_equals_ais_count` | GT records == emitted AIS count per vessel scenario |
| `test_sim_clock_advances_by_tick_seconds` | Each tick timestamp advances by exactly `tick_seconds` |
| `test_transit_course_matches_bearing` | Computed course matches geodesic bearing of movement |
| `test_derive_jump_anomaly` | Position-jump segment → `position_quality = unreliable` |
| `test_gap_no_ais_emitted` | Gap segment → no AIS points emitted |
| `test_derive_fishing_in_restricted` | Fishing in restricted zone → `risk = critical` |
| `test_derive_legal_fishing_eez` | Legal fishing in EEZ → `risk = watch` |
| `old_leizhou_restricted_target_is_not_water` | Former V1 land target `(20.8, 110.0)` is rejected by water mask |

## Verified (Session F — 2026-06-06)

- `cargo check` pass
- `cargo test` pass — current total 25/25
- `cargo clippy -- -D warnings` clean
- Temporary TCP sink spot-check confirmed periodic metrics logging in `sim.log`:
  `MMSI=574000099 metrics: sent=60 msgs total, reconnects=0`
