# Dashboard UX Audit — Ocean Guard
**Phân tích từ góc nhìn UI/UX Design + Owner Review**  
Ngày: 2026-06-09 | Phạm vi: `dashboard/sidebar.py`, `vessel_panel.py`, `main.py`, `layers.py`, `zones.py`, `state.py`

---

## Tóm tắt chẩn đoán

Dashboard hiện tại **không phải là xấu**, nhưng đang bị vấn đề lớn về **ưu tiên chức năng**. Nó giống dashboard kỹ thuật cho developer hơn là giao diện trực ca cho người dùng thật. Có nhiều phần "có vẻ nhiều chức năng" nhưng không trực tiếp giúp user trả lời **3 câu hỏi cốt lõi**:

> 1. **Tàu nào đang vi phạm?**
> 2. **Nó ở đâu, mức độ nghiêm trọng thế nào?**
> 3. **Tôi cần xem thêm gì để ra quyết định?**

Sidebar hiện đang gánh quá nhiều việc: tổng quan, cảnh báo, filter, refresh, map source, historical AIS, layer toggle, data health. Kết quả là phần quan trọng bị chôn, phần kỹ thuật lại lộ ra. Có 4 vấn đề cốt lõi:

1. **Information architecture sai** — chức năng quan trọng bị chôn vùi, chức năng phụ chiếm đất vàng.
2. **Leaking technical internals ra user interface** — kiểm ngư viên bị phơi bày với khái niệm kỹ thuật (H3 index, confidence score, cell count, trip ID, raw MMSI).
3. **Mode confusion** — Dashboard có 3 chế độ xem (Live / Timeline / AIS 2024) nhưng không có visual indicator rõ ràng đang ở chế độ nào, dễ khiến user tưởng hệ thống lỗi.
4. **Code/rules mismatch** — `RULES.md` và code đang mâu thuẫn nhau về status filter, gây technical debt.

---

## Phần I — Vấn đề Nghiêm trọng (P0 — Sửa ngay)

### P0-1: "Nguồn điểm bản đồ" bị chôn sai tab

**File:** `sidebar.py:192–214` / `state.py:87–95`

**Hiện trạng:**  
Control chọn chế độ xem bản đồ (`Live latest` / `Live timeline` / `AIS 2024 seed`) nằm trong **Tab 2 "Lịch sử & Ngư trường"** bên trong một `expander` đóng mặc định. Khi user ở Tab 1 (Live monitoring), họ không biết có thể chuyển chế độ xem.

**Hậu quả:**  
- User mở Tab 1 → click tàu → muốn xem lộ trình timeline → không biết phải sang Tab 2 → nhầm sang "Hiện lộ trình" (trail của tàu đang chọn) thay vì timeline mode.
- 2 khái niệm hoàn toàn khác nhau bị lẫn lộn: *trail của tàu đang chọn* và *timeline mode của bản đồ*.
- Khi user chuyển khỏi `Live latest`, tàu live có thể biến mất hoặc map thay đổi mode — không có indicator rõ → user nghĩ dashboard lỗi.

**Khuyến nghị:**  
Đưa mode selector ra overlay trên map (cùng dòng với Region + Search + Lock), hoặc đặt lên đầu sidebar. Không chôn trong tab lịch sử.

---

### P0-2: Layer controls bị chôn ở footer

**File:** `sidebar.py:316–339`

**Hiện trạng:**  
Checkbox bật/tắt layer bản đồ nằm **cuối sidebar**, sau 2 tab content, sau một `<hr>`, trong một `expander` đóng. Người dùng phải scroll xuống mới thấy.

Với dashboard bản đồ, layer controls là chức năng **cốt lõi** — user cần thấy nhanh: vùng cấm, ranh giới, H3 density, sự kiện vùng. Đặc biệt checkbox `"Vị trí tàu"` không nên tồn tại:

```python
# sidebar.py:318
st.checkbox("Vị trí tàu", key="layer_vessels")
```

Đây là hệ thống giám sát tàu. Cho phép tắt layer tàu giống cho phép tắt âm thanh của hệ thống cảnh báo cháy. Nếu user tắt nhầm → bản đồ trống → họ nghĩ hệ thống hỏng, không nghĩ mình đã tắt layer.

**Khuyến nghị:**  
- Vessel layer **luôn bật**, xóa checkbox này.  
- Đưa layer controls lên Tab 1, ngay sau Fleet Overview.  
- Chỉ cho toggle overlay phụ (H3, boundaries, zone events).

---

### P0-3: Code và RULES.md mâu thuẫn về status filter

**File:** `state.py:54–59` / `sidebar.py:173–176` / `context/RULES.md`

**Hiện trạng:**  
`RULES.md` ghi rằng status filter có đúng 3 option: `"Tất cả"`, `"Đang hoạt động"`, `"Cảnh báo"`. Nhưng `state.py` và `sidebar.py` hiện đang có **4 option**, bao gồm cả `"Vi phạm"`:

```python
# state.py:54–59
STATUS_FILTER_MAP: dict[str, list[str]] = {
    "Tất cả":         [],
    "Đang hoạt động": ["Underway", "Fishing"],
    "Cảnh báo":       ["Outside Zone"],   # chỉ ngoài EEZ, không bao gồm IUU
    "Vi phạm":        ["IUU Suspect"],    # option thứ 4, không có trong RULES.md
}
```

Ngoài ra, tên `"Cảnh báo"` chỉ map sang `Outside Zone` (không bao gồm IUU Suspect). User sẽ hiểu "Cảnh báo" = tất cả tình huống đáng ngờ, nhưng thực tế IUU Suspect bị lọc bởi "Vi phạm" — gây nhầm lẫn nghiêm trọng.

