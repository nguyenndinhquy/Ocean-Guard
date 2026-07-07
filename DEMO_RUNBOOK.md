# Ocean Guard — Demo Runbook & Hướng Dẫn Thuyết Trình

> Dành cho: sinh viên bảo vệ, giảng viên hướng dẫn, hội đồng chấm điểm, người đọc cold start.
> Last updated: 2026-06-21

---

## 1. Kiến Trúc Nhanh

```
sim-rust (Rust/Tokio)
  500 tàu ngẫu nhiên + 3 violator cố định
        │  TCP NDJSON  :5000
        ▼
processor-py (Python/Polars)
  Validate → H3 enrichment → is_violation / is_outside_zone
        │  DuckDB  data/db/ocean_guard.db
        ▼
dashboard (Streamlit/PyDeck)
  Live map · Violation alerts · Trip detail · Data health
```

**Ba violator cố định (random mode):**

| MMSI | Tên | Loại vi phạm |
|------|-----|--------------|
| 574000099 (V1) | Tàu cấm Vịnh Bắc Bộ | Đánh bắt trong vùng cấm → `is_violation=true` |
| 574000098 (V2) | Tàu ngoài EEZ | Hoạt động ngoài vùng → `is_outside_zone=true` |
| 574000097 (V3) | Tàu tắt AIS | Nhảy vị trí đột ngột → `position_quality=unreliable` |

---

## 2. Prerequisites

### 2.1 System Requirements

| Yêu cầu | Tối thiểu | Đã test |
|---------|-----------|---------|
| Python | 3.10+ | 3.14.3 |
| Rust toolchain | 1.75+ | 1.95.0 |
| RAM | 8 GB | 24 GB (500 tàu) |
| Disk trống | 2 GB | — |

### 2.2 Python Dependencies

```bash
# Từ project root (ocean-guard/)
pip install -r requirements.txt
```

Key packages: `polars`, `duckdb`, `h3`, `streamlit`, `pydeck`, `geopandas`, `shapely`.

### 2.3 Required Data Files (đã commit vào repo)

| File | Dùng bởi |
|------|----------|
| `data/seeds/vietnam_vessels.csv` | Simulator — MMSI seeds |
| `data/seeds/vietnam_water_h3_res9.json` | Water mask (processor + dashboard) |
| `data/seeds/restricted_zones_h3.json` | Restricted-zone H3 cells (processor) |
| `data/seeds/Data_AIS_VN_2024_Filtered.parquet` | Historical AIS layer (dashboard) |
| `data/seeds/Data_Vessels_VN_Filtered.parquet` | Vessel registry (dashboard) |

### 2.4 Geo Data (tải về thủ công)

| Files | Target directory | Nguồn |
|-------|-----------------|-------|
| `eez_v12.gpkg`, `eez_12nm_v4.gpkg`, `eez_24nm_v4.gpkg`, `eez_internal_waters_v4.gpkg` | `data/geo/eez/` | Marine Regions |
| `World_Fao_Zones.shp` + sidecar `.dbf .prj .sbn .shx` | `data/geo/fao/` | FAO GeoNetwork |

> Thiếu geo → dashboard vẫn chạy nhưng không render đường biên vùng biển. Banner vàng = expected.

### 2.5 Environment Variables

| Biến | Mặc định | Mô tả |
|------|----------|-------|
| `SERVER_ADDR` | `127.0.0.1:5000` | Địa chỉ processor TCP |
| `VESSEL_COUNT` | `500` | Số tàu random (không tính 3 violator) |
| `SIM_SEED` | random | Set cố định để replay deterministic |
| `TICK_INTERVAL_SCALE` | `1.0` | `0.05` = nhanh 20×, `2.0` = chậm 2× |
| `SIM_MODE` | `random` | `random` hoặc `scenario` |
| `SCENARIO_FILE` | — | Path file JSON (chỉ dùng khi `SIM_MODE=scenario`) |
| `START_AT_SEA_RATIO` | `0.7` | Tỉ lệ tàu bắt đầu ngoài biển (0.0–1.0) |
| `INITIAL_SPREAD_DEG` | `0.5` | Jitter ban đầu quanh ngư trường (độ) |

---

## 3. Pre-Run Checklist

```
[ ] pip install -r requirements.txt       (lần đầu)
[ ] cargo build --release -p sim-rust     (lần đầu, ~2-3 phút)
[ ] data/geo/eez/ và data/geo/fao/ có đủ file  (dashboard zones)
[ ] Port 5000 trống                        (processor TCP listener)
[ ] Không có process nào đang giữ data/db/ocean_guard.db  (DuckDB single-writer)
```

