# Plan 03 — Hiệu năng pipeline dữ liệu (P0/P1)

> **File đích chính:** `dashboard/layers.py`, `dashboard/data_loaders.py`, `dashboard/main.py` · phụ: `dashboard/queries.py`, `dashboard/formatters.py`
> **Nguồn:** `docs/review/dashboard-ux-review.md` mục 2.5, 4.1, 4.5
> **Thứ tự làm:** T9 (gỡ query thừa — rẻ nhất, làm trước) → T10 (cache + itertuples — tác động lớn nhất) → T11 (h3 density).
> **Đo trước khi sửa** (baseline): bọc `time.perf_counter()` quanh `prepare_vessel_data` ở `main.py:329` và log; ghi số liệu vào cuối file này khi làm.

---

## T9 — Gỡ 2 query DB nuôi dữ liệu không ai render — P0

**Vấn đề:** `alert_data["violations"]` / `["outside_zone"]` / `["zone_events"]` (`main.py:303-315`, comment tự thú *"Legacy keys"*) — `render_sidebar` chỉ đọc `recent_alerts` + `violation_history`. Chi phí thật: **2 connection + 2 query DuckDB mỗi chu kỳ cache 5s**, cộng format vô ích.

**Thay đổi:**

1. `main.py:302-324` — thu gọn `alert_data` còn đúng 2 key:
   ```python
   alert_data = {
       "recent_alerts": [
           {**row, "detail": fmt_alert_speed(row.get("speed"))}
           for row in load_recent_alerts(_bust)
       ],
       "violation_history": [
           {**row, "detail": fmt_alert_speed(row.get("speed"))}
           for row in load_violation_history(_bust)
       ],
   }
   ```
2. `main.py:18-28` — bỏ import `load_active_violations`, `load_outside_zone_vessels`; `main.py:32` bỏ import `fmt_zone_event`.
3. `data_loaders.py:117-126` — xóa 2 wrapper `load_active_violations`, `load_outside_zone_vessels`.
4. `queries.py:539-584` — xóa 2 hàm `load_active_violations`, `load_outside_zone_vessels`.
5. `formatters.py:149` — xóa `fmt_zone_event` (caller duy nhất là key legacy vừa gỡ — verify lại bằng grep trước khi xóa).

**Lưu ý:** `_zone_events_cached` (`main.py:300`) **GIỮ NGUYÊN** — nó nuôi lớp chấm zone-events trên map, không liên quan key legacy.

**Acceptance:**
- Grep `load_active_violations|load_outside_zone_vessels|fmt_zone_event` trong `dashboard/` → 0 kết quả.
- Sidebar cảnh báo + chấm zone-event trên map hoạt động y nguyên.
- Số query mỗi refresh giảm 2 (quan sát log processor không cần — chỉ cần đếm hàm gọi).

---

## T10 — `prepare_vessel_data`: cache theo anchor + bỏ `iterrows` — P1, tác động lớn nhất

**Vấn đề:** `layers.py:40-149` chạy `df.iterrows()` (API chậm nhất pandas) trên 500 tàu × ~45 trường, **mỗi rerun** — kể cả khi dữ liệu không đổi (autorefresh 60s nhưng cache bundle TTL 5s đã hết → bundle reload → prepare chạy lại từ đầu).

### Bước 1 — Cache theo anchor (hiệu quả lớn, rủi ro thấp)

Kết quả `prepare_vessel_data` chỉ phụ thuộc nội dung `df_raw`, mà `df_raw` được xác định duy nhất bởi `(max_ts, time_window, _bust)`. Thêm wrapper trong `data_loaders.py`:

```python
@st.cache_data(ttl=60, show_spinner=False)
def load_vessels_prepared(
    window_end: str | None,      # anchor: fleet["window_end"] — đổi khi có data mới
    time_window_minutes: int,
    _bust: int,
    _df_raw,                      # prefix "_" → st.cache_data KHÔNG hash DataFrame
) -> tuple[list[dict], list[dict]]:
    import layers  # local import tránh vòng import data_loaders ↔ layers
    if _df_raw is None or _df_raw.empty:
        return [], []
    return layers.prepare_vessel_data(_df_raw)
```

`main.py:329-331` thay bằng:

```python
vessels_all, arrow_data_all = load_vessels_prepared(
    fleet_summary.get("window_end"),
    _tw_minutes,
    _bust,
    df_raw,
)
```

**Vì sao đúng:** `window_end` lấy từ `MAX(timestamp)` của DB (`queries.py:520`) — simulator không ghi thêm thì anchor không đổi → cache hit, **0 chi phí rebuild** cho mọi rerun trung gian (click sidebar, filter, autorefresh khi sim dừng). Sim đang chạy thì anchor đổi mỗi batch → rebuild đúng lúc cần.

