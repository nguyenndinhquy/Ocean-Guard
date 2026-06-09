# Ocean Guard — Session I Context
> Session thực hiện: 2026-06-08  
> Người viết: Claude (tiếp nối session-h)  
> Mục đích: Tóm tắt toàn bộ context, trạng thái hệ thống, và các thay đổi đã thực hiện trong session này để dùng làm điểm khởi đầu cho session tiếp theo.

---

## 1. Trạng thái dự án

**Tên dự án:** Ocean Guard — VMS (Vessel Monitoring System) đơn node, phát hiện đánh bắt IUU  
**Giai đoạn:** Integration & Evaluation — pipeline đã hoạt động đầy đủ, đang polish dashboard UX và chuẩn bị bảo vệ đồ án.

### Pipeline

```
sim-rust ──TCP NDJSON :5000──▶ processor-py ──▶ DuckDB ──▶ dashboard (Streamlit)
```

**Start order:** `processor-py` → `sim-rust` → `dashboard`

### Tất cả component đã hoàn chỉnh

| Component | Status | Ghi chú |
|-----------|--------|---------|
| `sim-rust/` | ✅ Verified | Tokio simulator, 3 violator types, water-mask res-9, scenario mode |
| `processor-py/` | ✅ Verified | TCP ingest, Polars validation, H3 res-9, trip assignment, zone_events |
| DuckDB | ✅ Verified | `raw_vms`, `vessels_registry`, `vessel_static`, `zone_events` |
| `dashboard/` | ✅ Verified | Live map, UX overhaul hoàn chỉnh (session-h + session-i) |
| Data seeds | ✅ Verified | Vessel registry, restricted zones, water mask, AIS 2024 Parquet |
| `scripts/` | ✅ Verified | Zone/mask generators, scenario evaluator, benchmarks, demo checklist |

---

## 2. Những gì đã được thực hiện trong session này (session-i)

### 2.1. Điều tra và xác nhận sidebar hoạt động

**Vấn đề ban đầu:** DOM inspection cho thấy `stAppViewContainer > div` chỉ có `stHeader` + `stMain`, không có `stSidebar`.

**Kết luận:** Đây là false alarm. `stSidebar` là **direct child của `stAppViewContainer`**, không nằm trong wrapper div. Query path trước đó sai. Sidebar hoạt động bình thường:
- `getBoundingClientRect()`: left=0, top=0, width=300, height=720
- `display: block`, `visibility: visible`, `opacity: 1`
- Cả 2 tab render đúng: "Giám sát Live" (y=14, h=40) và "Lịch sử & Ngư trường"

### 2.2. Dashboard đang chạy — trạng thái xác nhận

Từ screenshot + DOM snapshot, dashboard render đúng:

| Section | Trạng thái |
|---------|-----------|
| Sidebar tab "Giám sát Live" | ✅ Hiển thị |
| Fleet overview (501 tàu, 453 hoạt động, 88 khai thác, 0 vi phạm) | ✅ Hiển thị |
| Bell notification button (navy/amber) | ✅ Hiển thị |
| LỌC & TÙY CHỈNH (4 trạng thái kể cả "Vi phạm") | ✅ Hiển thị |
| Lớp phủ bản đồ + Tình trạng dữ liệu | ✅ Hiển thị |
| PyDeck map + vessel markers | ✅ Render |

---

## 3. Tất cả thay đổi từ session-h + session-i (wave 2 UX overhaul)

### Files đã thay đổi

| File | Thay đổi chính |
|------|---------------|
| `dashboard/state.py` | Thêm `"Vi phạm": ["IUU Suspect"]` vào `STATUS_FILTER_MAP` |
| `dashboard/sidebar.py` | Bell popover, Vietnamese alert cards, remove zone events, 4 filter options |
| `dashboard/styles.css` | Bell button CSS, alert card classes, zone legend 12px, timeline overlay |
| `dashboard/data_loaders.py` | `_ZONE_VI_NAME` mapping + tooltip fields cho maritime zone hexes |
| `dashboard/main.py` | Maritime zones pickable, H3 density cả live + timeline mode, timeline overlay widget |
| `dashboard/layers.py` | `_RESTRICTED_ZONE_VI` mapping + tooltip enrichment cho restricted zones |

### Chi tiết từng thay đổi

#### 3.1. "Vi phạm" — Status filter thứ 4

```python
# dashboard/state.py
STATUS_FILTER_MAP = {
    "Tất cả":         [],
    "Đang hoạt động": ["Underway", "Fishing"],
    "Cảnh báo":       ["Outside Zone"],   # hành vi đáng ngờ, vượt EEZ
    "Vi phạm":        ["IUU Suspect"],    # đánh bắt trong vùng cấm, xác nhận IUU
}
```

