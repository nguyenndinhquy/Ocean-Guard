# Ocean Guard — Parallel Task Board

> **Purpose:** Assign isolated tasks to Codex threads. Claude reads this when planning or reviewing.
> For overall project completion status, see `context/STATE.md`.
> Last updated: 2026-06-13 (codex/plan-01-sidebar-safe: safe sidebar cleanup + Claude handoff)

---

## How to Use (Codex)

1. Read this file -> find a task with status `[ ]` that fits your scope.
2. Mark it `[~]` and add your Thread ID.
3. Check **Allowed files** -- stay strictly within that scope.
4. Implement -> verify locally.
5. Fill in `docs/ai-handoff.md` with your thread summary.
6. Mark task `[x]` here when done.

> **Rule:** If your task requires touching a **Core file** (see ownership map below),
> stop. Add a note in `docs/ai-handoff.md` flagging it for Claude, and mark `[!]`.

---

## Active Threads

| Thread | Task | Allowed files | Do NOT touch | Status |
| ------ | ---- | ------------- | ------------ | ------ |
| codex/plan-01-sidebar-safe | Plan-01 Sidebar safe scope: one-column sidebar, lightweight history preview, connection footer | `dashboard/sidebar.py`, `dashboard/styles.css`, `docs/implementation/dashboard-state.md`, `context/TASK_BOARD.md`, `docs/ai-handoff.md` | `dashboard/main.py`, `dashboard/state.py`, `dashboard/queries.py`, core files | [x] |
| codex/ux-06-boundary-styles | UX-06 Boundary line styling + EEZ TextLayer | `dashboard/layers.py`, `dashboard/geo_layers.py` | `dashboard/main.py` hoặc bất kỳ file nào khác | [x] |
| codex/ux-07-sidebar-wave3 | UX-07 Sidebar Wave-3: Alert redesign + Historical page | `dashboard/sidebar.py`, `dashboard/styles.css`, `dashboard/pages/1_Lich_su_Ngu_truong.py` | `dashboard/main.py`, `dashboard/state.py`, bất kỳ file nào khác | [x] |

> **Max recommended parallel threads: 3-4.**
> Never assign two threads to the same file.

---

## Backlog — Dashboard UX Overhaul (2026-06-10)

> Tất cả 5 task dưới đây thuộc một batch: **Dashboard UX Overhaul** theo kế hoạch đã duyệt.
> Spec đầy đủ ở: `C:\Users\QUY\.claude\plans\p0-1-a-mode-selector-radiant-gadget.md`
> Thứ tự khởi động: UX-01 + UX-02 + UX-03 song song → UX-04 sau khi UX-01 xong → UX-05 do Claude làm sau cùng.

---

### [x] UX-01 — Cập nhật state + formatters + RULES

**Thread:** `codex/ux-01-state-formatters`  
**Allowed files:** `dashboard/state.py`, `dashboard/formatters.py`, `context/RULES.md`  
**Do NOT touch:** bất kỳ file nào khác  
**Depends on:** không có — đây là task đầu tiên, chạy độc lập  

#### `dashboard/state.py`

1. **Đổi `STATUS_FILTER_MAP`** thành 4 option rõ nghĩa (thay cho 3 option cũ):
```python
STATUS_FILTER_MAP: dict[str, list[str]] = {
    "Tất cả":          [],
    "Đang hoạt động":  ["Underway", "Fishing"],
    "Ngoài vùng EEZ":  ["Outside Zone"],
    "Vi phạm IUU":     ["IUU Suspect"],
}
```

2. **Trong `init_session_state()` defaults dict**, đổi:
   - `"hist_max_cells": 1000` → `"hist_max_cells": 8000`
   - `"hist_quarter": "Custom"` → `"hist_quarter": "Q4"`

3. **Xóa khỏi defaults dict** (remove 10 keys sau):
```
"map_source", "map_source_last", "map_source_data", "map_source_loaded",
"map_source_summary", "map_source_until_idx", "map_source_mmsi",
"map_source_ts_range", "map_source_date_range", "map_source_max_markers"
```

4. **Thêm 10 keys trên vào danh sách `_obsolete`** trong migration block (phần `for _obsolete in (...)`) để clean session state của browser cũ.

5. **Xóa constant `MAP_SOURCE_LIVE_LATEST`** (dòng `MAP_SOURCE_LIVE_LATEST = "Live latest"`). Constant này sẽ không còn được dùng sau khi main.py được refactor.

6. **Cập nhật migrate block** `_valid_filters`:
```python
_valid_filters = frozenset(STATUS_FILTER_MAP.keys())
```
Logic này đã đúng, chỉ cần đảm bảo giá trị default fallback vẫn là `"Tất cả"` khi filter cũ không hợp lệ. (Không thay đổi logic, chỉ đảm bảo không hardcode string.)

#### `dashboard/formatters.py`

1. **Xóa toàn bộ function `clear_map_source_cache()`** (khoảng lines 71–77). Function này xóa các session_state map_source keys — sẽ không còn tồn tại sau UX-01.

2. **Cập nhật import line 11**:
```python
# TRƯỚC:
from state import MAP_MIN_ZOOM, MAP_MAX_ZOOM, MAP_SOURCE_LIVE_LATEST
# SAU:
from state import MAP_MIN_ZOOM, MAP_MAX_ZOOM
```

#### `context/RULES.md`

Trong section **Dashboard Display Rules**, thực hiện 3 thay đổi:

1. Tìm dòng về status filter và thay:
   > Status filter has **exactly 3 options**: "Tất cả", "Đang hoạt động" (Underway+Fishing), "Cảnh báo" (IUU Suspect+Outside Zone).

   Thành:
   > Status filter has **exactly 4 options**: "Tất cả", "Đang hoạt động" (Underway+Fishing), "Ngoài vùng EEZ" (Outside Zone), "Vi phạm IUU" (IUU Suspect). Do not add/remove options without updating `STATUS_FILTER_MAP` in `state.py`.