**Owner cần quyết định một trong hai:**

| Option | Filter options | Ghi chú |
|--------|---------------|---------|
| Giữ 3 option (theo RULES.md) | `Tất cả` / `Đang hoạt động` / `Cảnh báo` (= Outside Zone + IUU) | Đơn giản hơn, nhưng gộp 2 mức nghiêm trọng khác nhau |
| Nâng lên 4 option rõ nghĩa (theo code hiện tại) | `Tất cả` / `Đang hoạt động` / `Ngoài vùng EEZ` / `Vi phạm IUU` | Rõ hơn, phải cập nhật RULES.md |

Không nên để `"Cảnh báo"` với nghĩa mơ hồ hiện tại.

---

### P0-4: Sidebar render ngoài `render_sidebar()` gây mất thứ tự layout

**File:** `main.py:174–184`

**Hiện trạng:**  
Expander **"AIS 2024 — TÀU NỔI BẬT"** được render trực tiếp trong `main.py` *sau khi* `render_sidebar()` đã kết thúc. Streamlit append sidebar elements theo thứ tự call, nên section này xuất hiện **sau footer** (sau "Lớp phủ bản đồ" và "Tình trạng dữ liệu"), không phải trong Tab 2 nơi nó thuộc về.

```python
# main.py:174 — render ra ngoài render_sidebar(), phá vỡ layout
with st.sidebar.expander("AIS 2024 — TÀU NỔI BẬT", expanded=False):
```

Đây là **lỗi kiến trúc, không phải lỗi logic**. Section này thuộc về Tab 2, không thuộc về footer.

**Khuyến nghị:**  
Di chuyển "TÀU NỔI BẬT" vào `_render_historical_tab()` trong `sidebar.py`. Truyền `top_vessels` qua parameter của `render_sidebar()`.

---

## Phần II — Vấn đề Nghiêm trọng Trung bình (P1 — Ưu tiên cao)

### P1-1: Sidebar trộn các thao tác không cùng bản chất

**File:** `sidebar.py:171–188`

**Hiện trạng:**  
`"LỌC & TÙY CHỈNH"` chứa 3 thứ hoàn toàn khác nhau về bản chất:

```python
st.radio("Trạng thái tàu", ...)        # data filter — lọc cái gì hiển thị
st.button("↺ Làm mới", ...)            # manual trigger — force reload ngay
st.slider("Tự động làm mới (giây)", ...) # system behavior — bao lâu thì tự update
```

Ba việc này không có lý do gì để ở cùng nhau về mặt UX.

**Khuyến nghị:**  
- `"Bộ lọc tàu"` — chỉ chứa status filter radio.  
- Nút "Làm mới" → đặt cạnh timestamp "Dữ liệu gần nhất" trong Fleet Overview.  
- Auto-refresh slider → footer nhỏ cố định, hoặc system settings — đây là hành vi hệ thống, không phải thao tác người dùng.

---

### P1-2: "Tình trạng dữ liệu" — thông tin DevOps trong UI người dùng

**File:** `sidebar.py:460–495`

**Hiện trạng:**  
Footer "Tình trạng dữ liệu" hiển thị:
- Restricted-zone seed có rỗng không
- Maritime zone H3 có rỗng không  
- Thiếu boundary files nào
- Water mask seed có tồn tại không
- Dữ liệu live có cũ quá không

Người dùng vận hành **không sửa được** các file seeds hay boundary. Thông tin này chỉ hữu ích cho developer / demo operator.

**Khuyến nghị:**  
- Ẩn hoàn toàn phần seed/boundary check khỏi UI chính.  
- Chỉ hiện **một cảnh báo actionable duy nhất**: dữ liệu live cũ hơn 5 phút — dưới dạng banner nhỏ phía trên bản đồ thay vì ẩn trong footer.

---

### P1-3: Raw MMSI lộ ra UI — vi phạm rule "biển số VN"

**File:** `vessel_panel.py:45`, `layers.py:436,514`, `main.py:180`, `sidebar.py:353–359`

**Hiện trạng:**  
Nhiều chỗ vẫn hiển thị raw MMSI số nguyên thay vì biển số VN (`QNg-...-TS`):

```python
# vessel_panel.py:45
f"<p>MMSI {mmsi} · {_html.escape(status_text)}</p>"

# layers.py:436
f"Cảnh báo vùng — MMSI {int(r['mmsi'])}"

# layers.py:514
f"Lộ trình — MMSI {mmsi}"

# main.py:180
f"<span><b>{int(item['mmsi'])}</b></span>"  # AIS 2024 TÀU NỔI BẬT

# sidebar.py:353–359 — input "Lọc MMSI" nhận số nguyên MMSI trực tiếp
```

Nếu dự án đã chọn format biển số VN thì cần nhất quán. Raw MMSI nên là backend/debug only. Đặc biệt input "Lọc MMSI" trong sidebar bắt user nhập số 9 chữ số (`574000000–574999999`) — hoàn toàn không thân thiện.

**Khuyến nghị:**  
- Thay tất cả raw MMSI display bằng `mmsi_to_vessel_reg(mmsi)` (đã có sẵn trong `formatters.py`).  
- Input filter: cho phép nhập biển số VN format, không bắt nhập MMSI số nguyên.  
- Nếu cần debug: giữ MMSI trong tooltip/advanced section nhưng không hiển thị ở card chính.

---

### P1-4: "Số ô tối đa" / "Số điểm tối đa" — tham số kỹ thuật lộ ra UI