---

## 4. Demo Chuẩn — Live 500 Tàu

> **Thứ tự bắt buộc:** Processor → Seed → Simulator → Dashboard.
> Mở 3 terminal riêng biệt từ project root `ocean-guard/`.

### Bước 0 — Reset DB

```powershell
# Xóa hoàn toàn (đơn giản nhất)
Remove-Item data\db\ocean_guard.db -ErrorAction SilentlyContinue

# Hoặc reset + giữ schema (xóa data, không xóa file)
python scripts/reset_db.py
```

### Bước 1 — Terminal 1: Start Processor

```bash
cd processor-py && python run_ingest.py
```

Chờ thấy:
```
[INFO] TCP server listening on 0.0.0.0:5000
[INFO] DuckDB schema ready: data/db/ocean_guard.db
```

**Giữ terminal này mở suốt demo.**

### Bước 2 — Terminal 2: Seed Lịch Sử (khuyến nghị)

Sinh ~360.000 hàng dữ liệu lịch sử (bao gồm 3 violator) để dashboard có data ngay khi mở.

```bash
python scripts/seed_history.py --vessels 500 --tick-secs 30
```

Chờ ~30–60 giây:
```
[seed] Fleet: 500 vessels + 3 violators
[seed] Done. Total rows: ~360,000 | Elapsed: ~45s
```

**Xác nhận 3 violator có data:**
```python
import duckdb
c = duckdb.connect("data/db/ocean_guard.db", read_only=True)
print(c.execute("""
    SELECT mmsi,
           COUNT(*)                    AS ticks,
           SUM(is_violation::INT)      AS violations,
           SUM(is_outside_zone::INT)   AS outside,
           SUM(CASE WHEN position_quality='unreliable' THEN 1 ELSE 0 END) AS unreliable
    FROM raw_vms
    WHERE mmsi IN (574000097, 574000098, 574000099)
    GROUP BY mmsi ORDER BY mmsi DESC
""").df())
c.close()
```

### Bước 3 — Terminal 2: Start Simulator (live)

```bash
cd sim-rust && cargo run --release
```

**Phải thấy đủ 3 dòng violator:**
```
[INFO] Spawning 500 regular vessels
[INFO] Spawning violator V1 MMSI=574000099 (restricted zone)
[INFO] Spawning violator V2 MMSI=574000098 (outside EEZ)
[INFO] Spawning violator V3 MMSI=574000097 (AIS gap)
[INFO] All vessels connected to 127.0.0.1:5000
```

### Bước 4 — Verify DuckDB

```bash
python scripts/verify_duckdb.py
```

Kết quả: row counts cho `raw_vms`, `vessels_registry`, `vessel_static`, `zone_events` + violation/outside summary.

### Bước 5 — Terminal 3: Open Dashboard

```bash
cd dashboard && streamlit run main.py
```

Mở trình duyệt: **http://localhost:8501**

| Panel | Expected |
|-------|----------|
| Live map | ~500 chấm tàu + mũi tên hướng đi trên EEZ Việt Nam |
| Restricted zones | Hex đỏ H3 ở Vịnh Bắc Bộ |
| IUU Violations | V1 (574000099) `is_violation=true` |
| Outside zone | V2 (574000098) `is_outside_zone=true` |
| Vessel trail | Đường màu (xanh→đỏ theo risk) + timestamp slider |
| Data health | Xanh khi đủ geo; vàng nếu thiếu FAO/EEZ |

---

## 5. Điều Chỉnh Demo

### 5.1 Tốc Độ Simulator

```bash
TICK_INTERVAL_SCALE=0.2  cargo run --release   # Nhanh 5× — phù hợp demo
TICK_INTERVAL_SCALE=0.05 cargo run --release   # Nhanh 20× — thấy rõ movement ngay
TICK_INTERVAL_SCALE=2.0  cargo run --release   # Chậm 2× — quan sát kỹ, ít CPU
```

### 5.2 Số Lượng Tàu

```bash
VESSEL_COUNT=0   cargo run --release   # Chỉ 3 violator — nhẹ nhất, dễ quan sát
VESSEL_COUNT=50  cargo run --release   # Máy yếu
VESSEL_COUNT=200 cargo run --release   # Cân bằng
VESSEL_COUNT=500 cargo run --release   # Mặc định — demo thực tế
VESSEL_COUNT=1000 cargo run --release  # Stress test (≥16 GB RAM)
```