2. **Xóa dòng**:
   > Map source selector lives in the "Lịch sử & Ngư trường" sidebar tab, not the Live tab.

3. Tìm dòng về map layer labels và thay:
   > Map layer labels: "Vị trí tàu", "Mật độ H3 (tàu hiện tại)", "Ranh giới & Vùng cấm", "Lộ trình & Sự kiện vùng". Keep these consistent across sidebar and any docs.

   Thành:
   > Map layer labels (sidebar checkboxes): "Ranh giới & Vùng cấm", "Mật độ H3", "Lộ trình & Sự kiện vùng", "Ngư trường AIS 2024". Vessel layer is always on — no checkbox.

**Verify:** `python -c "from dashboard.state import STATUS_FILTER_MAP; print(list(STATUS_FILTER_MAP.keys()))"` → phải in ra 4 keys mới. `python -c "from dashboard.formatters import mmsi_to_vessel_reg"` → không lỗi.

---

### [x] UX-02 — Fix MMSI tooltips + xóa timeline functions trong layers.py

**Thread:** `codex/ux-02-layers`  
**Allowed files:** `dashboard/layers.py`  
**Do NOT touch:** bất kỳ file nào khác  
**Depends on:** không có — chạy độc lập song song với UX-01, UX-03  

#### Thay đổi 1 — Fix tooltip zone events (khoảng line 436)

Trong function `prepare_zone_events_data()`, tìm:
```python
"tooltip_title": f"Cảnh báo vùng — MMSI {int(r['mmsi'])}"
                 if r.get("mmsi") is not None else "Cảnh báo vùng",
```
Thay thành:
```python
"tooltip_title": f"Cảnh báo vùng — {mmsi_to_vessel_reg(int(r['mmsi']))}"
                 if r.get("mmsi") is not None else "Cảnh báo vùng",
```
> `mmsi_to_vessel_reg` đã được import ở dòng 9 — không cần thêm import.

#### Thay đổi 2 — Fix tooltip historical vessel route (khoảng line 621–660)

Trong function `prepare_historical_vessel_route()`, **trước vòng lặp** `for idx, row in enumerate(...)`, thêm:
```python
vessel_reg_str = mmsi_to_vessel_reg(int(mmsi))
```

Sau đó trong vòng lặp, tìm:
```python
"tooltip_title": f"Lộ trình đại diện — MMSI {mmsi}",
```
Thay thành:
```python
"tooltip_title": f"Lộ trình đại diện — {vessel_reg_str}",
```

Và sau vòng lặp, trong block `current_point`, tìm:
```python
"tooltip_title": f"Vị trí ngày {current_pt_raw['timestamp']} (centroid) — MMSI {mmsi}",
```
Thay thành:
```python
"tooltip_title": f"Vị trí ngày {current_pt_raw['timestamp']} (centroid) — {vessel_reg_str}",
```

#### Thay đổi 3 — Xóa 3 functions timeline không còn dùng

Xóa hoàn toàn 3 functions sau (khoảng lines 468–589):
- `prepare_timeline_data()` — function và docstring
- `build_timeline_points_layer()` — function và docstring  
- `build_timeline_path_layer()` — function và docstring

> Giữ lại tất cả `build_historical_route_*`, `prepare_historical_vessel_route`, `build_historical_fishing_ground_layer` — đây là code còn dùng cho historical AIS 2024.

**Verify:** `python -c "from dashboard.layers import prepare_vessel_data, prepare_zone_events_data, build_h3_density_layer"` → không lỗi. Grep `prepare_timeline_data` trong `layers.py` → không còn xuất hiện.

---

### [x] UX-03 — Restructure vessel panel

**Thread:** `codex/ux-03-vessel-panel`  
**Allowed files:** `dashboard/vessel_panel.py`  
**Do NOT touch:** bất kỳ file nào khác  
**Depends on:** không có — chạy độc lập song song với UX-01, UX-02  

#### Cấu trúc mới của `render_selected_vessel_overlay()`

Giữ nguyên phần đầu (imports, `if sel_vessel_data is None: return`, khai báo biến).

**Phần 1 — Header**: Xóa raw MMSI khỏi subtitle:
```python
# TRƯỚC:
f"<p>MMSI {mmsi} · {_html.escape(status_text)}</p>"
# SAU:
f"<p>{_html.escape(status_text)}</p>"
```

**Phần 2 — Metrics**: Giữ nguyên 4 metrics (Tốc độ, Hướng, Vĩ độ, Kinh độ).

**Phần 3 — Risk section**: Giữ nguyên `st.markdown("**Phân tích realtime**")`, `render_info_rows(...)` với chỉ 3 rows sau (bỏ phần còn lại ra expander):
```python
render_info_rows([
    ("Mức rủi ro IUU",  fmt_panel_value(risk_label)),
    ("Trạng thái vùng", fmt_panel_value(sel_vessel_data.get("zone_status_label_vi"))),
    ("Hành vi",         fmt_panel_value(sel_vessel_data.get("activity_label_vi"))),
])
```
Giữ nguyên 3 block `og-analysis-note` (lý do rủi ro, lý do hành vi, cảnh báo truyền tin).