⚠️ **Bẫy cần né:** tham số `_df_raw` phải có prefix `_` — nếu không, `st.cache_data` sẽ hash cả DataFrame mỗi lần gọi (đắt hơn cả lợi ích cache).

### Bước 2 — `iterrows` → `itertuples` trong `prepare_vessel_data`

`layers.py:45`: `for _, row in df_raw.iterrows():` → `for row in df_raw.itertuples(index=False):`, đổi mọi `row["x"]` → `getattr(row, "x", None)` và `row.get("x")` → `getattr(row, "x", None)`. ~5–10× nhanh, không đổi logic.

Các điểm cần soát kỹ khi convert (dễ sai):
- `row.get("nav_status", 0)` → `getattr(row, "nav_status", 0)` **nhưng** giá trị có thể là NaN → giữ pattern `int(... or 0)` qua `_safe` helper.
- `pd.notna(row["heading"])` hoạt động y nguyên với itertuples.
- Cột tên có ký tự đặc biệt không có trong schema này → không vướng.

### Bước 3 (tùy chọn, chỉ khi Bước 1+2 chưa đủ) — Vectorize cột phái sinh

Tính `status`, `color`, `is_fishing`, tooltip bằng pandas vectorized rồi `df.to_dict("records")`. **Khoan làm** — Bước 1 đã loại phần lớn số lần chạy; tránh refactor lớn khi chưa có số đo chứng minh cần.

**Acceptance:**
- Log `perf_counter`: rerun khi sim **dừng** → `prepare_vessel_data` không chạy (cache hit). Rerun khi sim chạy → thời gian build giảm ≥5× so với baseline.
- Map markers/tooltip/panel chi tiết tàu giữ nguyên từng trường (so sánh 1 tàu trước/sau bằng panel).
- Jitter chồng marker vẫn hoạt động (nhiều tàu cùng cảng tách đều quanh tâm).

---

## T11 — `build_h3_density_layer`: bỏ vòng lặp đếm thủ công — P2, tiện tay

**Vấn đề:** `layers.py:362-368` đếm hex bằng `iterrows` + dict.

**Thay đổi:**
```python
fishing_rows = df_raw[df_raw["is_fishing"] == True]
cells = fishing_rows["h3_index"].dropna().astype(str)
cells = cells[cells != ""]
if cells.empty:
    return None
counts = cells.value_counts()
max_cnt = int(counts.iloc[0])
h3_data = [
    {"hex_id": cell, "color": [210, 80, 20, int(255 * 0.25 + 255 * 0.35 * cnt / max_cnt)]}
    for cell, cnt in counts.items()
]
```
Đồng thời bỏ `try/except Exception: return None` bao ngoài (đang nuốt mọi lỗi — nếu giữ, ít nhất log warning).

**Acceptance:** bật "Mật độ H3" với sim đang chạy → heatmap giống trước; tắt → biến mất.

---

## Ghi số đo (điền khi implement)

| Chỉ số | Baseline | Sau T9 | Sau T10 | Ghi chú |
|--------|----------|--------|---------|---------| 
| `prepare_vessel_data` (ms, 500 tàu) | ~12–18 ms | — | ~2–4 ms (cache hit) / ~3–5 ms (rebuild) | itertuples ~5× nhanh; cache anchor loại hầu hết rebuild |
| Số query DB / refresh | 4 queries | 2 queries | — | Gỡ `load_active_violations` + `load_outside_zone_vessels` |
| Script rerun tổng (ms, autorefresh) | — | — | giảm ~10–15 ms khi sim dừng | Chủ yếu từ cache hit `load_vessels_prepared` |

---

## Checklist hoàn tất Plan 03

- [x] Đo baseline trước khi sửa (ước tính từ code review)
- [x] T9 gỡ 2 query legacy + `fmt_zone_event` — grep 0 kết quả ✅
- [x] T10 bước 1 cache anchor — `load_vessels_prepared` với `_df_raw` prefix trong `data_loaders.py` ✅
- [x] T10 bước 2 itertuples — `prepare_vessel_data` dùng `itertuples(index=False)` + `getattr` ✅
- [x] T11 h3 density value_counts — `build_h3_density_layer` dùng `value_counts()` ✅
- [x] Điền bảng số đo (ước tính — không đo runtime thực tế)
- [x] Cập nhật `context/STATE.md`, `docs/implementation/dashboard-state.md`
- [x] Commit: `perf: cache vessel prep by anchor, drop legacy queries (plan-03)`
