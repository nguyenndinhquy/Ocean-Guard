# Processor Analytics Contracts For LLMs

> Purpose: Contract mô tả function, input/output, và giới hạn nghiệp vụ để LLMs hoặc module khác có thể tích hợp analytics từ `processor-py`.
> Use when: Cần gọi, sửa, hoặc gắn các analyzer vào dashboard/API/module khác.

## Shared Principles

- Các analyzer là rule-based, explainable, realtime-friendly.
- Output là tín hiệu hỗ trợ giám sát, không phải kết luận pháp lý tuyệt đối.
- UI dùng nhãn tiếng Việt; backend giữ enum tiếng Anh.
- Window hành vi mặc định là 15 phút theo event time.
- Nếu dữ liệu thiếu hoặc không tin cậy, function vẫn trả output nhưng giảm confidence và ghi warning/reason.

## Function: `analyze_fishing_behavior`

Location:

```text
processor-py/behavior.py
```

Signature:

```python
analyze_fishing_behavior(history: list[dict], window_minutes: int = 15) -> dict
```

Purpose:

Suy luận trạng thái hoạt động của một tàu dựa trên lịch sử vị trí gần nhất. Function này không khẳng định tàu chắc chắn đang khai thác; trạng thái nghiệp vụ nên hiển thị là `Nghi khai thác`.

Input fields:

| Field | Required | Notes |
|---|---|---|
| `timestamp` | yes | `datetime` hoặc ISO string. |
| `lat` | yes | Latitude WGS84. |
| `lon` | yes | Longitude WGS84. |
| `speed` | yes | Speed over ground, knots. |
| `course` | optional | Course over ground, degrees. |
| `h3_index` | optional | Dùng để phát hiện lặp lại trong cụm H3. |
| `nav_status` | optional | Có thể dùng ở caller; function v1 chủ yếu dùng movement pattern. |

Output:

| Field | Type | Meaning |
|---|---|---|
| `activity_state` | string | `moving`, `suspected_fishing`, `stopped`, `unknown`. |
| `activity_label_vi` | string | `Đang di chuyển`, `Nghi khai thác`, `Dừng/neo`, `Không rõ`. |
| `fishing_score` | float | `0.0..1.0`, điểm nghi khai thác. |
| `activity_confidence` | float | `0.0..1.0`, độ tin cậy của phân loại. |
| `activity_reason` | string | Lý do ngắn, dùng cho tooltip/log. |

Example input:

```python
[
    {"timestamp": "2026-05-31T10:00:00Z", "lat": 10.000, "lon": 106.000, "speed": 3.0, "course": 0, "h3_index": "8765..."},
    {"timestamp": "2026-05-31T10:05:00Z", "lat": 10.010, "lon": 106.000, "speed": 2.8, "course": 90, "h3_index": "8765..."},
    {"timestamp": "2026-05-31T10:10:00Z", "lat": 10.010, "lon": 106.010, "speed": 3.2, "course": 180, "h3_index": "8765..."},
]
```

Example output:

```python
{
    "activity_state": "suspected_fishing",
    "activity_label_vi": "Nghi khai thác",
    "fishing_score": 0.7,
    "activity_confidence": 0.71,
    "activity_reason": "tốc độ thấp/vừa + đổi hướng nhiều + đường đi vòng/zigzag",
}
```

Failure modes:

- Ít hơn 3 điểm hợp lệ trong window -> `unknown`.
- Timestamp/lat/lon không hợp lệ -> record bị bỏ khỏi window.
- Mẫu di chuyển mâu thuẫn -> `unknown` với confidence thấp.

## Function: `estimate_trusted_location`

Location:

```text
processor-py/location.py
```

Signature:

```python
estimate_trusted_location(current: dict, history: list[dict]) -> dict
```

Purpose:

Trả vị trí ước lượng tin cậy nhất từ AIS hiện có, đồng thời phát hiện điểm nhảy phi lý, mất tín hiệu dài, hoặc tốc độ đáng ngờ.

Important limitation:

Nếu AIS bị spoofing hoàn toàn, function không thể biết chắc tọa độ thật nếu không có sensor ngoài. Nó chỉ có thể đánh dấu `Đáng ngờ`/`Không tin cậy` và hạ confidence.