**File:** `sidebar.py:290–294, 361–365`

**Hiện trạng:**  
```python
st.select_slider("Số ô tối đa",    options=[1000, 3000, 8000, 15000, 30000], ...)
st.select_slider("Số điểm tối đa", options=[500, 1000, 3000, 8000, 15000], ...)
```

Người dùng không thể biết sự khác biệt thực tế giữa "3000 ô" và "8000 ô". Đây là **performance knob của developer** được expose thành user control.

Hậu quả thực tế:
- User chọn 30000 → browser chậm, không hiểu tại sao.
- User chọn 1000 → dữ liệu bị cắt, không biết mình đang xem thiếu.

**Khuyến nghị:**  
Ẩn hoàn toàn. Set cứng default hợp lý theo benchmark thực tế:

| Parameter | Default khuyến nghị | Lý do |
|-----------|--------------------|----|
| Historical cells | `8000` | Đủ chi tiết cho toàn Biển Đông, không lag browser |
| Timeline points | `3000` | Đủ cho vài tháng dữ liệu 1 tàu |
| Max points live | `1000` | Phù hợp 500 tàu demo |

Nếu cần điều chỉnh theo hardware: dùng auto-detection, không hỏi user.

---

## Phần III — Vấn đề Trung bình (P2 — Cải thiện UX)

### P2-1: Vessel Panel — quá nhiều technical fields

**File:** `vessel_panel.py:61–86`

| Field | Vấn đề | Quyết định |
|-------|--------|-----------|
| `H3` index | String như "872b59497ffffff" — vô nghĩa với người dùng | **Xóa** |
| `Mã chuyến` (trip_id) | Internal DB key | **Xóa** |
| `Điểm` (trip point count) | Không actionable | **Xóa** |
| `Tin cậy hành vi` (%) | ML confidence — gây confusion nếu không có ngưỡng nghiệp vụ | **Ẩn vào Advanced** |
| `Tin cậy vị trí` (%) | Tương tự | **Ẩn vào Advanced** |
| `Phương pháp vị trí` | Technical (GPS/dead reckoning) | **Ẩn vào Advanced** |
| `Hô hiệu` (call sign) | Hữu ích cho liên lạc radio | **Giữ** |
| `Chiều dài`, `Công suất`, `Dung tích` | Dữ liệu đăng ký — hữu ích | **Giữ** |
| `Mức rủi ro IUU` | Core value — hữu ích | **Giữ, làm nổi bật hơn** |
| `Lý do rủi ro` | Hữu ích để ra quyết định | **Giữ** |

**Đề xuất cấu trúc lại vessel panel:**
```
[Biển số / MMSI (debug only) / Trạng thái + Risk badge]
[Tốc độ | Hướng | Lat/Lon]
[Mức rủi ro IUU — nổi bật]
[Lý do rủi ro]
--- Thông tin đăng ký (collapsible) ---
[Loại tàu | Hô hiệu | Chiều dài | Công suất | Dung tích]
--- Phân tích hành vi (collapsible) ---
[Trạng thái vùng | Hành vi | Điểm đánh bắt]
[Buttons: 🗺 Lộ trình (toggle) | Bỏ chọn]
```

---

### P2-2: Không có visual indicator chế độ bản đồ đang active

**File:** `main.py:223–243`

Khi user chuyển sang "Live timeline" hoặc "AIS 2024 seed", toàn bộ tàu live biến mất. Không có badge, banner, hay indicator nào trên bản đồ cho biết "Bạn đang ở chế độ AIS 2024 — dữ liệu live bị ẩn".

**Khuyến nghị:**  
Thêm 1 badge nhỏ trên góc bản đồ khi không ở Live latest mode:

```
🕐 AIS 2024 Seed — [Q2 2024]
```

Chi phí implement: ~5 dòng CSS + 1 `st.markdown` conditional trong `main.py`.

---

### P2-3: 2 luồng AIS 2024 tách rời trong cùng Tab 2

**File:** `sidebar.py:192–311`

Tab 2 hiện có **2 luồng AIS 2024 riêng biệt** nhưng không rõ sự khác nhau:

1. **"Nguồn điểm bản đồ → AIS 2024 seed"**: Load timeline points, có slider thời gian, filter MMSI.
2. **"AIS 2024 — Ngư trường lịch sử"**: Load activity cells (ngư trường), filter theo quý/loại tàu.

Cả 2 đều dùng cùng nguồn data (AIS 2024 Parquet), nhưng visualize khác nhau. User không hiểu sự khác biệt → confused.

**Khuyến nghị:**  
Gộp vào 1 section "Lịch sử AIS 2024" với radio chọn chế độ visualize:
- `Ngư trường (heatmap)` — activity cells theo quý/loại tàu  
- `Lộ trình tàu (timeline)` — timeline points theo MMSI

---

### P2-4: "Hiện/Ẩn lộ trình" — 2 nút cho 1 toggle

**File:** `vessel_panel.py:127–135`

```python
col_track, col_hide, col_clear = st.columns(3)
# "Hiện lộ trình" | "Ẩn lộ trình" | "Bỏ chọn"
```

2 nút riêng thay vì 1 toggle. State "trail đang hiện hay ẩn" đã có trong session state — không cần 2 nút.

**Khuyến nghị:** 1 toggle: `🗺 Lộ trình` (on/off). Giải phóng 1 cột trong button row.

---

### P2-5: Fleet metrics — thứ tự ưu tiên sai

**File:** `sidebar.py:65–73`