**Phần 4 — Expander "Thông tin đăng ký"** (collapsible, thay cho `st.markdown("**Đăng ký / AIS**")` + list cũ):
```python
with st.expander("Thông tin đăng ký", expanded=False):
    registry_rows = [
        ("Biển số",   vessel_reg),
        ("Loại tàu",  sel_vessel_data.get("vessel_class") or sel_vessel_data.get("static_ship_type")),
        ("Hô hiệu",   sel_vessel_data.get("static_call_sign")),
        ("Chiều dài", fmt_panel_float(sel_vessel_data.get("length_m"), " m")),
        ("Công suất", fmt_panel_float(sel_vessel_data.get("engine_power_kw"), " kW", 0)),
        ("Dung tích", fmt_panel_float(sel_vessel_data.get("tonnage_gt"), " GT", 0)),
        ("Mớn nước",  fmt_panel_float(sel_vessel_data.get("static_draught"), " m")),
        ("Đích đến",  sel_vessel_data.get("static_destination")),
        ("Cập nhật",  sel_vessel_data.get("timestamp")),
        ("MMSI",      str(mmsi)),
    ]
    for label, value in registry_rows:
        st.caption(f"{label}: {fmt_panel_value(value)}")
```
Xóa field `H3` (không còn trong danh sách). MMSI ở cuối chỉ để debug.

**Phần 5 — Expander "Phân tích hành vi"** (collapsible, thay cho phần analysis rows còn lại):
```python
with st.expander("Phân tích hành vi", expanded=False):
    render_info_rows([
        ("Điểm đánh bắt",      fmt_panel_percent(sel_vessel_data.get("fishing_score"))),
        ("Tin cậy hành vi",    fmt_panel_percent(sel_vessel_data.get("activity_confidence"))),
        ("Tin cậy vị trí",     fmt_panel_percent(sel_vessel_data.get("location_confidence"))),
        ("Phương pháp vị trí", fmt_panel_value(sel_vessel_data.get("location_method"))),
    ])
```

**Phần 6 — Trip section**: Thay bằng compact version (bỏ metric "Mã chuyến" và "Điểm"):
```python
st.markdown("**Chuyến đi hiện tại**")
if trip:
    tcol1, tcol2 = st.columns(2)
    tcol1.metric("Vi phạm", fmt_count(trip.get("violations")))
    tcol2.metric("Điểm GPS", fmt_count(trip.get("points")))
    st.caption(
        f"Bắt đầu: {trip.get('start_time', 'N/A')} · "
        f"Kết thúc: {trip.get('end_time', 'N/A')}"
    )
else:
    st.caption("Chưa có dữ liệu chuyến đi cho tàu này")
```
> Giữ "Điểm GPS" nhưng bỏ "Mã chuyến" (internal DB key). Giữ "Vi phạm" vì actionable.

**Phần 7 — Buttons**: Merge trail toggle thành 1 nút thay vì 2:
```python
col_track, col_clear = st.columns(2)
with col_track:
    is_tracking = bool(st.session_state.get("layer_track", False))
    btn_label = "Ẩn lộ trình" if is_tracking else "Hiện lộ trình"
    if st.button(btn_label, key="btn_overlay_trail_toggle", width="stretch"):
        if is_tracking:
            st.session_state["_request_disable_track"] = True
        else:
            st.session_state["_request_track"] = True
        st.rerun()
with col_clear:
    if st.button("Bỏ chọn", key="btn_overlay_clear_sel", width="stretch"):
        st.session_state["_request_clear_selection"] = True
        st.rerun()
```
Xóa `col_hide` và nút "Ẩn lộ trình" riêng biệt cũ. Xóa key `"btn_overlay_show_track"` và `"btn_overlay_hide_track"`.

**Verify:** `python -c "from dashboard.vessel_panel import render_selected_vessel_overlay, render_map_search"` → không lỗi. Grep `btn_overlay_show_track` trong `vessel_panel.py` → không còn xuất hiện.

---

### [x] UX-04 — Restructure sidebar (major)

**Thread:** `codex/ux-04-sidebar`  
**Allowed files:** `dashboard/sidebar.py`  
**Do NOT touch:** bất kỳ file nào khác  
**Depends on:** UX-01 phải xong trước (sidebar imports thay đổi từ state + formatters)  
**Detailed plan:** `docs/plans/ux-04-sidebar.md` — đọc trước khi implement  

#### Cập nhật imports — đầu file

Xóa khỏi import block:
- `clear_map_source_cache` từ `formatters`
- `live_staleness_minutes` từ `formatters`
- `TIME_WINDOW_MINUTES` từ `state`

> ⚠️ **GIỮ NGUYÊN `coerce_date_range`** — vẫn được dùng trong `_render_historical_tab()`.

Thêm vào import block:
- `load_historical_top_vessels` từ `data_loaders`
- `mmsi_to_vessel_reg` từ `formatters`

Giữ lại: `coerce_date_range`, `load_historical_metadata`, `load_historical_summary`, `fmt_alert_mmsi`, `fmt_alert_speed`, `fmt_alert_time`, `fmt_count`, `html as _html`.

#### Cập nhật `render_sidebar()` — signature mới:
```python
def render_sidebar(
    fleet_summary: dict,
    db_status: dict,
    bundle_ok: bool,
    alert_data: dict[str, list[dict]],
) -> None:
```
Xóa params: `vessels_all`, `sel_vessel_data`, `zone_hexes`, `all_boundary_data`.

Body:
```python
tab_live, tab_hist = st.sidebar.tabs(["Giám sát Live", "Lịch sử & Ngư trường"])
with tab_live:
    _render_fleet_overview(fleet_summary, bundle_ok, db_status)
    _render_alerts(alert_data)
    _render_layer_controls()
    _render_live_filters()
# Footer
st.sidebar.markdown(
    "<hr style='margin: 12px 0; border: none; border-top: 1px solid #d8e0ec;'/>",
    unsafe_allow_html=True,
)
_render_autorefresh_footer()
```
Xóa phần `with tab_hist` với `_render_historical_tab()` → chuyển thành `with tab_hist: _render_historical_tab()`.

#### `_render_fleet_overview()` — đổi thứ tự + inline refresh