### 5.3 Seed Theo Nhu Cầu

```bash
python scripts/seed_history.py --vessels 100 --tick-secs 60   # Nhanh ~5s
python scripts/seed_history.py --vessels 500 --tick-secs 30   # Đầy đủ ~45s
python scripts/seed_history.py --vessels 500 --tick-secs 30 --from "2026-06-07T00:00:00"
```

### 5.4 Deterministic (Replay Được)

```bash
SIM_SEED=42 VESSEL_COUNT=500 TICK_INTERVAL_SCALE=0.1 cargo run --release
```

### 5.5 Reset + Reseed Nhanh

```bash
python scripts/reset_db.py && python scripts/seed_history.py --vessels 500 --tick-secs 30
```

---

## 6. Chế Độ Kịch Bản (Đánh Giá Luận Văn)

### 6.1 Các Kịch Bản Có Sẵn (`sim-rust/scenarios/`)

| # | File | Mô tả | Expected |
|---|------|-------|----------|
| 1 | `restricted_fishing.json` | V1 đánh bắt trong vùng cấm | `is_violation=true`, `critical` |
| 2 | `approach_restricted_then_enter.json` | Tàu tiến vào từng bước | risk `normal→watch→warning→critical` |
| 3 | `near_restricted_turn_away.json` | Gần vùng cấm, quay đầu | không vi phạm, risk≤`watch` |
| 4 | `position_jump.json` | Nhảy 10° trong 1 tick (tắt AIS) | `position_quality=unreliable` |
| 5 | `legal_trawler_zigzag.json` | Lưới kéo zigzag hợp pháp | không vi phạm dù `suspected_fishing` |
| 6 | `legal_purse_seine_circle.json` | Vây lưới vòng tròn hợp pháp | không vi phạm |
| 7 | `slow_transit_not_fishing.json` | Transit chậm, false-positive ≤10% | false positive thấp |
| 8 | `anchored_not_fishing.json` | Neo đậu hợp pháp | không vi phạm |

### 6.2 Chạy Tất Cả 8 Kịch Bản + Bộ Kiểm Tra

```bash
# Bước 0 — dọn dữ liệu kịch bản cũ (processor TẮT khi chạy — DuckDB single-writer)
# Evaluator gom mọi dòng theo MMSI kịch bản, dòng cũ sẽ làm sai accuracy.
python scripts/clean_scenario_rows.py

# Terminal 1 — bật processor
# Terminal 2:
python scripts/run_all_scenarios.py --tick-scale 0.01
# → ~20 phút, kết quả chuẩn ghi vào logs/ground-truth/ground_truth.jsonl

python scripts/evaluate_detector_scenarios.py \
    --db data/db/ocean_guard.db \
    --truth logs/ground-truth/ground_truth.jsonl
```

**Kết quả cần thấy (citable trong thesis):**
```
Kết quả chuẩn: tải 2367 bản ghi từ logs/ground-truth/ground_truth.jsonl
Kết quả bộ phát hiện: 2367 hàng trong raw_vms cho 8 MMSI

============================================================
TÓM TẮT ĐỘ CHÍNH XÁC THEO TRƯỜNG
============================================================
Trường                     Đúng     Sai    Tổng  Độ chính xác
------------------------------------------------------------
activity_state             2367        0    2367        100.0%
risk_level                 2367        0    2367        100.0%
position_quality           2367        0    2367        100.0%

Tỉ lệ khớp bản ghi: 2367/2367 (100.0%) trong ±45s  |  0 không khớp

============================================================
TIÊU CHÍ CHẤP NHẬN KỊCH BẢN
============================================================
  [PASS]   restricted_fishing                OK (...)
  [PASS]   position_jump                     OK (...)
  [PASS]   approach_restricted_then_enter    OK
  [PASS]   near_restricted_turn_away         OK (không có điểm nào đạt mức nguy hiểm)
  [PASS]   legal_trawler_zigzag              OK (... điểm zigzag nghi ngờ đánh bắt; không có điểm nguy hiểm)
  [PASS]   legal_purse_seine_circle          OK (không có điểm nào đạt mức nguy hiểm)
  [PASS]   slow_transit_not_fishing          OK (tỉ lệ nhận định sai nghi ngờ đánh bắt 0.0%)
  [PASS]   anchored_not_fishing              OK (không có điểm neo đậu nào bị nhận dạng nghi ngờ đánh bắt)

[PASS] Tất cả kịch bản bắt buộc đã vượt qua.
```