> ⚠️ **Note:** `context/RULES.md` hiện vẫn ghi "exactly 3 options" — cần cập nhật thành 4.

#### 3.2. Bell notification thay cho expander cảnh báo cũ

- `st.popover()` bọc trong `st.container(key="alert_bell_wrap")`
- CSS target: `div[class*="st-key-alert_bell_wrap"] button[data-testid="stPopoverButton"]`
- Màu navy `#1e3a5f` khi không có vi phạm; amber `#b45309` + pulse animation khi có

#### 3.3. Vietnamese alert cards

```python
_ALERT_TITLE = {
    "violation":    "Đánh bắt trái phép trong vùng cấm",
    "outside_zone": "Tàu ra ngoài vùng khai thác hợp lệ",
    "both":         "Vi phạm IUU kết hợp vượt ranh giới EEZ",
}
_ALERT_DESC = {
    "violation":    "Tàu đang hoạt động khai thác bên trong vùng biển bị kiểm soát (IUU).",
    "outside_zone": "Tàu đã di chuyển ra ngoài ranh giới vùng đặc quyền kinh tế (EEZ).",
    "both":         "Tàu vừa vi phạm vùng cấm khai thác, vừa vượt qua ranh giới EEZ.",
}
```

#### 3.4. Xóa "Sự kiện vùng gần nhất"

Section `_render_zone_events()` và tham chiếu trong sidebar đã bị xóa hoàn toàn.

#### 3.5. Zone hover tooltips (bản đồ)

```python
# data_loaders.py — maritime zones
df["tooltip_title"] = df["zone_type"].str.lower().map(_ZONE_VI_NAME).fillna(df["zone_name"])
df["tooltip_line1"] = "Vùng biển Việt Nam theo UNCLOS"

# layers.py — restricted zones
"tooltip_title": "🚫 Vùng cấm: " + _RESTRICTED_ZONE_VI.get(zone_name, ...)
"tooltip_line1": "Đánh bắt trong khu vực này bị phân loại IUU"
```

Cả 2 layer dùng `pickable=True, auto_highlight=True`.

#### 3.6. H3 ngư trường density trong Timeline mode

```python
# main.py
if st.session_state.get("layer_h3", False):
    if _map_source == MAP_SOURCE_LIVE_LATEST and not df_raw.empty:
        lyr = layers.build_h3_density_layer(df_raw)
    elif _ms_df_raw is not None and not _ms_df_raw.empty:
        lyr = layers.build_h3_density_layer(_ms_df_raw)  # timeline / AIS seed mode
```

#### 3.7. Timeline slider (floating overlay dưới bản đồ)

```python
# main.py — chỉ hiện khi không ở Live latest mode
if _map_source != MAP_SOURCE_LIVE_LATEST:
    with st.container(key="timeline_overlay"):
        st.slider("Thời gian", 0, _ms_n - 1, key="map_source_until_idx", ...)
        st.caption(f"⏱ Hiển thị đến: {_until_ts}")
```

CSS `div[class*="st-key-timeline_overlay"]` → `position: absolute; bottom: 20px; left: 50%`.

#### 3.8. Map layer font consistency

```css
section[data-testid="stSidebar"] .og-zone-legend {
    font-size: 12px !important;
    display: flex; align-items: center; gap: 6px;
}
```

---

## 4. Những gì CHƯA làm được

### 4.1. Anti-refresh không trắng màn hình

**Vấn đề:** Streamlit rerun luôn re-render toàn bộ DOM → flash trắng khi refresh.  
**Giải pháp hiện tại:** `@st.cache_data(ttl=5)` trên tất cả data loaders đã giảm đáng kể thời gian trắng.  
**Fix thật sự:** Refactor map section thành `@st.fragment(run_every=30)` — thay đổi lớn, chưa thực hiện.  
**Workaround OK for demo.**

### 4.2. Làm mờ vùng xung quanh khi hover

**Vấn đề:** PyDeck `auto_highlight` chỉ sáng vùng được hover, không thể dim vùng khác.  
**Không có API native** trong PyDeck cho việc này.  
**Đã có:** `highlight_color=[200, 220, 255, 60]` cho maritime zones; `[255, 200, 180, 120]` cho restricted zones.

### 4.3. Đường biên giới biển VN (Hoàng Sa/Trường Sa)

**Vấn đề:** Cần file GeoJSON thực tế của đường cơ sở + vùng đặc quyền kinh tế VN theo UNCLOS, bao gồm các đảo xa.  
**Hiện tại:** `geo_layers.py` chỉ có EEZ tổng quát.  
**Cần:** GeoJSON từ nguồn hải đồ VN chính thức có Hoàng Sa + Trường Sa.