```
[Tổng số tàu] [Đang hoạt động]   ← ít quan trọng nhất lại ở vị trí scan đầu
[Đang khai thác] [Vi phạm]       ← quan trọng nhất lại ở hàng dưới
```

User scan theo Z-pattern: top-left là điểm nhìn đầu tiên. Trong VMS chống IUU, "Vi phạm" phải ở top-left.

**Khuyến nghị:**
```
[Vi phạm] [Nghi vấn IUU]        ← action-critical metrics
[Đang đánh bắt] [Tổng tàu]     ← context metrics
[Dữ liệu gần nhất: ... | ↺ Làm mới]
```

---

### P2-6: Quarter preset default = "Custom" thay vì quý hiện tại

**File:** `sidebar.py:251–278` / `state.py:80`

Default `hist_quarter = "Custom"` → user thấy date picker phức tạp ngay lập tức. 90% use case là "Xem Q1" hoặc "Xem Q2".

**Khuyến nghị:** Default = quý hiện tại (hoặc Q4 nếu data chỉ có 2024). User thấy preset ngay, không cần tương tác với date picker.

---

## Phần IV — Vấn đề Nhỏ (P3 — Refinement)

### P3-1: Region "Trung du & Miền núi phía Bắc" — tên sai context

**File:** `state.py:28–30`

"Trung du & Miền núi phía Bắc" là tên phân vùng địa lý hành chính nội địa. Trong hệ thống giám sát **biển**, tên này gây confusion. Nội dung zoom đến Quảng Ninh — bờ biển.

**Khuyến nghị:** Đổi thành `"Vịnh Hạ Long — Quảng Ninh"`.

---

### P3-2: `load_live_zone_events` được gọi 2 lần với cùng key

**File:** `main.py:94–97, 248–250`

```python
# Lần 1 — main.py:94
alert_data = { "zone_events": [... load_live_zone_events(_bust) ...] }
# Lần 2 — main.py:248
_ze_records = load_live_zone_events(_bust)
```

Double call với cùng `_bust` key. Cần verify cache behavior của `load_live_zone_events`. Nếu không có `@st.cache_data`, đây là double DB query mỗi rerun.

**Khuyến nghị:** Gán kết quả lần 1 vào biến, tái sử dụng cho lần 2.

---

## Phần V — Chức năng nên XÓA hoặc ẨN

| Chức năng | Lý do | Quyết định |
|-----------|-------|-----------|
| Checkbox `"Vị trí tàu"` | Core feature của VMS — không nên toggle | **Xóa, luôn bật** |
| `"Số ô tối đa"` slider | Performance knob, không phải user decision | **Xóa, hardcode 8000** |
| `"Số điểm tối đa"` slider | Tương tự | **Xóa, hardcode 3000** |
| `"Tình trạng dữ liệu"` seed checks | DevOps concern, không actionable | **Ẩn, chỉ giữ staleness warning** |
| Field `H3 index` trong vessel panel | Kỹ thuật thuần, vô nghĩa | **Xóa** |
| Field `Mã chuyến` (trip_id) | Internal DB key | **Xóa** |
| Field `Điểm` (trip points) | Không actionable | **Xóa** |
| `Tin cậy hành vi / vị trí` % | Gây confusion nếu không có ngưỡng rõ | **Ẩn vào Advanced** |
| `Phương pháp vị trí` | Technical field | **Ẩn vào Advanced** |
| Raw MMSI hiển thị trong card/tooltip | Rule đã chọn biển số VN | **Thay bằng vessel_reg** |
| `alert_data["violations"]`, `["outside_zone"]`, `["zone_events"]` | "Legacy keys" theo comment trong code, không dùng trong UI | **Xóa khỏi computation** |
| `"AIS 2024 — TÀU NỔI BẬT"` render từ `main.py` | Sai ownership/layout | **Chuyển vào `_render_historical_tab()`** |

---

## Phần VI — Chức năng nên GIỮ (và lý do)

| Chức năng | Lý do giữ |
|-----------|----------|
| Alert bell + recent alerts | Giá trị trực tiếp: user biết ngay có vi phạm mới trong 3 phút |
| Fleet summary (cải tiến thứ tự) | Cần — nhưng phải ưu tiên "Vi phạm" lên trước |
| Restricted zones + boundary lines | Cốt lõi để giải thích *vì sao* tàu vi phạm |
| Selected vessel detail (bỏ technical noise) | Rất cần cho quyết định hành động |
| Vessel trail (lộ trình) | Cần cho điều tra hành vi nghi ngờ |
| AIS 2024 historical | Có giá trị cho demo/thesis — nhưng phải tách rõ khỏi live monitoring |
| Zone event alerts (msg_type=99) | Cần — phát hiện tàu vượt biên thời gian thực |
| Region selector + vessel search | Tốt, giữ nguyên |
| Lock viewport toggle | Hữu ích khi trực ca theo dõi 1 khu vực |

---

## Phần VII — Performance-first: Defaults quan trọng hơn Options

Hiện code đã có một quyết định tốt: restricted zones được coarsen từ H3 res-9 xuống res-7 để tránh WebSocket quá lớn (`config.py:148`). Đây là đúng hướng.

Nhưng UI vẫn cho user chọn `30000 cells` hoặc `15000 points`. Đây là kiểu option dễ phá performance. Với dashboard monitoring, **đặt default hợp lý quan trọng hơn cho user nhiều lựa chọn**:

```
Historical cells:   3000–8000   (đủ chi tiết Biển Đông, không lag)
Timeline points:    1000–3000   (đủ vài tháng dữ liệu 1 tàu)
Live markers:       ≤1000       (phù hợp 500 tàu demo, 24 GB RAM)
```

