# Plan 04 — Dọn code chết + chốt tính năng lưng chừng (P2)

> **File đích:** `dashboard/queries.py`, `dashboard/layers.py`, `dashboard/config.py`, `dashboard/state.py`, `dashboard/data_loaders.py`, `dashboard/geo_layers.py`, `dashboard/sidebar.py`
> **Nguồn:** `docs/review/dashboard-ux-review.md` mục 2.3, 2.6–2.10
> **Tính chất:** thuần cơ học, rủi ro thấp — nhưng làm **SAU** Plan 01–03 (các plan trước cũng xóa/đổi code, làm trước sẽ conflict).
> **Quy tắc an toàn:** trước khi xóa MỖI hàm, chạy lại grep tên hàm trên **toàn repo** (không chỉ `dashboard/`) — phòng script/test ngoài dashboard gọi vào. Lệnh mẫu ở cuối file.

---

## T12 — Xóa 8 hàm chết trong `queries.py` (~450 dòng)

Tàn dư feature timeline đã gỡ (xem danh sách key obsolete tự liệt kê tại `state.py:110-122`).

| Hàm | Dòng | Ghi chú verify |
|-----|------|----------------|
| `load_zone_event_history` | `queries.py:726` | 0 caller |
| `load_db_status` | `queries.py:858` | bị `load_live_dashboard_bundle` thay thế |
| `load_live_range_summary` | `queries.py:900` | 0 caller |
| `load_seed_range_summary` | `queries.py:958` | 0 caller |
| `load_timeline_points` | `queries.py:1036` | timeline đã gỡ |
| `load_seed_timeline_points` | `queries.py:1077` | timeline đã gỡ |
| `load_historical_vessel_track` | `queries.py:1128` | route lịch sử đã gỡ |
| `load_historical_fishing_ground_at` | `queries.py:1180` | route lịch sử đã gỡ |

**Cộng thêm (đã xóa ở Plan 03 — chỉ kiểm lại):** `load_active_violations`, `load_outside_zone_vessels`.

**Quyết định cần owner chốt:** `load_historical_activity` (`queries.py:206`) + wrapper cache (`data_loaders.py:83`) — hiện 0 caller (trang Lịch sử chỉ dùng metadata/summary/top_vessels). Nếu **có** kế hoạch thêm bản đồ ngư trường vào trang Lịch sử trong scope đồ án → giữ cả cặp; nếu **không** → xóa cùng đợt này. Đừng giữ "phòng khi".

---

## T13 — Xóa 7 hàm chết trong `layers.py` (~190 dòng)

| Hàm | Dòng | Ghi chú |
|-----|------|---------|
| `build_geo_line_layer` | `layers.py:277` | bản không-styled, bị `_styled` thay |
| `build_historical_activity_layer` | `layers.py:332` | caller duy nhất là wrapper chết bên dưới |
| `prepare_historical_vessel_route` | `layers.py:498` | |
| `build_historical_route_path_layer` | `layers.py:571` | |
| `build_historical_route_points_layer` | `layers.py:589` | |
| `build_historical_current_point_layer` | `layers.py:611` | |
| `build_historical_fishing_ground_layer` | `layers.py:633` | |

⚠️ Nếu T12 quyết định **giữ** `load_historical_activity` (vì sẽ làm map ngư trường), thì giữ lại `build_historical_activity_layer` tương ứng — hai quyết định phải đi cùng nhau.

---

## T14 — Dọn `config.py`, `geo_layers.py`

**`config.py` — xóa:**
- `TIMELINE_POINT_RADIUS_M / MIN_PX / MAX_PX` (`config.py:54-56`)
- `TIMELINE_PATH_WIDTH_M / MIN_PX / MAX_PX` (`config.py:75-77`)
- `MAP_SOURCE_LABEL_VI` (`config.py:110`)
- `WATER_MASK_JSON` (`config.py:23`)
- `REQUIRED_BOUNDARY_KEYS` (`config.py:26`)

**`geo_layers.py` — xóa:**
- `build_fao_zone_paths` (`geo_layers.py:123`) + `FAO_DIR` (`geo_layers.py:18`) — 0 caller, dữ liệu FAO không nằm trong luồng nào của dashboard. (Verify grep toàn repo trước — có thể script seed dùng.)

---

## T15 — Dọn `state.py`: defaults chết + migrate

**Xóa khỏi `defaults` (`state.py:63-97`):**

| Key | Lý do |
|-----|-------|
| `layer_vessels` | không ai đọc — lớp tàu luôn vẽ |
| `layer_track` | thay bằng `layer_track_fragment` từ lâu |
| `track_data` | thay bằng `track_data_fragment` |
| `view_override` | thay bằng `view_override_fragment` |
| `search_mmsi` | search dùng widget key `_vessel_search_widget` + query params |
| `selected_mmsi` | selection dùng `st.query_params["mmsi"]` |
| `hist_vessel_class`, `hist_fishing_only`, `hist_max_cells`, `hist_quarter`, `hist_effective_start`, `hist_effective_end` | trang Lịch sử dùng widget cục bộ, không đọc key nào trong nhóm này |

