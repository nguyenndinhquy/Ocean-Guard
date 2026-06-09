# Ocean Guard — Hướng Dẫn Demo Live & Điều Chỉnh Kịch Bản

> Dành cho: sinh viên bảo vệ đồ án, giảng viên hướng dẫn, hội đồng chấm điểm.
> Mục tiêu: chạy được demo live thuyết phục nhất, điều chỉnh linh hoạt theo yêu cầu.
> Last updated: 2026-06-07

---

## Mục Lục

1. [Kiến Trúc Nhanh](#1-kiến-trúc-nhanh)
2. [Chuẩn Bị Một Lần Duy Nhất](#2-chuẩn-bị-một-lần-duy-nhất)
3. [Demo Chuẩn — Live 500 Tàu](#3-demo-chuẩn--live-500-tàu)
4. [Điều Chỉnh Demo Theo Ý Muốn](#4-điều-chỉnh-demo-theo-ý-muốn)
5. [Chạy Từng Kịch Bản (Scenario Mode)](#5-chạy-từng-kịch-bản-scenario-mode)
6. [Viết & Sửa Kịch Bản JSON](#6-viết--sửa-kịch-bản-json)
7. [Kịch Bản Thuyết Trình Cho Hội Đồng](#7-kịch-bản-thuyết-trình-cho-hội-đồng)
8. [Xử Lý Sự Cố Nhanh](#8-xử-lý-sự-cố-nhanh)

---

## 1. Kiến Trúc Nhanh

```
sim-rust (Rust/Tokio)
  500 tàu ngẫu nhiên + 3 violator cố định
        │
        │ TCP NDJSON  :5000
        ▼
processor-py (Python/Polars)
  Validate → H3 enrichment → is_violation / is_outside_zone
        │
        │ DuckDB  data/db/ocean_guard.db
        ▼
dashboard (Streamlit/PyDeck)
  Live map · Violation alerts · Trip detail · Data health
```

**Ba violator cố định trong random mode:**

| MMSI | Tên | Loại vi phạm |
|------|-----|--------------|
| 574000099 (V1) | Tàu cấm Vịnh Bắc Bộ | Đánh bắt trong vùng cấm → `is_violation=true` |
| 574000098 (V2) | Tàu ngoài EEZ | Hoạt động ngoài vùng cho phép → `is_outside_zone=true` |
| 574000097 (V3) | Tàu tắt AIS | Nhảy vị trí đột ngột → `position_quality=unreliable` |

---

## 2. Chuẩn Bị Một Lần Duy Nhất

### 2.1 Cài đặt dependencies

```bash
# Từ project root (ocean-guard/)
pip install -r requirements.txt

# Build Rust (lần đầu ~2-3 phút)
cd sim-rust && cargo build --release && cd ..
```

### 2.2 Kiểm tra geo data

```
data/geo/eez/   ← cần: eez_v12.gpkg, eez_12nm_v4.gpkg, eez_24nm_v4.gpkg, eez_internal_waters_v4.gpkg
data/geo/fao/   ← cần: World_Fao_Zones.shp + .dbf, .prj, .sbn, .shx
```

> Thiếu geo → dashboard vẫn chạy nhưng vùng biển không render đường biên.
> Chỉ cần seed data trong `data/seeds/` (đã commit vào repo).

### 2.3 Kiểm tra port và DB

```powershell
# Kiểm tra port 5000 trống
netstat -ano | findstr :5000
# Không có output → OK

# Kiểm tra không có DB lock
python -c "import duckdb; c=duckdb.connect('data/db/ocean_guard.db'); print('DB OK'); c.close()"
```

---

## 3. Demo Chuẩn — Live 500 Tàu

> **Thứ tự bắt buộc:** Processor → Seed → Simulator → Dashboard.
> Mở 3 terminal riêng biệt.

### Bước 0 — Reset DB (bắt đầu demo mới)

```powershell
# Xóa hoàn toàn (đơn giản nhất)
Remove-Item data\db\ocean_guard.db -ErrorAction SilentlyContinue
```

Hoặc chỉ xóa dữ liệu, giữ schema:

```python
import duckdb
c = duckdb.connect("data/db/ocean_guard.db")
c.execute("DELETE FROM raw_vms")
c.execute("DELETE FROM zone_events")
c.execute("DELETE FROM vessel_static")
c.close()
print("Cleared.")
```

---

### Bước 1 — Terminal 1: Khởi động Processor

```bash
cd processor-py && python run_ingest.py
```

Chờ thấy:
```
[INFO] TCP server listening on 0.0.0.0:5000
[INFO] DuckDB schema ready: data/db/ocean_guard.db
```

**Giữ terminal này mở suốt demo.**

---

### Bước 2 — Terminal 2: Seed Lịch Sử (khuyến nghị cho demo)

Sinh ~360.000 hàng dữ liệu lịch sử thực tế (bao gồm 3 violator) để dashboard có data ngay khi mở.

```bash
python scripts/seed_history.py --vessels 500 --tick-secs 30
```

Chờ ~30–60 giây:
```
[seed] Fleet: 500 vessels + 3 violators
[seed] Done. Total rows: ~360,000 | Elapsed: ~45s
```

**Xác nhận 3 violator đã có data:**
```python
import duckdb
c = duckdb.connect("data/db/ocean_guard.db", read_only=True)
print(c.execute("""
    SELECT mmsi,
           COUNT(*) AS ticks,
           SUM(is_violation::INT) AS violations,
           SUM(is_outside_zone::INT) AS outside,
           SUM(CASE WHEN position_quality='unreliable' THEN 1 ELSE 0 END) AS unreliable
    FROM raw_vms
    WHERE mmsi IN (574000097, 574000098, 574000099)
    GROUP BY mmsi ORDER BY mmsi DESC
""").df())
c.close()
```

---

### Bước 3 — Terminal 2: Khởi động Simulator (live)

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

Cứ ~30 giây, Terminal 1 sẽ in ra các dòng ingest mới.

---

### Bước 4 — Terminal 3: Mở Dashboard

```bash
cd dashboard && streamlit run main.py
```

Mở trình duyệt: **http://localhost:8501**

**Dashboard sẽ hiển thị:**
- Bản đồ với ~500 chấm tàu + mũi tên hướng đi
- Vùng cấm màu đỏ (H3 hex) ở Vịnh Bắc Bộ
- Panel vi phạm IUU: V1 (MMSI 574000099) xuất hiện ngay
- Panel ngoài vùng: V2 (MMSI 574000098)
- Data health: xanh lá khi có đủ geo data

---

## 4. Điều Chỉnh Demo Theo Ý Muốn

### 4.1 Tốc Độ Simulator

```bash
# Mặc định: mỗi tick = 30 giây thực tế (thực tế giả lập)
cargo run --release

# Demo nhanh 5× — phù hợp khi cần thấy nhiều movement trong ngắn thời gian
TICK_INTERVAL_SCALE=0.2 cargo run --release

# Demo cực nhanh 20× — tất cả vessel di chuyển thấy rõ trong 2-3 phút
TICK_INTERVAL_SCALE=0.05 cargo run --release

# Demo chậm 2× — để quan sát kỹ từng bước (ít CPU hơn)
TICK_INTERVAL_SCALE=2.0 cargo run --release
```

> **Lưu ý:** `TICK_INTERVAL_SCALE` chỉ điều chỉnh tốc độ gửi message thực tế (wallclock), không thay đổi khoảng cách di chuyển mỗi tick. Giảm scale → tàu gửi nhiều messages hơn / giây → dashboard refresh nhanh hơn.

---

### 4.2 Số Lượng Tàu

```bash
# 50 tàu — nhẹ, dùng khi máy yếu hoặc demo từng tàu
VESSEL_COUNT=50 cargo run --release

# 200 tàu — cân bằng
VESSEL_COUNT=200 cargo run --release

# 500 tàu — mặc định, giống thực tế (cần ~8 GB RAM)
VESSEL_COUNT=500 cargo run --release

# 1000 tàu — stress test (cần ≥16 GB RAM)
VESSEL_COUNT=1000 cargo run --release
```

---

### 4.3 Seed Demo Nhanh (Dashboard Không Rỗng)

```bash
# Seed nhẹ 1 giờ gần nhất — xong trong ~5 giây
python scripts/seed_history.py --vessels 100 --tick-secs 60

# Seed đậm — 6 giờ lịch sử, 500 tàu
python scripts/seed_history.py --vessels 500 --tick-secs 30

# Seed từ một thời điểm cụ thể
python scripts/seed_history.py --vessels 500 --tick-secs 30 --from "2026-06-07T00:00:00"

# Seed vào DB khác (để test song song)
python scripts/seed_history.py --db data/db/ocean_guard_test.db
```

---

### 4.4 Deterministic Run (Replay Được)

```bash
# SIM_SEED cố định → mỗi lần run sinh cùng một fleet
SIM_SEED=42 VESSEL_COUNT=500 cargo run --release

# Kết hợp với tick nhanh → demo nhanh nhưng deterministic
SIM_SEED=42 VESSEL_COUNT=500 TICK_INTERVAL_SCALE=0.1 cargo run --release
```

---

### 4.5 Thay Đổi Tọa Độ Violator V1

Mở [`sim-rust/src/config.rs`](sim-rust/src/config.rs) và chỉnh:

```rust
// Điểm về nhà của V1
pub const VIOLATOR_HOME: (f64, f64) = (20.2799, 108.2417);

// Mục tiêu đánh bắt của V1 (phải nằm trong vùng cấm restricted_zones_h3.json)
pub const VIOLATOR_GROUND: (f64, f64) = (20.55, 109.15);
```

Sau đó rebuild:
```bash
cd sim-rust && cargo build --release
```

---

### 4.6 Chỉ Chạy Violator (Không Random Fleet)

```bash
# 0 tàu thường + 3 violator = rất nhẹ, dễ quan sát
VESSEL_COUNT=0 cargo run --release
```

---

### 4.7 Reset Nhanh Không Xóa File

```bash
python scripts/reset_db.py
```

Hoặc với reseed ngay sau:
```bash
python scripts/reset_db.py && python scripts/seed_history.py --vessels 500 --tick-secs 30
```

---

## 5. Chạy Từng Kịch Bản (Scenario Mode)

### Các kịch bản có sẵn (`sim-rust/scenarios/`)

| # | File | Mô tả | Expected result |
|---|------|-------|-----------------|
| 1 | `restricted_fishing.json` | V1 đi vào vùng cấm, đánh bắt theo vòng tròn | `is_violation=true`, risk=`critical` |
| 2 | `approach_restricted_then_enter.json` | Tàu tiếp cận từng bước, vào vùng cấm | vi phạm khi vào, `warning→critical` |
| 3 | `near_restricted_turn_away.json` | Tàu gần vùng cấm rồi quay đầu | **không** vi phạm, risk≤`watch` |
| 4 | `position_jump.json` | Tàu nhảy 10° trong 1 tick (tắt AIS) | `position_quality=unreliable` |
| 5 | `legal_trawler_zigzag.json` | Tàu lưới kéo đi zigzag hợp pháp | không vi phạm dù `suspected_fishing` |
| 6 | `legal_purse_seine_circle.json` | Tàu vây đi vòng tròn hợp pháp | không vi phạm |
| 7 | `slow_transit_not_fishing.json` | Tàu transit chậm, false-positive rate ≤10% | false positive rate thấp |
| 8 | `anchored_not_fishing.json` | Tàu neo đậu hợp pháp | không vi phạm |

---

### 5.1 Chạy Tất Cả 8 Kịch Bản (Thesis Evaluation)

```bash
# Terminal 1 — đảm bảo processor đang chạy
cd processor-py && python run_ingest.py

# Terminal 2 — chạy toàn bộ 8 kịch bản
# tick-scale 0.01 → mỗi kịch bản ~2-3 phút, tổng ~20 phút
python scripts/run_all_scenarios.py --tick-scale 0.01
```

Sau khi xong, chạy evaluator:
```bash
python scripts/evaluate_detector_scenarios.py \
    --db data/db/ocean_guard.db \
    --truth logs/ground-truth/ground_truth.jsonl
```

**Kết quả cần thấy (citable trong thesis):**
```
Ground truth records : 2367
Matched (±45 s)      : 2367 / 2367  (100.0%)
Overall: 8/8 PASS
```

---

### 5.2 Chạy Từng Kịch Bản Riêng Lẻ

```bash
# Terminal 1 — processor chạy trước
cd processor-py && python run_ingest.py

# Terminal 2 — một kịch bản cụ thể
cd sim-rust
SIM_MODE=scenario SCENARIO_FILE=scenarios/restricted_fishing.json cargo run --release
```

Thay `restricted_fishing.json` bằng bất kỳ file nào trong `sim-rust/scenarios/`.

**Xem kết quả trong DuckDB:**
```python
import duckdb
c = duckdb.connect("data/db/ocean_guard.db", read_only=True)
print(c.execute("""
    SELECT mmsi, timestamp, lat, lon, nav_status,
           activity_state, risk_level, is_violation, position_quality
    FROM raw_vms
    ORDER BY timestamp DESC
    LIMIT 20
""").df().to_string())
c.close()
```

---

### 5.3 Kịch Bản Tốc Độ Cao (Demo Nhanh)

```bash
# tick-scale 0.05 → 1 kịch bản xong trong ~30 giây
cd sim-rust
SIM_MODE=scenario SCENARIO_FILE=scenarios/restricted_fishing.json \
  TICK_INTERVAL_SCALE=0.05 cargo run --release
```

---

## 6. Viết & Sửa Kịch Bản JSON

### Cấu trúc file kịch bản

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

### Các loại segment

#### `transit` — Di chuyển thẳng từ A đến B

```json
{
  "type": "transit",
  "from": [lat, lon],
  "to": [lat, lon],
  "duration_min": 30,
  "speed_kn": 10.0,
  "nav_status": 0,
  "truth_activity": "transit",
  "truth_violation": false,
  "truth_anomaly": "none"
}
```

#### `circle` — Di chuyển vòng tròn (mô phỏng đánh bắt)

```json
{
  "type": "circle",
  "center": [lat, lon],
  "radius_nm": 2.0,
  "duration_min": 30,
  "speed_kn": 3.0,
  "nav_status": 7,
  "truth_activity": "fishing",
  "truth_violation": true,
  "truth_anomaly": "none"
}
```

> `nav_status: 7` = "Engaged in Fishing" theo AIS standard → trigger `is_fishing=true`.

#### `jump` — Nhảy vị trí đột ngột (mô phỏng tắt AIS)

```json
{
  "type": "jump",
  "from": [lat_truoc, lon_truoc],
  "to": [lat_sau, lon_sau],
  "nav_status": 0,
  "truth_activity": "transit",
  "truth_violation": false,
  "truth_anomaly": "jump"
}
```

> Processor tính `implied_speed` > 45 kn → đánh dấu `position_quality=unreliable`.

#### `gap` — Tàu im lặng (không gửi AIS)

```json
{
  "type": "gap",
  "position": [lat, lon],
  "duration_min": 30,
  "truth_activity": "transit",
  "truth_violation": false,
  "truth_anomaly": "gap"
}
```

---

### Ví dụ: Tạo kịch bản tùy chỉnh mới

Tạo file `sim-rust/scenarios/my_custom.json`:

```json
{
  "name": "my_custom",
  "start_time": "2026-06-07T08:00:00Z",
  "tick_seconds": 30,
  "vessels": [
    {
      "mmsi": 574999099,
      "class": "B",
      "ship_type": "fishing",
      "vessel_name": "TAU THU NGHIEM",
      "call_sign": "XVTEST01",
      "segments": [
        {
          "type": "transit",
          "from": [20.0, 108.0],
          "to": [20.5, 109.0],
          "duration_min": 30,
          "speed_kn": 10.0,
          "nav_status": 0,
          "truth_activity": "transit",
          "truth_violation": false,
          "truth_anomaly": "none"
        },
        {
          "type": "circle",
          "center": [20.55, 109.15],
          "radius_nm": 1.5,
          "duration_min": 45,
          "speed_kn": 2.5,
          "nav_status": 7,
          "truth_activity": "fishing",
          "truth_violation": true,
          "truth_anomaly": "none"
        },
        {
          "type": "transit",
          "from": [20.5, 109.0],
          "to": [20.0, 108.0],
          "duration_min": 30,
          "speed_kn": 10.0,
          "nav_status": 0,
          "truth_activity": "transit",
          "truth_violation": false,
          "truth_anomaly": "none"
        }
      ]
    }
  ]
}
```

Chạy:
```bash
cd sim-rust
SIM_MODE=scenario SCENARIO_FILE=scenarios/my_custom.json TICK_INTERVAL_SCALE=0.05 cargo run --release
```

> **Lưu ý về vùng cấm:** Để `truth_violation: true` có hiệu quả, tọa độ `circle.center` phải nằm trong một trong các H3 cell được đánh dấu restricted trong `data/seeds/restricted_zones_h3.json`. Vùng cấm Vịnh Bắc Bộ nằm khoảng `lat 20.0–21.1°N, lon 108.7–109.45°E`.

---

### Tọa Độ Tham Khảo Cho Kịch Bản

| Khu vực | Lat | Lon | Ghi chú |
|---------|-----|-----|---------|
| Vùng cấm Vịnh Bắc Bộ (giữa) | 20.55 | 109.15 | `is_violation` sẽ = true |
| Biên vùng cấm (gần) | 20.70 | 109.40 | Tiệm cận nhưng chưa vi phạm |
| Ngoài EEZ Việt Nam | 20.50 | 115.30 | `is_outside_zone` = true |
| Ngư trường Con Dao | 8.80 | 107.00 | Trong EEZ, hợp pháp |
| Ngư trường Bình Thuận | 10.50 | 108.80 | Trong EEZ, hợp pháp |
| Ngư trường Khánh Hòa | 12.50 | 109.50 | Trong EEZ, hợp pháp |
| Cảng Vũng Tàu (offshore) | 10.25 | 107.24 | Vùng neo đậu |
| Cảng Đà Nẵng (offshore) | 16.12 | 108.38 | Vùng neo đậu |

---

## 7. Kịch Bản Thuyết Trình Cho Hội Đồng

### Màn 1 — Giới thiệu hệ thống (2 phút)

**Chuẩn bị trước khi lên thuyết trình:**
```bash
# 1. Reset và seed sẵn
Remove-Item data\db\ocean_guard.db -ErrorAction SilentlyContinue
cd processor-py && python run_ingest.py   # Terminal 1 — để chạy ngầm

python scripts/seed_history.py --vessels 500 --tick-secs 30

# 2. Chạy simulator ở tốc độ bình thường
cd sim-rust && TICK_INTERVAL_SCALE=0.3 cargo run --release   # Terminal 2

# 3. Mở dashboard sẵn
cd dashboard && streamlit run main.py     # Terminal 3
```

**Điểm trình bày trên dashboard:**
1. Mở tab **"Bản đồ Live"** → chỉ 500 chấm tàu đang di chuyển
2. Phóng to Vịnh Bắc Bộ → thấy vùng cấm màu đỏ
3. Click vào chấm đỏ (V1 MMSI 574000099) → xem trail + chi tiết vi phạm
4. Chỉ panel **"Vi phạm IUU"** bên trái → thấy alert real-time

---

### Màn 2 — Demo Kịch Bản Vi Phạm (3 phút)

**Mục tiêu:** Cho hội đồng thấy quá trình tàu đi vào vùng cấm theo thời gian thực.

```bash
# Dừng random simulator (Ctrl+C ở Terminal 2)
# Chạy kịch bản approach_restricted_then_enter với tốc độ fast
cd sim-rust
SIM_MODE=scenario \
  SCENARIO_FILE=scenarios/approach_restricted_then_enter.json \
  TICK_INTERVAL_SCALE=0.05 \
  cargo run --release
```

**Quan sát trên dashboard (refresh mỗi 30 giây):**
- Tàu MMSI 574100007 xuất hiện trên bản đồ
- Risk chuyển từ `normal` → `watch` → `warning` → `critical` khi tàu vào vùng cấm
- Alert panel: "Vừa phát hiện" cập nhật khi tàu vi phạm

---

### Màn 3 — Demo Phát Hiện Tắt AIS (2 phút)

```bash
cd sim-rust
SIM_MODE=scenario \
  SCENARIO_FILE=scenarios/position_jump.json \
  TICK_INTERVAL_SCALE=0.05 \
  cargo run --release
```

**Quan sát:** Tàu MMSI 574100008 nhảy từ ~10.8°N, 109.1°E → 20.5°N, 115.3°E trong 1 tick → dashboard đánh dấu `position_quality=unreliable` (màu xám/cam trên trail).

---

### Màn 4 — Kết quả đánh giá (1 phút — chỉ show output)

```bash
# Chạy evaluator nhanh (nếu đã có ground truth)
python scripts/evaluate_detector_scenarios.py \
    --db data/db/ocean_guard.db \
    --truth logs/ground-truth/ground_truth.jsonl
```

Chỉ màn hình terminal — không cần mở dashboard.

---

### Gợi ý thứ tự demo 8 phút

```
0:00 – 1:30   Kiến trúc + start order (slide/whiteboard)
1:30 – 3:30   Dashboard live: map, violation panel, vessel detail
3:30 – 5:00   Scenario restricted_fishing: realtime alert
5:00 – 6:30   Scenario position_jump: AIS spoof detection
6:30 – 7:30   Evaluator output: 8/8 PASS, 100% match rate
7:30 – 8:00   Q&A mở đầu
```

---

## 8. Xử Lý Sự Cố Nhanh

### Port 5000 bận

```powershell
# Windows: tìm PID dùng port 5000
netstat -ano | findstr :5000
# Kill theo PID (thay 12345 bằng PID thực)
taskkill /PID 12345 /F
```

### DuckDB lock (chỉ 1 writer được phép)

```
IOException: Could not set lock on file "data/db/ocean_guard.db"
```

```powershell
# Đóng tất cả Python có thể đang giữ DB
tasklist | findstr python
# Kill tất cả
taskkill /IM python.exe /F
# Khởi động lại theo thứ tự đúng
```

### Dashboard trống sau seed

```bash
# Xác nhận có rows
python -c "
import duckdb
c=duckdb.connect('data/db/ocean_guard.db',read_only=True)
print(c.execute('SELECT COUNT(*) FROM raw_vms').fetchone())
c.close()
"
# → (360000,)  hoặc lớn hơn = OK

# Refresh browser F5 hoặc mở lại http://localhost:8501
```

### Simulator kết nối nhưng processor không log

```
Thứ tự sai — simulator kết nối trước khi processor mở port.
```

→ Dừng simulator → đảm bảo thấy `[INFO] TCP server listening on 0.0.0.0:5000` ở processor → chạy lại simulator.

### `cargo run` chậm lần đầu

```bash
# Build release một lần trước
cd sim-rust && cargo build --release
# Chạy binary trực tiếp cho nhanh
VESSEL_COUNT=500 ./target/release/sim-rust
```

### Scenario không sinh ground truth

```bash
# Kiểm tra thư mục logs/
ls logs/ground-truth/

# Tạo thư mục nếu thiếu
mkdir -p logs/ground-truth

# Chạy lại với SIM_MODE=scenario đúng
SIM_MODE=scenario cargo run --release
```

---

## Phụ lục: Tất Cả Biến Môi Trường

| Biến | Mặc định | Mô tả |
|------|----------|-------|
| `VESSEL_COUNT` | `500` | Số tàu random (không tính 3 violator) |
| `SIM_SEED` | random | Seed ngẫu nhiên cho fleet — set cố định để replay |
| `TICK_INTERVAL_SCALE` | `1.0` | Hệ số tốc độ; 0.05 = nhanh 20×, 2.0 = chậm 2× |
| `SERVER_ADDR` | `127.0.0.1:5000` | Địa chỉ processor TCP |
| `SIM_MODE` | `random` | `random` hoặc `scenario` |
| `SCENARIO_FILE` | — | Đường dẫn file JSON (chỉ dùng khi `SIM_MODE=scenario`) |
| `START_AT_SEA_RATIO` | `0.7` | Tỉ lệ tàu bắt đầu ngoài biển (0.0–1.0) |
| `INITIAL_SPREAD_DEG` | `0.5` | Jitter ban đầu quanh ngư trường (độ) |

---

## Phụ lục: Lệnh Nhanh Cho Demo

```bash
# === RESET HOÀN TOÀN ===
Remove-Item data\db\ocean_guard.db -ErrorAction SilentlyContinue

# === KHỞI ĐỘNG ĐẦY ĐỦ ===
# T1
cd processor-py && python run_ingest.py
# T2 (sau khi T1 ready)
python scripts/seed_history.py --vessels 500 --tick-secs 30
cd sim-rust && TICK_INTERVAL_SCALE=0.2 cargo run --release
# T3
cd dashboard && streamlit run main.py

# === CHỈ VIOLATOR (demo nhẹ) ===
VESSEL_COUNT=0 TICK_INTERVAL_SCALE=0.1 cargo run --release

# === MỘT KỊCH BẢN NHANH ===
SIM_MODE=scenario SCENARIO_FILE=scenarios/restricted_fishing.json TICK_INTERVAL_SCALE=0.05 cargo run --release

# === ĐÁNH GIÁ DETECTOR ===
python scripts/run_all_scenarios.py --tick-scale 0.01
python scripts/evaluate_detector_scenarios.py \
    --db data/db/ocean_guard.db \
    --truth logs/ground-truth/ground_truth.jsonl

# === KIỂM TRA NHANH DB ===
python -c "
import duckdb; c=duckdb.connect('data/db/ocean_guard.db',read_only=True)
print(c.execute('SELECT COUNT(*), SUM(is_violation::INT), SUM(is_outside_zone::INT) FROM raw_vms').fetchone())
c.close()"
```