Ngoài ra, **chỉ query/load khi user chủ động bấm "Tải"** — không auto-load historical nặng khi đang ở live mode. Code hiện tại đã có logic này (`btn_load_map_source`), nhưng historical activity layer lại load **tự động** mỗi rerun khi `layer_historical = True`:

```python
# main.py:161–169 — load nặng mỗi rerun khi layer bật
if st.session_state.get("layer_historical"):
    historical_activity = load_historical_activity(...)
    top_vessels = load_historical_top_vessels(...)
```

Nếu `load_historical_activity` không có cache đủ mạnh, đây là query nặng chạy liên tục theo `autorefresh_secs`.

---

## Phần VIII — Đề xuất Cấu trúc Sidebar Mới

### Trước (hiện tại):
```
Tab 1: Giám sát Live
  └─ [Tổng quan tàu cá] expander (expanded)  ← thứ tự metric sai
  └─ [🔔 Bell notification]
  └─ [LỌC & TÙY CHỈNH] expander              ← trộn filter + refresh + auto-refresh
       ├─ Radio: Trạng thái tàu
       ├─ Nút: ↺ Làm mới  
       └─ Slider: Tự động làm mới

Tab 2: Lịch sử & Ngư trường
  └─ [Nguồn điểm bản đồ] expander            ← map-level control bị chôn trong tab lịch sử
  └─ <hr>
  └─ AIS 2024 section (2 luồng tách rời, gây confusion)
  
Footer (luôn hiện):
  └─ <hr>
  └─ [Lớp phủ bản đồ] expander              ← CORE control bị đẩy xuống đáy
  └─ [Tình trạng dữ liệu] expander           ← DevOps info trong user UI

(+ "TÀU NỔI BẬT" render NGOÀI render_sidebar() → xuất hiện sau footer)
```

### Sau (đề xuất):
```
[MODE INDICATOR] — nhỏ, sticky trên đỉnh khi không ở Live latest
  e.g., "🕐 AIS 2024 Seed — Q2 2024"

Tab 1: Giám sát Live
  └─ [🔔 Cảnh báo] — nổi bật, không ẩn trong popover nếu có vi phạm
  └─ [Tổng quan] expander (expanded)
       ├─ [Vi phạm] [Nghi vấn IUU]     ← action metrics — top-left
       ├─ [Đang đánh bắt] [Tổng tàu]  ← context metrics
       └─ Dữ liệu gần nhất: ... | [↺ Làm mới]
  └─ [Lớp bản đồ] — compacts, luôn visible
       ├─ ☑ Ranh giới & Vùng cấm  
       ├─ ☐ H3 Mật độ
       └─ ☑ Sự kiện vùng
       (Vị trí tàu — luôn bật, không toggle)
  └─ [Bộ lọc tàu] expander (collapsed)
       └─ Tất cả / Đang hoạt động / Ngoài vùng EEZ / Vi phạm IUU

Tab 2: Lịch sử AIS 2024
  └─ Radio: Ngư trường | Lộ trình tàu
  └─ [Bộ lọc: thời gian (Q preset) + loại tàu]
  └─ [Thống kê tổng hợp]
  └─ [Tàu nổi bật] — TRONG tab này
  └─ [Tải dữ liệu] — explicit action, không auto-load

Footer:
  └─ Auto-refresh: [120s ▾] — nhỏ, không chiếm đất
  └─ [⚠ Dữ liệu cũ X phút] — chỉ hiện khi stale > 5 phút
```

---

## Bảng Tổng hợp Ưu tiên

| ID | Mô tả | Tác động | Effort | Priority |
|----|-------|---------|--------|---------|
| P0-1 | Map source selector bị chôn sai Tab 2 | Cao | Trung | **P0** |
| P0-2 | Layer controls bị chôn xuống footer | Cao | Thấp | **P0** |
| P0-3 | Code/RULES.md mâu thuẫn về status filter | Trung | Thấp | **P0** |
| P0-4 | "TÀU NỔI BẬT" render ngoài render_sidebar() | Trung | Thấp | **P0** |
| P1-1 | Sidebar trộn filter + refresh + auto-refresh | Trung | Thấp | **P1** |
| P1-2 | "Tình trạng dữ liệu" chứa thông tin DevOps | Trung | Thấp | **P1** |
| P1-3 | Raw MMSI lộ ra UI, vi phạm rule biển số VN | Trung | Trung | **P1** |
| P1-4 | Checkbox "Vị trí tàu" có thể tắt core feature | Cao | Thấp | **P1** |
| P1-5 | "Số ô/điểm tối đa" slider lộ technical param | Thấp | Thấp | **P1** |
| P2-1 | Vessel panel quá nhiều technical fields | Trung | Trung | **P2** |
| P2-2 | Không có mode indicator khi rời Live latest | Trung | Thấp | **P2** |
| P2-3 | 2 luồng AIS 2024 tách rời gây confusion | Trung | Cao | **P2** |
| P2-4 | "Hiện/Ẩn lộ trình" = 2 nút thay vì 1 toggle | Thấp | Thấp | **P2** |
| P2-5 | Fleet metric thứ tự — Vi phạm không ở top-left | Thấp | Thấp | **P2** |
| P2-6 | Quarter default = "Custom" thay vì quý preset | Thấp | Thấp | **P2** |
| P3-1 | Region "Trung du & Miền núi" tên sai context biển | Thấp | Thấp | **P3** |
| P3-2 | `load_live_zone_events` gọi 2 lần cùng key | Thấp | Thấp | **P3** |
| P3-3 | Historical activity auto-load mỗi rerun khi layer bật | Thấp | Trung | **P3** |