---

## 5. Context rules cần cập nhật

`context/RULES.md` line 47 hiện ghi:
> "Status filter has **exactly 3 options**: ..."

Cần sửa thành 4 options bao gồm "Vi phạm" → `["IUU Suspect"]`.

---

## 6. Key Technical Context

### Dashboard architecture

```
main.py          — orchestration: load data, build layers, render deck
sidebar.py       — left panel: fleet overview, alerts, filters, layer controls
vessel_panel.py  — floating overlays: search bar, selected vessel card
layers.py        — PyDeck layer builders
data_loaders.py  — @st.cache_data wrappers
queries.py       — DuckDB query logic (Claude-only)
state.py         — session state defaults + STATUS_FILTER_MAP
formatters.py    — mmsi_to_vessel_reg(), fmt_alert_*
config.py        — RESTRICTED_ZONE_RECORDS, MAP_SOURCE_LABEL_VI
styles.css       — toàn bộ CSS custom
```

### Key CSS patterns

```css
/* Target container by key */
div[class*="st-key-{key_name}"] { ... }

/* Sidebar widgets */
section[data-testid="stSidebar"] [data-testid="stExpander"] { ... }

/* Floating overlays */
div[class*="st-key-timeline_overlay"] { position: absolute; bottom: 20px; ... }
div[class*="st-key-map_search_overlay"] { position: absolute; top: 24px; ... }
div[class*="st-key-selected_vessel_overlay"] { position: absolute; right: 24px; ... }
```

### Vietnamese vessel registration

```python
# formatters.py
def mmsi_to_vessel_reg(mmsi: int) -> str:
    province = _VN_COASTAL_PROVINCES[mmsi % len(_VN_COASTAL_PROVINCES)]
    number = 90001 + (mmsi % 9999)
    return f"{province}-{number:05d}-TS"
```

Format: `QNg-95739-TS` (Thông tư 23/2018/TT-BNNPTNT). **Không bao giờ hiện raw MMSI trong UI.**

---

## 7. Business rules tóm tắt

```
is_fishing     = nav_status == 7  OR  activity_state == "suspected_fishing"
is_violation   = is_fishing AND h3_index IN RESTRICTED_ZONES
is_outside_zone = h3_index NOT IN WATER_CELLS  (luôn tính, tách biệt)
```

**Risk enum:** `normal` / `watch` / `warning` / `critical` — không dùng `low`.  
**H3 resolution:** 9 (~0.5 km hexagons). Seed files và `processor-py/config.py` phải khớp.

---

## 8. Pending backlog (TASK_BOARD.md)

| Task | File | Mô tả |
|------|------|-------|
| `scripts/generate_thesis_numbers.py` | new | Import benchmark + query profiler → output Markdown tables cho thesis |
| `docs/implementation/processor-py-state.md` | edit | Thêm LOG_LEVEL env var section |
| `scripts/test_formatters.py` | edit | Thêm ≥3 test cases cho `mmsi_to_vessel_reg()`, `vessel_display_name()`, `fmt_alert_mmsi()` |

---

## 9. Completion status

Tất cả 7 MVP completion criteria đều đã ✅:

| # | Criteria | Status |
|---|---------|--------|
| 1 | `is_violation` fishing-aware | ✅ |
| 2 | Scenario mode + evaluator readable (2367/2367, 100%) | ✅ |
| 3 | Risk enum clean (no `low`) | ✅ |
| 4 | Dashboard smoke pass | ✅ |
| 5 | No blockchain docs active | ✅ |
| 6 | Demo runbook exists (`DEMO_RUNBOOK.md`) | ✅ |
| 7 | Thesis can cite evaluator output | ✅ |

**→ Dự án ở trạng thái MVP Ready.** Các session tiếp theo là polish và thesis prep.

---

## 10. Lệnh khởi động nhanh

```bash
# Terminal 1 — Python processor (khởi động trước)
cd processor-py && python run_ingest.py

# Terminal 2 — Rust simulator (500 tàu)
cd sim-rust && VESSEL_COUNT=500 cargo run

# Terminal 3 — Dashboard
cd dashboard && streamlit run main.py

# Debug socket
cd processor-py && python debug_socket.py

# Demo readiness check
python scripts/run_demo_check.py

# Scenario evaluation
python scripts/run_all_scenarios.py
python scripts/evaluate_detector_scenarios.py \
    --db data/db/ocean_guard.db \
    --truth logs/ground-truth/ground_truth.jsonl
```