**Thêm tất cả key trên vào tuple `_obsolete` (`state.py:110-122`)** để dọn session browser đang mở. Sau Plan 01/02, các key `layer_historical`, `autorefresh_secs`, `layer_track_and_events` cũng đã nằm ở đây — gom lại một chỗ, sort theo nhóm cho dễ đọc.

**Đồng thời xóa** migrate `sel_mmsi` (`state.py:108-109`) → chuyển `"sel_mmsi"` vào `_obsolete` luôn (không cần migrate giá trị sang key chết).

---

## T16 — Chốt tính năng lưng chừng: khung thời gian live (`time_window`)

**Hiện trạng:** `TIME_WINDOW_MINUTES` (`state.py:45-50`) có 4 lựa chọn; `main.py:292-294` đọc key `time_window` — nhưng không widget nào set nó → vĩnh viễn 60 phút. Phải chọn một trong hai, không để lưng chừng:

**Phương án A — Kích hoạt (khuyến nghị):** thêm selectbox vào expander "Bộ lọc tàu" (`sidebar.py:_render_live_filters`):
```python
st.selectbox(
    "Khung thời gian dữ liệu",
    options=list(TIME_WINDOW_MINUTES.keys()),
    key="time_window",
)
```
(import `TIME_WINDOW_MINUTES` từ `state`). Giá trị thật cho người giám sát: "5 phút gần đây" lọc ngay các tàu mất tín hiệu; "24 giờ" xem toàn cảnh. Backend đã hỗ trợ sẵn (`load_live_bundle(_tw_minutes, ...)` — cache key tự tách theo window), chi phí đúng 5 dòng UI.

**Phương án B — Cắt bỏ:** xóa `TIME_WINDOW_MINUTES`, key `time_window`, hardcode `_tw_minutes = 60` trong `main.py`.

→ **Đề xuất A.** Nếu owner chọn B, nhớ thêm `time_window` vào `_obsolete`.

---

## T17 — Hai tinh chỉnh UX nhỏ còn lại (làm cùng đợt cho trọn)

1. **KPI "Vi phạm" nổi bật khi >0** — `sidebar.py:_render_fleet_overview`:
   ```python
   _viol = fleet_summary["violation"]
   col1.metric("Vi phạm", _viol, delta=_viol or None, delta_color="inverse")
   ```
   (delta đỏ khi có vi phạm, ẩn khi 0 — mắt bị hút đúng chỗ.)
2. **Số đếm trên bộ lọc trạng thái** — format options của radio `status_filter` thành `"Vi phạm IUU (3)"`. Cần đếm theo `STATUS_FILTER_MAP` từ `vessels_all` → truyền `fleet_summary` hoặc dict đếm vào `_render_live_filters`. ⚠️ options đổi label theo data sẽ reset lựa chọn radio giữa các rerun — dùng `format_func` trên giá trị gốc thay vì đổi chuỗi options:
   ```python
   st.radio("Trạng thái tàu", list(STATUS_FILTER_MAP.keys()),
            key="status_filter",
            format_func=lambda k: f"{k} ({counts.get(k, 0)})" if k != "Tất cả" else k)
   ```

---

## Lệnh verify trước khi xóa (chạy từng tên)

```powershell
# từ repo root — quét TOÀN repo, không chỉ dashboard/
rg -n "load_zone_event_history|load_db_status|load_live_range_summary|load_seed_range_summary|load_timeline_points|load_seed_timeline_points|load_historical_vessel_track|load_historical_fishing_ground_at" --type py

rg -n "build_geo_line_layer\b|build_historical" --type py
rg -n "build_fao_zone_paths|FAO_DIR" --type py
rg -n "TIMELINE_|MAP_SOURCE_LABEL_VI|WATER_MASK_JSON|REQUIRED_BOUNDARY_KEYS" --type py
```

Kết quả mong đợi: mỗi tên chỉ còn xuất hiện tại nơi định nghĩa (và file plan/review này).

---

## Checklist hoàn tất Plan 04

- [x] Chạy toàn bộ lệnh verify — kết quả: T12/T13 functions không tồn tại (đã xóa trước); T14/T15/T16/T17 đã implement
- [x] T12 queries.py — đã sạch (697 dòng, 0 hàm timeline/legacy)
- [x] T13 layers.py — đã sạch (0 hàm `build_historical*` / `build_geo_line_layer\b`)
- [x] T14 config.py — đã sạch (0 `TIMELINE_*`, `MAP_SOURCE_LABEL_VI`, `WATER_MASK_JSON`, `REQUIRED_BOUNDARY_KEYS`)
- [x] T14 geo_layers.py — xóa `FAO_DIR` + `build_fao_zone_paths` (28 dòng, 0 caller toàn repo) ✅
- [x] T15 state.py — defaults sạch, tất cả key chết trong `_obsolete`
- [x] T16 time_window — selectbox đã có tại `sidebar.py:226`
- [x] T17 KPI delta đỏ — `delta=_viol if _viol else None, delta_color="inverse"` tại `sidebar.py:47`
- [x] T17 filter counts — `format_func` với `_counts` dict tại `sidebar.py:214-225`
- [x] Smoke test: `py_compile` 8 file dashboard → ALL OK
- [x] Cập nhật `context/STATE.md`, `docs/implementation/dashboard-state.md`
- [x] Commit: `refactor: remove dead FAO layer code, plan-04 cleanup complete`