Thay từ:
```
col1: Tổng số tàu   col2: Đang hoạt động
col3: Đang khai thác col4: Vi phạm
```
Thành:
```python
col1, col2 = st.columns(2)
col1.metric("Vi phạm",        fleet_summary["violation"])
col2.metric("Đang khai thác", fleet_summary["fishing"])
col3, col4 = st.columns(2)
col3.metric("Đang hoạt động", fleet_summary["active"])
col4.metric("Tổng số tàu",   fleet_summary["total"])
```

Thêm refresh button và caption inline (thay cho nút trong _render_live_filters):
```python
cap_col, btn_col = st.columns([3, 1])
if fleet_summary.get("last_updated"):
    cap_col.caption(f"Cập nhật: {fleet_summary['last_updated']}")
if btn_col.button("↺", key="btn_refresh", help="Làm mới dữ liệu"):
    st.session_state["_cache_bust"] = st.session_state.get("_cache_bust", 0) + 1
    st.rerun()
```
Xóa block `st.warning("Hệ thống không nhận được dữ liệu tàu")` (staleness banner đã được xử lý ở main.py).

#### MỚI `_render_layer_controls()`:
```python
def _render_layer_controls() -> None:
    with st.expander("Lớp bản đồ", expanded=True):
        st.checkbox("Ranh giới & Vùng cấm",    key="layer_boundaries_and_zones")
        st.checkbox("Mật độ H3",               key="layer_h3")
        st.checkbox("Lộ trình & Sự kiện vùng", key="layer_track_and_events")
        st.checkbox("Ngư trường AIS 2024",     key="layer_historical")
```

#### `_render_live_filters()` — đổi tên + chỉ filter

```python
def _render_live_filters() -> None:
    with st.expander("Bộ lọc tàu", expanded=False):
        st.radio(
            "Trạng thái tàu",
            ["Tất cả", "Đang hoạt động", "Ngoài vùng EEZ", "Vi phạm IUU"],
            key="status_filter",
        )
```
Xóa hoàn toàn: nút `btn_refresh`, slider `autorefresh_secs` (chuyển sang footer).

#### MỚI `_render_autorefresh_footer()`:
```python
def _render_autorefresh_footer() -> None:
    st.sidebar.slider(
        "Tự động làm mới (giây)",
        min_value=30, max_value=300, step=30,
        key="autorefresh_secs",
    )
```

#### `_render_historical_tab()` — xóa map source, thêm tàu nổi bật

1. Xóa toàn bộ dòng `_render_map_source_section()` và `<hr>` separator sau nó.
2. Xóa `select_slider("Số ô tối đa", ...)` — default đã set cứng 8000 trong state.py.
3. Xóa `st.checkbox("Hiện ô AIS 2024", key="layer_historical")` — checkbox này đã được chuyển vào `_render_layer_controls()` ở Tab 1 (với label "Ngư trường AIS 2024"). **Giữ nguyên** guard `if not st.session_state.get("layer_historical"): return` bên dưới nó — guard vẫn đúng vì cùng key.
4. Giữ nguyên: quarter radio, date_input, selectbox loại tàu, checkbox fishing_only, summary metrics.
5. **Thêm** sau block summary metrics (sau `st.caption(f"Tập dữ liệu: ...")`):

```python
top_vessels = load_historical_top_vessels(
    start_d.isoformat(),
    end_d.isoformat(),
    st.session_state.get("hist_vessel_class", "All"),
    bool(st.session_state.get("hist_fishing_only", True)),
)
if top_vessels:
    st.markdown("**Tàu nổi bật (giờ đánh bắt)**")
    for item in top_vessels[:5]:
        vessel_class = item.get("vessel_class") or "unknown"
        vessel_reg_lbl = mmsi_to_vessel_reg(int(item["mmsi"]))
        st.markdown(
            f"<div class='og-violation-item'>"
            f"<span><b>{_html.escape(vessel_reg_lbl)}</b></span>"
            f"<span>{_html.escape(str(vessel_class))}</span>"
            f"<span>{float(item['fishing_hours'] or 0):,.0f}h</span>"
            f"</div>",
            unsafe_allow_html=True,
        )
```

#### Xóa hoàn toàn các functions sau:
- `_render_map_source_section()`
- `_render_timeline_source()`
- `_load_map_source()`
- `_render_map_source_playback()`
- `_render_map_layers()`
- `_render_data_health_footer()`
- `_render_data_health()`

**Verify:** `python -c "from dashboard.sidebar import render_sidebar"` → không lỗi. Grep `clear_map_source_cache` trong `sidebar.py` → không còn. Grep `_render_map_source_section` → không còn. Kiểm tra 4 checkbox trong `_render_layer_controls` hiện đủ.

---

### [x] UX-05 — Refactor main.py (Claude only)

**Thread:** Claude — không assign Codex  
**Allowed files:** `dashboard/main.py`  
**Depends on:** UX-01 + UX-02 + UX-03 + UX-04 đều phải xong và được review trước  

> Claude sẽ thực hiện sau khi tất cả Codex tasks được merge và smoke-test. Chi tiết spec xem kế hoạch đã duyệt.
> Việc cần làm: xóa map_source system, cập nhật render_sidebar() call, thêm staleness banner, đơn giản hoá điều kiện vessel/ring/arrow layers.

---

## Backlog — Dashboard UX Wave-3 (2026-06-10)

> Batch tiếp theo sau UX-01–05. Triển khai 5 cải tiến đã phân tích trong `docs/dashboard-ux-audit.md` (phần Audit Bổ sung 2026-06-10).  
> **Thứ tự khởi động:** UX-06 độc lập → UX-07 độc lập → UX-08 (Claude, sau khi UX-06 + UX-07 done).

---

### [x] UX-06 — Boundary line styling + EEZ TextLayer

**Thread:** `codex/ux-06-boundary-styles`  
**Allowed files:** `dashboard/layers.py`, `dashboard/geo_layers.py`  
**Do NOT touch:** `dashboard/main.py` hoặc bất kỳ file nào khác  
**Depends on:** không có — chạy độc lập  