### 6.3 Chạy Từng Kịch Bản Riêng

> **Bắt buộc khi muốn thấy tàu kịch bản trên bản đồ live:** set `SIM_START_TIME` = giờ **UTC**
> hiện tại. File JSON có `start_time` cố định trong quá khứ — thiếu override này, dữ liệu kịch bản
> rơi ngoài cửa sổ live (bản đồ neo theo `MAX(timestamp)`) và không bao giờ hiện lên map.

```bash
cd sim-rust
SIM_MODE=scenario SCENARIO_FILE=scenarios/restricted_fishing.json \
  SIM_START_TIME=$(date -u +%Y-%m-%dT%H:%M:%SZ) cargo run --release
```

```powershell
# PowerShell
cd sim-rust
$env:SIM_MODE="scenario"; $env:SCENARIO_FILE="scenarios/restricted_fishing.json"
$env:SIM_START_TIME=(Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
cargo run --release
```

```python
# Xem kết quả trong DuckDB
import duckdb
c = duckdb.connect("data/db/ocean_guard.db", read_only=True)
print(c.execute("""
    SELECT mmsi, timestamp, lat, lon, nav_status,
           activity_state, risk_level, is_violation, position_quality
    FROM raw_vms ORDER BY timestamp DESC LIMIT 20
""").df().to_string())
c.close()
```

### 6.4 Tốc Độ Cao (Demo Nhanh ~30 giây/kịch bản)

```bash
cd sim-rust
SIM_MODE=scenario SCENARIO_FILE=scenarios/restricted_fishing.json \
  SIM_START_TIME=$(date -u +%Y-%m-%dT%H:%M:%SZ) \
  TICK_INTERVAL_SCALE=0.05 cargo run --release
```

### 6.5 Dọn Dữ Liệu Kịch Bản Sau Demo (bắt buộc trước khi quay lại live)

> Tick-scale nhỏ dồn nhiều giờ mô phỏng vào vài phút → timestamp cuối của kịch bản
> **vượt giờ thực vài tiếng**. Bản đồ live neo theo `MAX(timestamp)`, nên nếu không dọn,
> tàu live (random sim) sẽ vô hình cho đến khi giờ thực đuổi kịp.

```bash
# Processor phải TẮT (Ctrl+C) trước khi chạy
python scripts/clean_scenario_rows.py
# → xóa MMSI 999100001-999100008 khỏi raw_vms/zone_events, xác nhận MAX(timestamp) về thực tại
```

---

## 7. Viết Kịch Bản JSON

### 7.1 Cấu Trúc File

```json
{
  "name": "ten_kich_ban",
  "start_time": "2026-06-01T10:00:00Z",
  "tick_seconds": 30,
  "vessels": [
    {
      "mmsi": 574999001,
      "class": "B",
      "ship_type": "fishing",
      "vessel_name": "TEN TAU",
      "call_sign": "XV000001",
      "segments": [ ... ]
    }
  ]
}
```

### 7.2 Các Loại Segment

**`transit`** — Di chuyển thẳng A→B:
```json
{ "type": "transit", "from": [lat, lon], "to": [lat, lon],
  "duration_min": 30, "speed_kn": 10.0, "nav_status": 0,
  "truth_activity": "transit", "truth_violation": false, "truth_anomaly": "none" }
```

**`circle`** — Vòng tròn (mô phỏng đánh bắt):
```json
{ "type": "circle", "center": [lat, lon], "radius_nm": 2.0,
  "duration_min": 30, "speed_kn": 3.0, "nav_status": 7,
  "truth_activity": "fishing", "truth_violation": true, "truth_anomaly": "none" }
```
> `nav_status: 7` = "Engaged in Fishing" → trigger `is_fishing=true`.

**`jump`** — Nhảy vị trí (tắt AIS):
```json
{ "type": "jump", "from": [lat1, lon1], "to": [lat2, lon2], "nav_status": 0,
  "truth_activity": "transit", "truth_violation": false, "truth_anomaly": "jump" }
```
> Processor tính `implied_speed > 45 kn` → `position_quality=unreliable`.

**`gap`** — Im lặng (không gửi AIS):
```json
{ "type": "gap", "position": [lat, lon], "duration_min": 30,
  "truth_activity": "transit", "truth_violation": false, "truth_anomaly": "gap" }
```