---

## Nguyên tắc Thiết kế cho VMS (áp dụng cho dự án này)

1. **Operator-first, not developer-first**: Mọi field hiển thị phải trả lời được câu hỏi "người trực ca làm gì với thông tin này?". Nếu không có hành động cụ thể → ẩn.

2. **Progressive disclosure**: Thông tin cơ bản (vi phạm, vị trí, tốc độ) hiển thị ngay. Thông tin kỹ thuật (H3, confidence, trip ID) nằm trong section "Advanced" collapsed.

3. **State should be obvious**: Khi dashboard đang ở chế độ AIS 2024 (không live), phải có indicator rõ ràng. User không nên phải "đoán" tại sao bản đồ khác bình thường.

4. **Never hide the core value**: Layer "Vị trí tàu" là lý do hệ thống tồn tại — không toggle-able.

5. **Performance knobs belong in settings, not main UI**: Cell count, point limits là cài đặt kỹ thuật. Đặt default hợp lý một lần theo benchmark, không hỏi user mỗi lần dùng.

6. **Nhất quán với rule đã chọn**: Nếu đã quyết định dùng biển số VN thay raw MMSI → áp dụng toàn bộ codebase, không để lẫn lộn.

---

*Audit tổng hợp từ: code review + owner direct evaluation — 2026-06-09*

---

# Audit Bổ sung — 2026-06-10
> Phân tích chuyên sâu theo yêu cầu review session thứ 2. Tập trung vào:  
> (1) Map reload liên tục, (2) Selection state reset, (3) Tab Lịch sử, (4) Notification redesign, (5) Ranh giới biển Việt Nam.

---

## Vấn đề Tân thêm #1 — Map Reload Toàn trang khi Click Tàu

### Root Cause (kỹ thuật chính xác)

```python
# main.py:342–347
chart = st.pydeck_chart(
    deck,
    on_select="rerun",        # ← CỐT LÕI VẤN ĐỀ
    selection_mode="single-object",
)
```

`on_select="rerun"` buộc Streamlit chạy lại **toàn bộ script từ dòng 1** mỗi khi click bất kỳ object nào trên map. Điều này có nghĩa:
- Tải lại 8 `@st.cache_data` calls (dù hit cache, eval function signature vẫn xảy ra)
- Re-build toàn bộ ~15 pydeck Layer objects từ đầu
- `st.pydeck_chart` nhận deck mới → gửi toàn bộ layer data qua WebSocket → map "nháy/reload"
- `render_sidebar()` chạy lại → mọi widget trong sidebar reset về curent state

**Vấn đề thứ cấp — selection bị reset sau click:**
```python
# main.py:356–359
if st.session_state.get("selected_mmsi") != clicked_mmsi:
    st.session_state["selected_mmsi"] = clicked_mmsi
    st.session_state["_request_disable_track"] = True
    st.session_state.pop("view_override", None)   # ← pop này xóa viewport đã lưu
    st.rerun()
```

Sau rerun:
1. `view_override` đã bị pop → không có override → map dùng `_vs` (viewport cuối)
2. Nhưng `_vs` chưa được cập nhật trước khi rerun → map nhảy về vị trí cũ
3. `_request_disable_track = True` → trail bị tắt trong lần rerun tiếp theo → trail mất

### Ba phương án reload (phân tích đầy đủ)

#### Phương án A — `@st.fragment` ⭐ Khuyến nghị

Streamlit 1.37+ hỗ trợ `@st.fragment` cho phép một hàm rerun **độc lập**, không kéo theo toàn bộ script.

```python
# main.py — cách implement
@st.fragment
def map_and_panel(vessels, arrow_data, zone_event_points, trail_path, trail_points,
                  sel_vessel_data, deck_params):
    """Fragment này rerun độc lập khi click map — sidebar không bị rebuild."""
    chart = st.pydeck_chart(
        _build_deck(deck_params),
        on_select="rerun",
        selection_mode="single-object",
    )
    # Xử lý selection bên trong fragment
    sel_objects = chart.selection.objects if chart and chart.selection else {}
    hits = sel_objects.get("vessels", [])
    if hits:
        clicked_mmsi = hits[0].get("mmsi")
        if st.session_state.get("selected_mmsi") != clicked_mmsi:
            st.session_state["selected_mmsi"] = clicked_mmsi
            st.rerun(scope="fragment")  # ← chỉ rerun fragment, không rerun toàn page
    render_selected_vessel_overlay(sel_vessel_data)

# Gọi fragment sau render_sidebar()
map_and_panel(vessels, arrow_data, ...)
```

**Kết quả:** Click tàu → chỉ map + vessel panel rerun. Sidebar, fleet metrics, alerts hoàn toàn không bị rebuild.

**Pro:** Minimal refactor, sidebar stable.  
**Con:** Deck object phải được build bên trong hoặc được truyền vào fragment. Cần refactor `_build_deck()` thành hàm thuần.

---

#### Phương án B — Guard clause, không rerun khi click lại tàu đang chọn

Chi phí thấp nhất, giải quyết 50% khó chịu:

```python
# main.py — thay đoạn xử lý click hiện tại
sel_objects = chart.selection.objects if chart and chart.selection else {}
hits = sel_objects.get("vessels", [])
if hits:
    clicked_mmsi = hits[0].get("mmsi")
    current = st.session_state.get("selected_mmsi")
    if current == clicked_mmsi:
        pass  # ← KHÔNG rerun khi click lại tàu đang chọn → map không flash
    else:
        st.session_state["selected_mmsi"] = clicked_mmsi
        st.session_state["_request_disable_track"] = True
        # KHÔNG pop view_override — để viewport giữ nguyên
        st.rerun()
```

