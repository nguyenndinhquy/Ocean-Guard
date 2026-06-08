# Processor Analytics Plan — `processor-py`

> Purpose: Mô tả chức năng hiện tại của `processor-py` và kế hoạch/nội dung triển khai phân tích hành vi, rủi ro vùng biển, vị trí tin cậy.
> Use when: Cần hiểu hoặc tiếp tục phát triển phần xử lý realtime phía Python.

Status: v1 implemented.

## Current Processor Behavior

`processor-py` là module ingest/transform/load realtime cho Ocean Guard.

| Stage | Behavior |
|---|---|
| TCP ingest | `ingestor.py` mở TCP `0.0.0.0:5000`, nhận NDJSON từ simulator, gom batch theo `BATCH_SIZE` hoặc `BATCH_TIMEOUT_SECS`. |
| Transform | `transformer.py` giữ position reports `msg_type` 1/18, validate lat/lon/speed/timestamp, tính `h3_index`, flag vùng cấm/ngoài vùng, gán `trip_id`. |
| Static/runtime events | Type 5/24 được merge vào `vessel_static`; Type 99 được append vào `zone_events`. |
| Storage | `storage.py` tạo/migrate DuckDB và ghi batch vào `raw_vms`. |

Output chính là DuckDB:

```text
data/db/ocean_guard.db
```

## Analytics Goals

### 1. Bộ nhận diện hành vi khai thác

Mục tiêu là suy luận hành vi từ lịch sử vị trí 15 phút gần nhất, không khẳng định pháp lý rằng tàu chắc chắn đang khai thác.

UI nên hiển thị ít trạng thái:

```text
Đang di chuyển
Nghi khai thác
Dừng/neo
Không rõ
```

Backend lưu thêm score/reason để giải thích:

```text
activity_state
activity_label_vi
fishing_score
activity_confidence
activity_reason
```

Heuristic v1:

- Tốc độ thấp/vừa, đổi hướng nhiều, đi vòng/zigzag, lặp lại trong cụm H3 -> `Nghi khai thác`.
- Tốc độ cao hơn, hướng ổn định -> `Đang di chuyển`.
- Tốc độ rất thấp và gần như không dịch chuyển -> `Dừng/neo`.
- Thiếu dữ liệu hoặc mẫu chưa rõ -> `Không rõ`.

### 2. Bộ cảnh báo vùng biển bằng H3

Mục tiêu là cảnh báo sớm cho giám sát vi phạm vùng biển, không chỉ báo khi đã vào vùng cấm.

Processor giữ logic cũ:

```text
h3_index
is_violation
is_outside_zone
```

V1 thêm:

```text
zone_status
zone_status_label_vi
risk_level
risk_label_vi
risk_reason
```

Risk UI:

```text
Bình thường
Theo dõi
Cảnh báo
Khẩn cấp
```

Rule v1:

- Đã vào vùng cấm -> `Khẩn cấp`.
- Ngoài vùng giám sát -> `Cảnh báo`.
- Gần vùng cấm hoặc dự đoán tiến gần -> `Theo dõi`.
- Dự đoán đi vào vùng cấm trong 15 phút -> `Cảnh báo`.
- Nghi khai thác gần/trong vùng cấm -> `Cảnh báo` hoặc `Khẩn cấp`.

H3 resolution đã migrate lên `9` (~350 m/hex). Detection và seed files đều ở res-9. Dashboard map display coarsen về res-7 chỉ để render WebSocket hiệu quả.

### 3. Bộ ước lượng vị trí tin cậy nhất

Mục tiêu là lọc nhiễu, phát hiện AIS đáng ngờ, và trả vị trí tốt nhất có thể từ dữ liệu hiện có.

Giới hạn quan trọng:

- Chỉ với AIS, hệ thống không thể biết chắc vị trí thật nếu tàu spoofing hoàn toàn.
- Có thể phát hiện vị trí phi lý, giảm confidence, và dự đoán từ điểm trước.
- Muốn xác minh vị trí thật cần sensor ngoài như radar, satellite/SAR, camera bờ, hoặc VMS chính thức.

Backend lưu:

```text
estimated_lat
estimated_lon
location_confidence
location_method
position_quality
position_quality_label_vi
location_warning
```

Quality UI:

```text
Tốt
Đáng ngờ
Không tin cậy
```

## Implementation Shape

Các module mới:

| Module | Main function | Role |
|---|---|---|
| `processor-py/behavior.py` | `analyze_fishing_behavior(history)` | Suy luận activity state trong window 15 phút. |
| `processor-py/location.py` | `estimate_trusted_location(current, history)` | Đánh giá vị trí AIS, lọc điểm nhảy phi lý, trả vị trí ước lượng. |

`VmsTransformer` giữ lịch sử ngắn hạn theo `mmsi` trong memory:

```text
self._position_history[mmsi] -> recent position rows
```

Pipeline mới:

```text
validate position
-> compute h3_index
-> check violation/outside zone
-> assign trip_id
-> analyze behavior
-> estimate trusted location
-> analyze spatial risk
-> write raw_vms
```

`DuckDBWriter` migrate bảng `raw_vms` để thêm các cột analytics mới và chỉ insert các cột có trong schema.

## Test Coverage

V1 có test cho:

- Tàu đi vòng/tốc độ thấp -> `suspected_fishing`.
- Tàu dừng/neo -> `stopped`.
- Thiếu dữ liệu -> `unknown`.
- AIS nhảy vị trí phi lý -> `unreliable`.
- Điểm bình thường -> `smoothed/good`.
- Transformer tạo đủ cột analytics.
- Storage schema có các cột analytics.

Chạy:

```powershell
python -m unittest processor-py/test_analytics.py
```

## Notes For Future Work

- Nếu dashboard cần hiển thị các field mới, mở rộng `dashboard/queries.py` để select optional columns từ `raw_vms`.
- Nếu cần phát hiện spoofing mạnh hơn, cần thêm nguồn xác minh ngoài AIS.
- Nếu dữ liệu vùng cấm cần biên chính xác hơn, cân nhắc H3 res 8 nhưng phải đánh giá lại kích thước seed và tốc độ lookup.