### 7.3 Tọa Độ Tham Khảo

| Khu vực | Lat | Lon | Ghi chú |
|---------|-----|-----|---------|
| Vùng cấm Vịnh Bắc Bộ (giữa) | 20.55 | 109.15 | `is_violation=true` |
| Biên vùng cấm (gần) | 20.70 | 109.40 | Tiệm cận, chưa vi phạm |
| Ngoài EEZ Việt Nam | 20.50 | 115.30 | `is_outside_zone=true` |
| Ngư trường Côn Đảo | 8.80 | 107.00 | Hợp pháp |
| Ngư trường Bình Thuận | 10.50 | 108.80 | Hợp pháp |
| Ngư trường Khánh Hòa | 12.50 | 109.50 | Hợp pháp |
| Cảng Vũng Tàu (offshore) | 10.25 | 107.24 | Vùng neo đậu |
| Cảng Đà Nẵng (offshore) | 16.12 | 108.38 | Vùng neo đậu |

> Để `truth_violation: true` có hiệu quả, tọa độ `circle.center` phải nằm trong H3 cell thuộc `restricted_zones_h3.json`. Vùng cấm Vịnh Bắc Bộ: lat 20.0–21.1°N, lon 108.7–109.45°E.

---

## 8. Kịch Bản Demo Cho Hội Đồng (8 phút)

### Chuẩn Bị Trước Khi Lên

```bash
# Reset và seed sẵn
Remove-Item data\db\ocean_guard.db -ErrorAction SilentlyContinue
cd processor-py && python run_ingest.py          # T1 — chạy ngầm
python scripts/seed_history.py --vessels 500 --tick-secs 30
cd sim-rust && TICK_INTERVAL_SCALE=0.3 cargo run --release   # T2
cd dashboard && streamlit run main.py            # T3
```

### Màn 1 — Giới Thiệu Hệ Thống (0:00–1:30)

1. Mở tab **"Bản đồ Live"** → chỉ 500 chấm đang di chuyển
2. Phóng to Vịnh Bắc Bộ → hex đỏ = vùng cấm
3. Click chấm đỏ V1 (574000099) → trail + chi tiết vi phạm
4. Chỉ panel **"Vi phạm IUU"** → alert real-time

### Màn 2 — Demo Kịch Bản Vào Vùng Cấm (1:30–3:30)

```bash
# Dừng random simulator (Ctrl+C T2) → chạy kịch bản
# SIM_START_TIME (UTC!) bắt buộc để tàu kịch bản hiện trên bản đồ live
cd sim-rust
SIM_MODE=scenario \
  SCENARIO_FILE=scenarios/approach_restricted_then_enter.json \
  SIM_START_TIME=$(date -u +%Y-%m-%dT%H:%M:%SZ) \
  TICK_INTERVAL_SCALE=0.1 cargo run --release
```

Quan sát: risk chuyển `normal → watch → warning → critical` khi tàu vào vùng cấm.
Bản đồ tự refresh mỗi 60s — bấm nút **↺** trên sidebar để cập nhật ngay khi thuyết trình.

> Kịch bản đẩy `MAX(timestamp)` vượt giờ thực — sau Màn 2/3, nếu muốn quay lại bản đồ
> live 500 tàu: tắt processor → `python scripts/clean_scenario_rows.py` → bật lại (xem §6.5).
> Trình tự demo gợi ý đã xếp Màn live TRƯỚC Màn kịch bản để không cần dọn giữa buổi.

### Màn 3 — Demo Phát Hiện Tắt AIS (3:30–5:00)

```bash
cd sim-rust
SIM_MODE=scenario \
  SCENARIO_FILE=scenarios/position_jump.json \
  SIM_START_TIME=$(date -u +%Y-%m-%dT%H:%M:%SZ) \
  TICK_INTERVAL_SCALE=0.05 cargo run --release
```

Quan sát: Tàu 574100008 nhảy ~10° trong 1 tick → `position_quality=unreliable`.

### Màn 4 — Kết Quả Bộ Kiểm Tra (5:00–6:30)

```bash
python scripts/evaluate_detector_scenarios.py \
    --db data/db/ocean_guard.db \
    --truth logs/ground-truth/ground_truth.jsonl
```

Show terminal output: **8/8 PASS, tỉ lệ khớp 100%**.

### Timeline Gợi Ý