**Kết quả:** Click tàu mới → vẫn flash 1 lần (acceptable). Click lại tàu đang chọn → không flash.

---

#### Phương án C — `st.query_params` + Partial state (phức tạp, long-term)

Lưu `selected_mmsi` vào URL params thay session state. Kết hợp với fragment. Map không reload khi panel thay đổi.

```python
st.query_params["mmsi"] = str(clicked_mmsi)
# Fragment đọc từ query_params thay vì session_state
```

**Pro:** URL shareable, map cực kỳ ổn định.  
**Con:** Refactor lớn (~4 files), URL thay đổi khi click.

---

### Fix View Reset ngay lập tức (không cần refactor lớn)

```python
# main.py — BỎ dòng này:
st.session_state.pop("view_override", None)   # ← XÓA DÒNG NÀY

# THAY BẰNG: viewport tự maintain qua _vs, không cần pop
# _vs được save cuối mỗi rerun → rerun sau sẽ dùng viewport đúng
```

---

## Vấn đề Tân thêm #2 — Tab "Lịch sử & Ngư trường": Redesign

### Chẩn đoán hiện trạng

```python
# sidebar.py:200
if not st.session_state.get("layer_historical"):
    return   # ← Tab TRỐNG khi layer chưa bật
```

**Khi `layer_historical = False`:** User switch sang tab → thấy title "AIS 2024 — Ngư trường lịch sử" + auto-refresh slider. Không có content, không có CTA, không giải thích tại sao trống.

**Khi `layer_historical = True`:** Hiện quarter picker + date filter + 4 metrics + top 5 tàu. Content này hữu ích nhưng:
- Quarter picker Q1–Q4 VÀ date_input tồn tại song song — 2 control cùng mục đích
- Top 5 tàu bị chôn vùi dưới 3 tầng filter
- Không có CTA để click vào tàu trong top 5 → navigate đến tàu đó trên bản đồ

### Ba options (đánh giá từng cái):

#### Option A — Xóa tab, chuyển ra Streamlit Multipage ✅ Khuyến nghị cho thesis demo

```python
# pages/fishing_grounds.py — page riêng
# Sidebar chỉ còn 1 tab "Giám sát Live" — clean, không confusion
```

**Verdict:** Đây là lựa chọn đúng về UX. "Giám sát Live" và "Phân tích lịch sử AIS 2024" là 2 chức năng khác nhau hoàn toàn về mục đích và người dùng. Không nên cùng sidebar.

**Tradeoff:** Cần tạo file `pages/` mới, navbar Streamlit sẽ xuất hiện. Đơn giản với `st.navigation()`.

#### Option B — Giữ tab, đổi thành "Danh sách tàu" (Vessel Directory)

Tab 2 trở thành searchable list tất cả tàu (không chỉ top 5), có status badges, click để focus trên bản đồ.

```
Tab 2: Danh sách tàu
├─ [Search: biển số / MMSI]
├─ [Filter: trạng thái / loại tàu]
├─ Danh sách: ĐNa-93927-TS [🔴 Nghi vấn IUU] 9.4kn [Focus]
│             QNg-12345-TS [🟠 Đánh bắt] 4.2kn [Focus]
│             ...
└─ (Thay thế "Ngư trường AIS 2024" — feature đó ra page riêng)
```

**Verdict:** Sidebar tab 2 trở nên thực sự hữu ích hàng ngày. AIS 2024 historical vẫn cần xử lý riêng.

#### Option C — Collapse, thêm CTA explicit

Giữ nguyên tab nhưng luôn hiển thị content (bỏ early return), thêm nút "Bật lớp ngư trường" nổi bật.

```python
if not st.session_state.get("layer_historical"):
    st.info("Bật lớp 'Ngư trường AIS 2024' ở Tab Giám sát Live để xem dữ liệu.")
    if st.button("🗺 Bật ngay"):
        st.session_state["layer_historical"] = True
        st.rerun()
    return
```

**Verdict:** Quick fix nhưng vẫn là workaround cho bad UX. Coupling `layer_historical` checkbox ↔ tab content vẫn còn.

---

## Vấn đề Tân thêm #3 — Hệ thống Thông báo: Redesign Chi tiết

### Vấn đề hiện tại

```python
# sidebar.py:137
with st.popover(badge, use_container_width=True):
    # Alert cards bên trong popover
```

**3 tầng nesting để xem lịch sử:**
1. Click button "🔔 1 vi phạm mới" → popover mở
2. Scroll qua recent alerts
3. Click expander "📋 Lịch sử (75 cảnh báo)" → nested expander mở
4. Scroll qua compact cards

Compact card chỉ có: `[Tên tàu] · [Loại vi phạm]` + timestamp. Thiếu:
- Tọa độ / vị trí khu vực
- Nút để focus tàu trên bản đồ (action button)
- Màu badge phân biệt mức nghiêm trọng

### Đề xuất Redesign — 3 tầng hiển thị

#### Tầng 1: Inline indicator (luôn hiện, không click)

```
┌─────────────────────────────────────┐
│ 🔴 1 Vi phạm mới trong 3 phút qua   │  ← inline div, không là button
│ 🟠 3 Tàu ngoài vùng EEZ            │  ← chỉ hiện khi có
└─────────────────────────────────────┘
```

Dùng `st.markdown` với CSS class `og-alert-banner`, không là popover.

#### Tầng 2: Recent alerts (expandable, mở mặc định khi có vi phạm)