Input fields:

| Field | Required | Notes |
|---|---|---|
| `timestamp` | yes | `datetime` hoặc ISO string. |
| `lat` | yes | Current AIS latitude. |
| `lon` | yes | Current AIS longitude. |
| `speed` | recommended | Dùng để kiểm tra/dự đoán. |
| `course` | recommended | Dùng để dự đoán khi loại điểm outlier. |

Output:

| Field | Type | Meaning |
|---|---|---|
| `estimated_lat` | float/null | Latitude ước lượng. |
| `estimated_lon` | float/null | Longitude ước lượng. |
| `location_confidence` | float | `0.0..1.0`. |
| `location_method` | string | `raw`, `smoothed`, `predicted`, `rejected_outlier`. |
| `position_quality` | string | `good`, `suspicious`, `unreliable`. |
| `position_quality_label_vi` | string | `Tốt`, `Đáng ngờ`, `Không tin cậy`. |
| `location_warning` | string | Cảnh báo ngắn nếu có. |

Example output for AIS jump:

```python
{
    "estimated_lat": 10.01,
    "estimated_lon": 106.02,
    "location_confidence": 0.35,
    "location_method": "rejected_outlier",
    "position_quality": "unreliable",
    "position_quality_label_vi": "Không tin cậy",
    "location_warning": "AIS nhảy vị trí phi lý, dùng dự đoán từ điểm trước",
}
```

Failure modes:

- Lat/lon sai range -> `estimated_lat/lon = None`, `unreliable`.
- Khoảng cách giữa 2 điểm tạo tốc độ phi lý -> loại điểm hiện tại và dự đoán từ điểm trước nếu đủ dữ liệu.
- Mất tín hiệu dài -> giữ vị trí hiện tại nhưng giảm confidence và cảnh báo.

## Transformer Output Contract

Location:

```text
processor-py/transformer.py
```

Main entry:

```python
VmsTransformer.process(records: list[dict]) -> polars.DataFrame | None
```

Input:

NDJSON records từ simulator/ingestor. Position records phải có:

```text
msg_type in (1, 18)
mmsi
timestamp
lat
lon
speed
```

Existing output columns:

```text
mmsi
msg_type
timestamp
lat
lon
speed
course
heading
nav_status
h3_index
trip_id
is_violation
is_outside_zone
```

Analytics output columns:

```text
activity_state
activity_label_vi
fishing_score
activity_confidence
activity_reason
estimated_lat
estimated_lon
location_confidence
location_method
position_quality
position_quality_label_vi
location_warning
zone_status
zone_status_label_vi
risk_level
risk_label_vi
risk_reason
```

Risk enum contract:

| `risk_level` | `risk_label_vi` | Meaning |
|---|---|---|
| `normal` | `Bình thường` | Không có tín hiệu vùng biển đáng chú ý. |
| `watch` | `Theo dõi` | Gần vùng cấm hoặc đang tiến gần. |
| `warning` | `Cảnh báo` | Ngoài vùng giám sát, dự đoán vào vùng cấm, hoặc nghi khai thác gần vùng cấm. |
| `critical` | `Khẩn cấp` | Đã vào vùng cấm, đặc biệt nếu nghi khai thác. |

Zone enum contract:

| `zone_status` | `zone_status_label_vi` |
|---|---|
| `safe` | `Bình thường` |
| `near_restricted` | `Gần vùng cấm` |
| `restricted` | `Trong vùng cấm` |
| `outside_monitoring` | `Ngoài vùng giám sát` |

## Storage Contract

Location:

```text
processor-py/storage.py
```

Main entry:

```python
DuckDBWriter.write_batch(df: polars.DataFrame) -> None
```

Behavior:

- `raw_vms` is created automatically if missing.
- Old DBs are migrated with `ALTER TABLE ADD COLUMN IF NOT EXISTS`.
- `write_batch` inserts only columns shared by the DataFrame and table schema.
- Analytics columns are optional for callers, but are stored when present.

Integration note:

Other modules should prefer reading the analytics fields from `raw_vms` instead of recomputing them in the dashboard. Recompute only if they have a different history window or a newer external sensor source.