#### `dashboard/geo_layers.py` — Cập nhật 4 màu boundary

Tìm function `build_geo_boundary_layers()`. Trong dict trả về, mỗi layer được build bằng `_geom_to_paths()` với một `color`. Cập nhật 4 màu sau (chỉ thay giá trị `color`, không thay logic khác):

| Key | Màu cũ (xấp xỉ) | Màu mới (RGBA) |
|-----|-----------------|----------------|
| `"eez_200nm"` | `[255, 215, 0, 220]` | `[240, 180, 0, 230]` |
| `"territorial_12nm"` | `[0, 200, 255, 220]` | `[0, 160, 200, 220]` |
| `"contiguous_24nm"` | `[100, 255, 150, 200]` | `[80, 200, 120, 180]` |
| `"internal_waters"` | `[80, 180, 255, 200]` | `[100, 180, 255, 160]` |

> **Cách tìm:** Tìm dòng `color=` bên trong hàm `_build_*()` hoặc trong list/dict khởi tạo paths. Chỉ thay đúng 4 giá trị màu, không thay gì khác.

#### `dashboard/layers.py` — Thêm `_BOUNDARY_STYLES` + `build_geo_line_layer_styled()`

**Bước 1:** Thêm dict hằng số NGAY TRÊN function `build_geo_line_layer()` hiện tại:

```python
_BOUNDARY_STYLES: dict[str, dict] = {
    "eez":         {"width": 2000, "min_px": 2, "max_px": 5},
    "territorial": {"width": 1500, "min_px": 2, "max_px": 4},
    "contiguous":  {"width": 1000, "min_px": 1, "max_px": 3},
    "internal":    {"width":  800, "min_px": 1, "max_px": 2},
}
```

**Bước 2:** Thêm function mới ngay SAU `build_geo_line_layer()`:

```python
def build_geo_line_layer_styled(
    paths: list[dict], layer_id: str, style_key: str = "eez"
) -> pdk.Layer | None:
    """PathLayer với width riêng theo loại ranh giới. Màu sắc lấy từ field 'color' của paths."""
    if not paths:
        return None
    s = _BOUNDARY_STYLES.get(style_key, _BOUNDARY_STYLES["eez"])
    return pdk.Layer(
        "PathLayer",
        id=layer_id,
        data=paths,
        get_path="path",
        get_color="color",
        get_width=s["width"],
        width_min_pixels=s["min_px"],
        width_max_pixels=s["max_px"],
        pickable=False,
        joint_rounded=True,
        cap_rounded=True,
    )
```

> **Lưu ý:** KHÔNG xóa `build_geo_line_layer()` cũ — `main.py` vẫn dùng nó cho đến khi UX-08 update. Chỉ thêm function mới bên cạnh.

**Verify:**
```bash
python -c "from dashboard.layers import build_geo_line_layer_styled, _BOUNDARY_STYLES; print(list(_BOUNDARY_STYLES.keys()))"
# → ['eez', 'territorial', 'contiguous', 'internal']
python -c "from dashboard.geo_layers import build_geo_boundary_layers"
# → không lỗi
```

---

### [x] UX-07 — Sidebar Wave-3: Alert redesign + Historical → Page riêng

**Thread:** `codex/ux-07-sidebar-wave3`  
**Allowed files:** `dashboard/sidebar.py`, `dashboard/styles.css`, `dashboard/pages/1_Lich_su_Ngu_truong.py` (file mới)  
**Do NOT touch:** `dashboard/main.py`, `dashboard/state.py`, bất kỳ file nào khác  
**Depends on:** không có — chạy độc lập  

---

#### Phần A — Redesign Alert Section (`sidebar.py`)

**Mục tiêu:** Bỏ `st.popover`, thay bằng inline expander. Mỗi alert card thêm tọa độ + nút focus tàu.

**Bước 1:** Thêm dict và helper function mới NGAY TRÊN `_render_alerts()` hiện tại:

```python
_ALERT_TITLE: dict[str, str] = {
    "violation":    "Đánh bắt trái phép trong vùng cấm",
    "outside_zone": "Tàu ra ngoài vùng khai thác hợp lệ",
    "both":         "Vi phạm IUU kết hợp vượt ranh giới EEZ",
}
_ALERT_DESC: dict[str, str] = {
    "violation":    "Tàu đang hoạt động khai thác bên trong vùng biển bị kiểm soát (IUU).",
    "outside_zone": "Tàu đã di chuyển ra ngoài ranh giới vùng đặc quyền kinh tế (EEZ).",
    "both":         "Tàu vừa vi phạm vùng cấm khai thác, vừa vượt qua ranh giới EEZ.",
}
_ALERT_COLOR_CLASS: dict[str, str] = {
    "violation":    "og-alert-item-red",
    "outside_zone": "og-alert-item-orange",
    "both":         "og-alert-item-red",
}
```

> Nếu các dict này đã tồn tại trong file, **không tạo lại** — giữ nguyên.

**Bước 2:** **Thay toàn bộ** hàm `_render_alert_card()` hiện tại bằng hàm mới `_render_alert_card()` sau đây (giữ nguyên tên để không break callers):