```
0:00–1:30   Kiến trúc + start order
1:30–3:30   Dashboard live: map, violation panel, vessel detail
3:30–5:00   Scenario restricted_fishing: realtime alert
5:00–6:30   Scenario position_jump: AIS spoof detection
6:30–7:30   Bộ kiểm tra: 8/8 PASS, tỉ lệ khớp 100%
7:30–8:00   Q&A mở đầu
```

---

## 9. Troubleshooting

### Port 5000 bận

```powershell
netstat -ano | findstr :5000   # Tìm PID
taskkill /PID <PID> /F         # Kill theo PID
```

Hoặc đổi port:
```bash
SERVER_ADDR=127.0.0.1:5001 python run_ingest.py   # T1
SERVER_ADDR=127.0.0.1:5001 cargo run --release    # T2
```

### DuckDB lock (chỉ 1 writer)

```
IOException: Could not set lock on file "data/db/ocean_guard.db"
```

```powershell
taskkill /IM python.exe /F   # Đóng tất cả Python
# Khởi động lại đúng thứ tự
```

### Dashboard trống sau seed

```bash
python -c "
import duckdb; c=duckdb.connect('data/db/ocean_guard.db',read_only=True)
print(c.execute('SELECT COUNT(*), SUM(is_violation::INT), SUM(is_outside_zone::INT) FROM raw_vms').fetchone())
c.close()"
# → (360000, ...) = OK  |  (0,) = seed chưa chạy
```

Sau khi xác nhận có rows: refresh browser **F5**.

### Simulator kết nối nhưng processor không log

Sai thứ tự — simulator kết nối trước khi processor mở port.
→ Dừng simulator → chờ thấy `[INFO] TCP server listening` ở T1 → chạy lại simulator.

### `cargo run` chậm lần đầu

```bash
cd sim-rust && cargo build --release   # Build một lần
VESSEL_COUNT=500 ./target/release/sim-rust   # Chạy binary trực tiếp
```

### Kịch bản không sinh kết quả chuẩn

```bash
ls logs/ground-truth/              # Kiểm tra thư mục
mkdir -p logs/ground-truth         # Tạo nếu thiếu
# Chạy lại với SIM_MODE=scenario đúng
```

### Water mask không load

```
[WARNING] Water mask not found, all positions treated as water
```

→ Kiểm tra `data/seeds/vietnam_water_h3_res9.json` tồn tại. Nếu mất: `git checkout data/seeds/`.

### Missing Parquet (AIS 2024)

```
FileNotFoundError: data/seeds/Data_AIS_VN_2024_Filtered.parquet
```

→ File đã commit vào repo. Nếu mất: `git checkout data/seeds/`.

---

## 10. Quick Reference

```bash
# === SETUP (lần đầu) ===
pip install -r requirements.txt
cd sim-rust && cargo build --release && cd ..

# === RESET ===
Remove-Item data\db\ocean_guard.db -ErrorAction SilentlyContinue
# hoặc:
python scripts/reset_db.py

# === KHỞI ĐỘNG ĐẦY ĐỦ ===
# T1 — Processor
cd processor-py && python run_ingest.py
# T2 — Seed + Simulator (sau khi T1 ready)
python scripts/seed_history.py --vessels 500 --tick-secs 30
cd sim-rust && TICK_INTERVAL_SCALE=0.2 cargo run --release
# T3 — Dashboard
cd dashboard && streamlit run main.py   # → http://localhost:8501

# === CHỈ VIOLATOR (demo nhẹ) ===
VESSEL_COUNT=0 TICK_INTERVAL_SCALE=0.1 cargo run --release

# === MỘT KỊCH BẢN NHANH ===
cd sim-rust
SIM_MODE=scenario SCENARIO_FILE=scenarios/restricted_fishing.json \
  TICK_INTERVAL_SCALE=0.05 cargo run --release

# === CHẠY BỘ KIỂM TRA ===
python scripts/run_all_scenarios.py --tick-scale 0.01
python scripts/evaluate_detector_scenarios.py \
    --db data/db/ocean_guard.db \
    --truth logs/ground-truth/ground_truth.jsonl

# === KIỂM TRA DB NHANH ===
python scripts/verify_duckdb.py
python -c "
import duckdb; c=duckdb.connect('data/db/ocean_guard.db',read_only=True)
print(c.execute('SELECT COUNT(*), SUM(is_violation::INT), SUM(is_outside_zone::INT) FROM raw_vms').fetchone())
c.close()"
```