```python
# Thay popover bằng expander mở sẵn khi có recent alerts
with st.expander("Vi phạm gần đây", expanded=bool(recent)):
    for row in recent:
        _render_alert_card_v2(row)  # card đầy đủ
```

Alert card v2 cần có:
```
┌─────────────────────────────────────┐
│ 🔴 ĐNa-93927-TS                [→] │  ← [→] = click focus tàu trên bản đồ
│ Tàu ra ngoài vùng khai thác EEZ     │
│ Tốc độ: 9.4 kn · 10°32'N 108°14'E │
│ 2026-06-10 05:33:13                 │
└─────────────────────────────────────┘
```

Click `[→]` → set `selected_mmsi` + `view_override` → map focus về tàu đó.

#### Tầng 3: Alert History — Modal hoặc Page riêng

Bỏ nested expander trong popover. Thay bằng:
```python
if st.button("📋 Xem toàn bộ lịch sử (75 cảnh báo)"):
    st.session_state["show_alert_history"] = True
```

Render `st.dialog` (Streamlit 1.37+) hoặc dùng `st.data_editor` với full table trong dialog.

---

## Vấn đề Tân thêm #4 — Đường Ranh giới Biển Việt Nam

### Hiện trạng

4 boundary layers đã có trong `main.py:239–249`:
- `eez_200nm` → EEZ 200 hải lý
- `territorial_12nm` → Lãnh hải 12 hải lý
- `contiguous_24nm` → Vùng tiếp giáp 24 hải lý
- `internal_waters` → Nội thủy

Tất cả đều dùng `build_geo_line_layer()` → `PathLayer` với cùng style (`get_width=1200`, `width_min_pixels=1`, `width_max_pixels=3`).

**Vấn đề:** Các đường boundary trông giống nhau. Trên nền Carto Positron màu xám nhạt, đường EEZ 200nm màu vàng nhạt (`[240, 200, 40, 180]`) gần như vô hình ở zoom < 6.

### Đề xuất: Phân biệt visual từng loại ranh giới

```python
# layers.py — thêm hàm build_boundary_layer_styled()
def build_boundary_layer_styled(paths, layer_id, style="eez"):
    BOUNDARY_STYLES = {
        "eez": {
            "get_color": [240, 180, 0, 220],    # vàng đậm — dễ nhận
            "get_width": 2000,
            "width_min_pixels": 2,
            "width_max_pixels": 4,
        },
        "territorial": {
            "get_color": [0, 160, 200, 200],    # cyan xanh
            "get_width": 1400,
            "width_min_pixels": 1,
            "width_max_pixels": 3,
        },
        "contiguous": {
            "get_color": [80, 200, 120, 160],   # xanh lá mờ hơn
            "get_width": 1000,
            "width_min_pixels": 1,
            "width_max_pixels": 2,
        },
        "internal": {
            "get_color": [100, 180, 255, 140],  # xanh nhạt
            "get_width": 800,
            "width_min_pixels": 1,
            "width_max_pixels": 2,
        },
    }
    ...
```

### Thêm đường coastal baseline (đường bờ / đường cơ sở)

Nếu có file GeoPackage đường cơ sở VN (Vietnam baseline), render riêng với style đậm:
```python
"baseline": {
    "get_color": [20, 90, 200, 240],   # xanh hải quân đậm
    "get_width": 2500,
    "width_min_pixels": 2,
    "width_max_pixels": 5,
}
```

Nếu chưa có file baseline, có thể dùng đường `internal_waters` (nội thủy) với style đậm hơn để đại diện cho đường bờ biển VN — visual đủ để trình bày thesis.

### Thêm TextLayer nhãn "EEZ Việt Nam"

```python
# Thêm vào map_layers
pdk.Layer(
    "TextLayer",
    data=[{"text": "EEZ Việt Nam (200 hải lý)", "lon": 112.5, "lat": 16.0}],
    get_position="[lon, lat]",
    get_text="text",
    get_size=12,
    get_color=[180, 140, 0, 200],
    font_family="monospace",
    pickable=False,
)
```

---

## Tóm tắt Action Items Bổ sung (2026-06-10)

| # | Action | File | Effort | Priority |
|---|--------|------|--------|---------|
| A1 | Wrap map + panel trong `@st.fragment` | `main.py` | 2h | 🔴 P0 |
| A2 | Bỏ `pop("view_override")` khi click tàu | `main.py:358` | 5 phút | 🔴 P0 |
| A3 | Guard: không `st.rerun()` khi click lại tàu đang chọn | `main.py:354` | 10 phút | 🔴 P0 |
| A4 | Redesign alerts: bỏ popover → inline expander + action button | `sidebar.py` | 3h | 🟠 P1 |
| A5 | Tab Lịch sử: Option A (page riêng) hoặc Option B (vessel list) | `sidebar.py` | 4h | 🟠 P1 |
| A6 | Alert card: thêm tọa độ + nút focus tàu | `sidebar.py` | 1h | 🟠 P1 |
| A7 | Boundary styles phân biệt theo loại | `layers.py` | 1h | 🟡 P2 |
| A8 | EEZ line tăng contrast (color + width) | `main.py:239–249` | 30 phút | 🟡 P2 |
| A9 | TextLayer nhãn "EEZ Việt Nam" trên bản đồ | `main.py` | 30 phút | 🟡 P2 |
| A10 | Tab Lịch sử: bỏ duplicate quarter/date picker | `sidebar.py` | 30 phút | 🟡 P2 |

---

*Audit bổ sung: 2026-06-10 — review session 2*