```python
def _render_alert_card(row: dict, compact: bool = False) -> None:
    """Alert card với tọa độ + nút focus tàu trên bản đồ."""
    atype    = row.get("alert_type", "violation")
    reg      = fmt_alert_mmsi(row.get("mmsi"))
    title    = _ALERT_TITLE.get(atype, "Vi phạm phát hiện")
    desc     = _ALERT_DESC.get(atype, "")
    speed    = fmt_alert_speed(row.get("speed"))
    ts       = fmt_alert_time(row.get("timestamp"))
    cls      = _ALERT_COLOR_CLASS.get(atype, "og-alert-item-red")
    lat      = row.get("lat")
    lon      = row.get("lon")
    coord_str = f"{float(lat):.4f}°N  {float(lon):.4f}°E" if lat is not None and lon is not None else ""
    mmsi_val = row.get("mmsi")

    if compact:
        col_card, col_btn = st.columns([5, 1])
        with col_card:
            st.markdown(
                f"<div class='og-alert-item {cls}' style='padding:3px 8px;'>"
                f"<span style='font-size:11px;'><b>{_html.escape(reg)}</b>"
                f" <span style='opacity:0.75;'>· {_html.escape(title)}</span></span>"
                f"<span style='font-size:10px;opacity:0.7;'>{_html.escape(ts)}</span>"
                f"</div>",
                unsafe_allow_html=True,
            )
        with col_btn:
            if mmsi_val is not None:
                if st.button("→", key=f"alert_focus_{mmsi_val}_{ts}", help="Xem trên bản đồ"):
                    st.query_params["mmsi"] = str(int(mmsi_val))
    else:
        col_card, col_btn = st.columns([5, 1])
        with col_card:
            st.markdown(
                f"<div class='og-alert-card {cls}'>"
                f"<div class='og-alert-card-title'>{_html.escape(title)}</div>"
                f"<div class='og-alert-card-vessel'>🚢 {_html.escape(reg)}"
                f"  ·  {_html.escape(speed)}</div>"
                + (f"<div class='og-alert-card-coord'>📍 {coord_str}</div>" if coord_str else "")
                + f"<div class='og-alert-card-desc'>{_html.escape(desc)}</div>"
                f"<div class='og-alert-card-time'>{_html.escape(ts)}</div>"
                f"</div>",
                unsafe_allow_html=True,
            )
        with col_btn:
            if mmsi_val is not None:
                if st.button("→", key=f"alert_focus_{mmsi_val}_{ts}", help="Xem trên bản đồ"):
                    st.query_params["mmsi"] = str(int(mmsi_val))
```

**Bước 3:** **Thay toàn bộ** hàm `_render_alerts()` hiện tại bằng:

```python
def _render_alerts(alert_data: dict[str, list[dict]]) -> None:
    recent  = alert_data.get("recent_alerts", [])
    history = alert_data.get("violation_history", [])
    n_recent = len(recent)

    # Inline status badge — không dùng popover
    if n_recent > 0:
        st.markdown(
            f"<div class='og-alert-status og-alert-status-active'>"
            f"🔴 {n_recent} vi phạm mới trong 3 phút qua</div>",
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            "<div class='og-alert-status og-alert-status-ok'>"
            "✅ Không có vi phạm mới</div>",
            unsafe_allow_html=True,
        )

    # Recent alerts — expander mở sẵn khi có vi phạm
    if recent:
        with st.expander("Vi phạm gần đây", expanded=True):
            for row in recent:
                _render_alert_card(row, compact=False)

    # Alert history — expander đóng
    if history:
        with st.expander(f"📋 Lịch sử ({len(history)} cảnh báo)", expanded=False):
            for row in history:
                _render_alert_card(row, compact=True)
```

---

#### Phần B — Xóa nội dung Tab Lịch sử khỏi `sidebar.py`

**Mục tiêu:** Tab "Lịch sử & Ngư trường" trong sidebar được thay bằng link điều hướng sang page riêng.

**Bước 1:** **Xóa toàn bộ hàm `_render_historical_tab()`** (khoảng 100 dòng).

**Bước 2:** Trong `render_sidebar()`, tìm đoạn:
```python
with tab_hist:
    _render_historical_tab()
```
Thay bằng:
```python
with tab_hist:
    st.markdown(
        "📊 **Dữ liệu ngư trường AIS 2024** đã được chuyển sang trang phân tích riêng.",
        unsafe_allow_html=False,
    )
    st.page_link("pages/1_Lich_su_Ngu_truong.py", label="Mở trang Lịch sử & Ngư trường", icon="📈")
    st.caption("Lọc theo quý, loại tàu, xem top tàu đánh bắt nhiều nhất.")
```

**Bước 3:** Xóa các import không còn dùng sau khi xóa `_render_historical_tab()`:
- `load_historical_metadata`
- `load_historical_summary`
- `load_historical_top_vessels`
- `coerce_date_range`

> Trước khi xóa import: grep toàn bộ `sidebar.py` để chắc chắn không còn caller nào dùng các function trên. Nếu vẫn còn dùng ở nơi khác, GIỮ NGUYÊN import đó.

---

#### Phần C — Tạo file mới `dashboard/pages/1_Lich_su_Ngu_truong.py`

> Đây là Streamlit multipage — file phải nằm trong thư mục `dashboard/pages/`. Tạo thư mục nếu chưa có.

Nội dung file:

```python
"""Trang phân tích ngư trường lịch sử — AIS 2024."""

import html as _html
from datetime import date

import streamlit as st

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))  # để import dashboard modules

import config
from data_loaders import (
    load_historical_metadata,
    load_historical_summary,
    load_historical_top_vessels,
)
from formatters import coerce_date_range, mmsi_to_vessel_reg

st.set_page_config(
    page_title="Lịch sử & Ngư trường — Ocean Guard",
    layout="wide",
)

st.title("📊 Ngư trường lịch sử — AIS 2024")

meta = load_historical_metadata()
if not meta["exists"] or not meta["min_date"] or not meta["max_date"]:
    st.error("Không tìm thấy file Data_AIS_VN_2024_Filtered.parquet")
    st.stop()

min_d = date.fromisoformat(meta["min_date"])
max_d = date.fromisoformat(meta["max_date"])

# ── Sidebar filters ────────────────────────────────────────────────────────────
with st.sidebar:
    st.header("Bộ lọc")
    _yr = max_d.year
    quarter_map: dict[str, tuple[date, date]] = {
        "Q1": (date(_yr, 1, 1),  date(_yr, 3, 31)),
        "Q2": (date(_yr, 4, 1),  date(_yr, 6, 30)),
        "Q3": (date(_yr, 7, 1),  date(_yr, 9, 30)),
        "Q4": (date(_yr, 10, 1), date(_yr, 12, 31)),
    }
    quarter_opts = ["Q1", "Q2", "Q3", "Q4", "Custom"]
    sel_q = st.radio("Quý", quarter_opts, index=3, horizontal=True)

    if sel_q in quarter_map:
        q_s, q_e = quarter_map[sel_q]
        start_d = max(q_s, min_d)
        end_d   = min(q_e, max_d)
        st.caption(f"Thời gian: {start_d} → {end_d}")
    else:
        raw_range = st.date_input("Khoảng ngày", value=(min_d, max_d),
                                  min_value=min_d, max_value=max_d)
        start_d, end_d = coerce_date_range(raw_range, min_d, max_d)

    class_options = ["All"] + meta.get("vessel_classes", [])
    sel_class = st.selectbox(
        "Loại tàu", class_options,
        format_func=lambda s: config.VESSEL_CLASS_LABEL_VI.get(s, s.replace("_", " ").title()),
    )
    fishing_only = st.checkbox("Chỉ hoạt động đánh bắt", value=True)

# ── Summary metrics ────────────────────────────────────────────────────────────
summary = load_historical_summary(start_d.isoformat(), end_d.isoformat(), sel_class, fishing_only)
col1, col2, col3, col4 = st.columns(4)
col1.metric("Bản ghi AIS",   f"{summary['records']:,}")
col2.metric("Số tàu",        f"{summary['vessels']:,}")
col3.metric("Giờ đánh bắt",  f"{summary['fishing_hours']:,.0f}")
col4.metric("Tổng giờ",      f"{summary['hours']:,.0f}")
st.caption(
    f"Tập dữ liệu: {meta['rows']:,} bản ghi · {len(class_options) - 1} loại tàu · "
    f"Phạm vi: {meta['min_date']} → {meta['max_date']}"
)

# ── Top vessels table ──────────────────────────────────────────────────────────
st.subheader("Top tàu đánh bắt nhiều nhất")
top_vessels = load_historical_top_vessels(start_d.isoformat(), end_d.isoformat(), sel_class, fishing_only)
if top_vessels:
    import pandas as pd
    df_top = pd.DataFrame(top_vessels)
    df_top["vessel_reg"] = df_top["mmsi"].apply(lambda m: mmsi_to_vessel_reg(int(m)))
    df_top["vessel_class"] = df_top.get("vessel_class", pd.Series(["unknown"] * len(df_top))).fillna("unknown")
    df_display = df_top[["vessel_reg", "vessel_class", "fishing_hours", "hours", "active_days"]].rename(columns={
        "vessel_reg":    "Biển số",
        "vessel_class":  "Loại tàu",
        "fishing_hours": "Giờ đánh bắt",
        "hours":         "Tổng giờ",
        "active_days":   "Ngày hoạt động",
    })
    st.dataframe(df_display, use_container_width=True, hide_index=True)

    # Bar chart fishing_hours top 10
    st.bar_chart(
        df_top.head(10).set_index("vessel_reg")["fishing_hours"],
        x_label="Tàu", y_label="Giờ đánh bắt",
    )
else:
    st.info("Không có dữ liệu trong khoảng thời gian đã chọn.")
```

---

#### Phần D — Cập nhật `styles.css`

Thêm vào cuối file `dashboard/styles.css`:

```css
/* ── Alert status banner ────────────────────────────────────────────────── */
.og-alert-status {
    padding: 6px 10px;
    border-radius: 6px;
    font-size: 12px;
    font-weight: 500;
    margin-bottom: 8px;
    display: block;
}
.og-alert-status-active {
    background: #FEF2F2;
    color: #B91C1C;
    border: 1px solid #FECACA;
}
.og-alert-status-ok {
    background: #F0FDF4;
    color: #166534;
    border: 1px solid #BBF7D0;
}
/* ── Alert card coordinate line ─────────────────────────────────────────── */
.og-alert-card-coord {
    font-size: 10px;
    color: #6B7280;
    font-family: monospace;
    margin-top: 2px;
    margin-bottom: 1px;
}
```

---

**Verify:**
```bash
# Test import page mới
python -c "import ast; ast.parse(open('dashboard/pages/1_Lich_su_Ngu_truong.py').read()); print('OK')"
# Test sidebar import
python -c "from dashboard.sidebar import render_sidebar; print('OK')"
# Kiểm tra không còn popover
python -c "
import ast, sys
tree = ast.parse(open('dashboard/sidebar.py').read())
calls = [n.func.attr for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(getattr(n,'func',None), ast.Attribute)]
assert 'popover' not in calls, 'popover vẫn còn trong sidebar.py'
print('popover removed OK')
"
```

---

### [x] UX-08 — Map Fragment + Query Params + View Fix (Claude only)

**Thread:** Claude — không assign Codex  
**Allowed files:** `dashboard/main.py`, `dashboard/vessel_panel.py`, `dashboard/state.py`  
**Depends on:** UX-06 + UX-07 phải done và smoke-test trước  
**Spec đầy đủ:** `C:\Users\QUY\.claude\plans\synthetic-swimming-rocket.md`

> Claude thực hiện sau khi UX-06 + UX-07 được merge. Bao gồm:
> - Wrap map + vessel panel trong `@st.fragment`
> - Migrate `selected_mmsi` từ `session_state` sang `st.query_params["mmsi"]`
> - Fix view reset: bỏ `pop("view_override")` khi click tàu trên map
> - Cập nhật `vessel_panel.py` action buttons dùng `query_params` + `st.rerun(scope="fragment")`
> - Cập nhật `state.py`: thêm fragment-local keys, xóa deferred flag keys không còn dùng
> - Cập nhật boundary loop dùng `build_geo_line_layer_styled()` thay `build_geo_line_layer()`
> - Thêm `TextLayer` nhãn "EEZ Việt Nam — 200 hải lý" trên bản đồ
> - Xóa block load `historical_activity` layer (đã chuyển sang page riêng ở UX-07)

---

## Backlog (other tasks suitable for Codex)

---

## File Ownership Map

### Core files -- Claude only

> Codex **must not edit** these without explicit owner/Claude approval.

| File | Reason |
| ---- | ------ |
| `processor-py/transformer.py` | Core is_violation / is_fishing logic |
| `processor-py/ingestor.py` | TCP ingest pipeline |
| `processor-py/config.py` | Config constants (H3 res, zone paths) |
| `sim-rust/src/simulator.rs` | Vessel simulation loops |
| `sim-rust/src/main.rs` | Simulator entry point + task spawning |
| `sim-rust/src/scenario.rs` | Scenario evaluation logic |
| `dashboard/main.py` | Dashboard UI orchestration |
| `dashboard/queries.py` | DuckDB query logic |

### Safe files -- Codex OK

| Files | Notes |
| ----- | ----- |
| `docs/` | All documentation |
| `README.md`, `DEMO_RUNBOOK.md` | Runbooks, setup guides |
| `scripts/` (non-pipeline) | Helper/seed/eval scripts |
| `processor-py/test_*.py` | Test files |
| `sim-rust/src/*.rs` tests only | Unit tests appended inside existing files |
| `context/TASK_BOARD.md` | This file -- Codex updates thread status |
| `docs/ai-handoff.md` | Handoff log -- Codex appends entries |
| `dashboard/data_loaders.py` | Data fetch helpers (non-query logic) |
| `dashboard/formatters.py` | Display formatters |
| `processor-py/run_ingest.py` | Entry point config only |

---

## Merge Protocol

```
Codex thread done
  => fill docs/ai-handoff.md
  => mark [x] in TASK_BOARD.md

Claude review
  => read docs/ai-handoff.md (latest entry)
  => run git diff on changed files
  => check core file integrity
  => flag issues or approve

Owner
  => manual smoke test
  => git add <specific files> && git commit
```

---

## Completed Threads

> Chi tiết đầy đủ xem `docs/ai-handoff.md`. Chỉ giữ 5 entries gần nhất ở đây.

| Date | Thread | Task | Result |
| ---- | ------ | ---- | ------ |
| 2026-06-13 | codex/plan-01-sidebar-safe | Plan-01 safe sidebar cleanup | Removed sidebar tabs and dead historical checkbox from sidebar, replaced 75-row history controls with 5-row preview plus modal button, added connection footer styles; core `main.py`/`state.py` follow-up flagged for Claude |
| 2026-06-11 | codex/violation-history-modal-fix | Modal lifecycle/key/connection fixes | Fixed dialog persistence on rerun, duplicate modal button keys, DuckDB connection cleanup, None fallback, and cached modal queries |
| 2026-06-11 | codex/violation-history-modal | Dashboard violation history modal | Sidebar alert cards can open a two-column violation-history modal with searchable vessel list and per-vessel event details |
| 2026-06-10 | Claude (session-i5) | UX-08 map fragment + query params + view fix | map_section wrapped in @st.fragment; selected_mmsi migrated to query_params; view reset fixed; boundary styled; TextLayer EEZ added |
| 2026-06-10 | codex/ux-07-sidebar-wave3 | UX-07 sidebar alerts + historical page | Sidebar alerts moved from popover to inline expanders; historical AIS 2024 moved to separate Streamlit page |
| 2026-06-10 | codex/ux-06-boundary-styles | UX-06 boundary line styling | Boundary colors softened and styled boundary PathLayer builder added for UX-08 integration |
| 2026-06-10 | codex/ux-04-sidebar | UX-04 sidebar restructure | Sidebar signature updated, map_source/data-health sections removed, layer controls moved, historical top vessels added |
| 2026-06-10 | codex/ux-03-vessel-panel | UX-03 vessel panel restructure | Selected-vessel panel simplified with expanders and single trail toggle |
| 2026-06-10 | codex/ux-02-layers | UX-02 layers cleanup | Raw MMSI tooltips fixed and timeline dead-code functions removed |
| 2026-06-10 | codex/ux-01-state-formatters | UX-01 state + formatters + RULES | Status filters updated, map_source state/cache helper removed, rules synchronized |
| 2026-06-09 | codex/docs-and-tests | processor-py-state LOG_LEVEL + test_formatters VN reg | Both tasks verified |
| 2026-06-09 | codex/thesis-numbers | `scripts/generate_thesis_numbers.py` | Added thesis performance report generator; syntax + CLI help verified |
| 2026-06-08 | Claude (session-i) | Dashboard UX wave-2: bell popover, Vi phạm filter, VN alerts, zone tooltips, H3 timeline, timeline slider | Sidebar + map hoạt động ổn; 501 tàu, 453 active; DOM verified |
| 2026-06-08 | codex/run-demo-check | `scripts/run_demo_check.py` | Combined readiness script; exit 0 with all checks passing |
| 2026-06-08 | codex/test-transformer | `processor-py/test_transformer.py` | 5 validation tests; all pass |
| 2026-06-08 | 019ea17d (Codex) | 10 script/test tasks (benchmark, validate_seeds, export, profile, water_mask, test_trip, test_formatters, LOG_LEVEL, check_prerequisites, run_demo_check) | All verified; see ai-handoff.md for details |
| 2026-06-06–07 | Claude + Codex | Demo runbook, DuckDB verify, is_violation tests, reset_db, test_ingestor, test_storage, README | Sessions C–F complete; all 7 MVP criteria ✅ |
