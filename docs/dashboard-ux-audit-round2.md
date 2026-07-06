# Đánh giá UX/Hiệu năng Dashboard — Round 2 (sau đợt sửa)

> Tiếp nối `dashboard-ux-audit.md` (2026-06-09). Bản này đánh giá **trạng thái hiện tại** và tập trung vào các vấn đề còn lại owner nêu: **map reload**, sidebar còn "cho có", thiết kế lại notifications, bố cục, và đường nhận diện vùng biển VN.
> Góc nhìn: designer + data-eng, ưu tiên **performance** và **tối ưu**. Nguyên tắc: mỗi chức năng phải trả lời được *"user dùng nó để làm gì?"* — không thì cắt.
> Ngày: 2026-06-13.

---

## 0. Kết luận điều hành (TL;DR)

| # | Vấn đề | Mức độ | Hành động đề xuất |
|---|--------|--------|-------------------|
| 1 | **Map reload liên tục, giật, mất viewport** | 🔴 P0 | `st_autorefresh` toàn trang → `@st.fragment(run_every=...)` + render proto-ổn-định |
| 2 | Sidebar còn vài thứ "cho có" | 🟠 P1 | Cắt/gộp: Mật độ H3 (live), vessel-search 500-option, bộ đếm "Ngoài EEZ = 0" |
| 3 | Notifications là list phẳng, thiếu chi tiết | 🟠 P1 | Thiết kế lại thành **feed phân loại theo mức độ** + panel chi tiết |
| 4 | Trang "Lịch sử & Ngư trường" rời rạc | 🟡 P2 | Nâng thành **bảng drill-down** hoặc cắt |
| 5 | Thiếu đường nhận diện "vùng biển VN" rõ ràng | 🟡 P2 | Thêm **đường cơ sở (baseline)** làm tuyến tham chiếu nổi bật |

Tinh thần: dashboard hiện **đúng dữ liệu nhưng nhiễu thị giác** + vòng lặp reload phá trải nghiệm. Sửa reload trước — nó làm mọi thứ khác trông tệ hơn thực tế.

---

## 1. 🔴 Map reload liên tục — vấn đề lớn nhất

### 1.1 Nguyên nhân gốc

Có **3 nguồn rerun** cùng đập vào canvas WebGL của `st.pydeck_chart`:

1. **Auto-refresh toàn trang** — [main.py:267](dashboard/main.py#L267):
   ```python
   st_autorefresh(interval=60_000, key="ais_refresh")
   ```
   Đặt ở **top-level** → mỗi 60s **toàn bộ script chạy lại**: nạp lại CSS, dựng lại sidebar/overlay, **tái tạo `pdk.Deck(...)`** → deck.gl khởi tạo lại WebGL → bản đồ "nháy/reload", tiles basemap tải lại.

2. **Mọi control gọi `st.rerun()` toàn trang** (không `scope="fragment"`):
   - Đổi khu vực [vessel_panel.py:308](dashboard/vessel_panel.py#L308); Tìm tàu [vessel_panel.py:351](dashboard/vessel_panel.py#L351); Nút ↺ [sidebar.py:57](dashboard/sidebar.py#L57); checkbox layer [sidebar.py:207](dashboard/sidebar.py#L207).
   - `map_section` *đã* bọc `@st.fragment` ([main.py:53](dashboard/main.py#L53)) — tốt — **nhưng** fragment chỉ cô lập rerun *do widget bên trong nó*. Tất cả control nằm **ngoài** fragment ⇒ chúng ép full rerun ⇒ fragment vẽ lại theo.

3. **Viewport snap-back**: `pydeck` trong Streamlit **không trả lại** trạng thái pan/zoom. User kéo bản đồ → 60s sau autorefresh nổ → `initial_view_state` dựng lại từ `_vs` (giá trị cũ) → **giật về chỗ cũ**. Đây là cảm giác "khó chịu" nhất.

### 1.2 Các phương thức reload (xếp theo lợi ích/chi phí — áp dụng từng phần hoặc kết hợp)

#### ✅ Method 1 — Reload *một phần* bằng fragment-scoped timer (P0, lợi ích lớn nhất)
Bỏ `st_autorefresh` toàn trang, đưa timer **vào fragment**:
```python
@st.fragment(run_every="60s")     # chỉ fragment này tự chạy lại
def map_section(...):
    # nạp dữ liệu live Ở ĐÂY (data_loaders đã cache TTL nên rẻ)
```
→ **Chỉ vùng bản đồ** rerun theo timer; sidebar/CSS/overlay **đứng yên**, không nháy. Khác biệt user cảm nhận ngay.
*Lưu ý:* cụm metrics/cảnh báo cần cập nhật → tách **fragment nhỏ riêng** với `run_every` riêng, hoặc chỉ cập nhật khi user thao tác/bấm ↺.

#### ✅ Method 2 — Render *proto-ổn-định* (không vẽ lại khi data không đổi) (P0)
Cốt lõi Streamlit: **frontend chỉ cập nhật element khi proto serialize đổi.** Nếu timer nổ mà dữ liệu không đổi (`window_end` y hệt — `load_vessels_prepared` đã cache theo anchor này [data_loaders.py:98](dashboard/data_loaders.py#L98)), đảm bảo spec `Deck` **giống hệt byte-by-byte**:
- `initial_view_state` ổn định; thứ tự + nội dung `layers` ổn định; **không** key dựa `id()`/timestamp.
- Tính `frame_signature = hash(window_end, filters, selection, layer_toggles)`; không đổi → tái dùng đúng object `Deck` đã cache.

→ Proto giống hệt ⇒ deck.gl **không re-init** ⇒ **không nháy, không snap-back** (component không bị mount lại). Mảnh ghép khiến cảm giác "reload" biến mất ngay cả khi timer chạy.

#### ✅ Method 3 — Refresh thích ứng (P1)
Chỉ chạy timer khi data **thực sự live**. Dựa `live_staleness_minutes()` ([formatters.py:111](dashboard/formatters.py#L111)): stale > N phút → **dừng auto-refresh**, chuyển thủ công. Gợi ý nút **"🟢 Live ⟷ ⏸ Tạm dừng"** cho user kiểm soát nhịp vẽ.

#### ✅ Method 4 — Giữ viewport qua rerun (P1)
- **(a) nhẹ, khuyến nghị:** sau khi user tương tác, coi `_vs` là chân lý, **không tự reset** — chỉ đổi khi user chọn "Khu vực" mới. Kết hợp Method 2, trường hợp data-không-đổi sẽ hết snap-back.
- **(b) triệt để, tùy chọn:** đổi map sang component trả về view state (custom deck.gl / `streamlit-folium`). Nặng hơn — chỉ làm nếu cần sync chính xác.
Toggle **"Khóa bản đồ"** ([vessel_panel.py:354](dashboard/vessel_panel.py#L354)) là van cứu hộ tốt nhưng **quá nặng tay** (tắt hẳn kéo); sau Method 1+2 nên chỉ là phụ trợ.

#### ✅ Method 5 — Tách control khỏi full rerun (P2)
Giữ phần đầu script **thật rẻ** (mọi thứ đã cache ⇒ rerun < 100ms) + dùng `on_change` callback thay `st.rerun()` thủ công. Kết hợp Method 2, full rerun cũng không làm map nháy nếu proto map không đổi.

### 1.3 Tóm tắt chiến lược reload

| Loại reload | Khi nào | Công cụ |
|-------------|---------|---------|
| Một phần — chỉ map | Tick dữ liệu live | `@st.fragment(run_every)` (M1) |
| Không reload (no-op) | Timer nổ, data không đổi | Proto-ổn-định (M2) |
| Một phần — chỉ metrics/alerts | Cập nhật số liệu | Fragment riêng |
| Toàn trang (hiếm) | Đổi khu vực/khung giờ | `st.rerun()` + phần đầu rẻ + M2 |
| Thủ công | Bấm ↺ / bật Live | `_cache_bust` (đã có) |

---

## 2. Đánh giá phản biện Sidebar

Thứ tự: Tổng quan → Cảnh báo → Lớp bản đồ → Bộ lọc → Chú giải → Footer ([sidebar.py:26](dashboard/sidebar.py#L26)).

| Phần | Để làm gì? | Giá trị thực | Verdict |
|------|-----------|--------------|---------|
| **Tổng quan tàu cá** (4 metric) | Đèn báo tình trạng đội tàu | Cao | ✅ Giữ, cân nhắc làm hero KPI lớn hơn |
| Nút ↺ làm mới | Bust cache thủ công | TB (trùng auto-refresh) | ✅ Giữ, gắn vào toggle Live/Pause (M3) |
| **Cảnh báo** | Banner + gần đây + lịch sử | **Cao nhất** — lý do tồn tại VMS/IUU | ✅ Giữ, **thiết kế lại** (mục 4) |
| Lớp: Ranh giới & Vùng cấm | Bối cảnh pháp lý IUU | Cao | ✅ Giữ (đã gộp 1 toggle — tốt) |
| **Lớp: Mật độ H3** | Heatmap hex tàu đang đánh bắt (snapshot) | **Thấp** — ảnh tức thời, không phải mật độ theo thời gian; che marker/vùng cấm; nặng "khoe tech" | ⚠️ **Cắt khỏi live**, đưa sang trang Lịch sử (density-theo-thời-gian mới có nghĩa) |
| Lớp: Cảnh báo vào/ra vùng | Chấm sự kiện vượt biên (msg_type=99) | Cao cho IUU | ✅ Giữ; cân nhắc gộp khái niệm với "Cảnh báo" |
| **Bộ lọc: Trạng thái** | Radio lọc theo trạng thái | Cao | ✅ Giữ — **sửa bug** "Ngoài EEZ (0)" cứng [sidebar.py:217](dashboard/sidebar.py#L217) |
| Bộ lọc: Khung thời gian | 5/30/60/1440 phút | Cao | ✅ Giữ |
| **Chú giải** | Map màu | Cao | ✅ Giữ |
| **Footer kết nối** | Trạng thái DB + độ tươi | Cao — niềm tin "live thật" | ✅ Giữ |

**Vessel search 500 options** — [vessel_panel.py:312](dashboard/vessel_panel.py#L312) dựng list 500 option + dict mỗi full rerun, mỗi label gọi `status_label`. Nặng + khó dùng (cuộn 500 dòng). → Đổi sang **ô nhập biển số** (text filter) hoặc selectbox chỉ nạp khi gõ ≥ 2 ký tự; ưu tiên tàu vi phạm lên đầu.

---

## 3. Trang "Lịch sử & Ngư trường" — có cần không?

[pages/1_Lich_su_Ngu_truong.py](dashboard/pages/1_Lich_su_Ngu_truong.py): 4 KPI + bảng top tàu + bar chart, lọc Quý + loại tàu.

**Phản biện:** dữ liệu AIS 2024 tốt cho **luận văn** (chứng minh ETL thật), nhưng trang hiện **rời rạc** — vài KPI + 1 bảng + 1 chart, không kể được "câu chuyện". Owner thấy "không cần thiết" — đúng ở dạng này.

**Chọn 1:**
- **(A) Nâng thành bảng drill-down** (khuyến nghị, hợp ý "đổi thành bảng chi tiết hơn"): bảng top tàu click được → lộ trình/giờ đánh bắt theo tháng; thêm cột **% giờ trong vùng cấm**, **số ngày ngoài EEZ**. Đây mới là phân tích IUU có giá trị, và là nơi hợp lý cho **Mật độ H3** (mục 2).
- **(B) Cắt** nếu luận văn không cần. Nhưng dữ liệu + pipeline đã có ⇒ **(A) đáng giá hơn** cho phần bảo vệ.

> Không để nửa vời: hoặc nâng tầm, hoặc bỏ.

---

## 4. Thiết kế lại Thông báo (notifications)

Hiện trạng ([sidebar.py:149](dashboard/sidebar.py#L149)): banner "🔴 N vi phạm mới"/"✅"; "Vi phạm gần đây" (card title/tàu/tọa độ/mô tả/giờ + nút →, 📋); "Lịch sử (N tàu)" one-liner top 5 + "Xem toàn bộ" → modal.

**Phản biện:** **list phẳng**, trộn 2 mức (gần đây vs lịch sử) trong sidebar hẹp; chi tiết phải mở modal mới thấy. Owner muốn **nhiều chi tiết ngay tại chỗ**.

**Đề xuất — Feed cảnh báo phân loại theo mức độ:**
1. **Header severity** thay banner đơn: `🔴 Vi phạm: 3   🟠 Ngoài EEZ: 5   🟢 Bình thường` (badge bấm được để lọc nhanh).
2. **Card giàu thông tin** mỗi mục:
   - Dòng 1: `🚢 Biển số` + **badge loại** (Vùng cấm / Ngoài EEZ / Kết hợp) + **time-ago** ("2 phút trước").
   - Dòng 2: tọa độ + tốc độ + hướng.
   - Dòng 3: **lý do dạng người đọc** ("Đang đánh bắt trong Vịnh Bắc Bộ — vùng cấm IUU").
   - Hành động: `→ Trên bản đồ` · `📋 Hồ sơ` (giữ như cũ).
3. **Severity bằng màu viền** (đã có class `og-alert-item-red/orange` — tận dụng) + **mini-timeline** ("số lần vi phạm trong 24h").
4. **Tách "Lịch sử" khỏi sidebar** → panel/tab riêng (bảng đầy đủ, sort được); sidebar chỉ giữ **feed nóng** (≤ 5 mục).

> Modal chi tiết ([vessel_panel.py:51](dashboard/vessel_panel.py#L51)) đã tốt — giữ làm "hồ sơ đầy đủ". Sidebar chỉ là **triage feed**.

---

## 5. Bố cục & vị trí

| Quan sát | Đề xuất |
|----------|---------|
| Thanh search nổi trên map ([main.py:325](dashboard/main.py#L325)) chứa 500-option search → nặng | Gọn: Khu vực · ô tìm biển số · nút Khóa/Live |
| Panel chi tiết tàu ([vessel_panel.py:166](dashboard/vessel_panel.py#L166)) dài, nhiều expander | Ưu tiên Rủi ro + Vị trí + Lộ trình lên trên; "Đăng ký/Hành vi" vào expander (đã làm) — ổn |
| Sidebar nhiều expander mở mặc định → cuộn dài | Mở mặc định **Tổng quan + Cảnh báo**; Lớp/Bộ lọc/Chú giải đóng |
| Thứ tự ưu tiên thị giác | **KPI hero → Feed cảnh báo → controls thu gọn** |
| `styles.css` 928 dòng | Dọn class chết sau khi cắt H3/lịch sử |

---

## 6. Đường nhận diện "vùng biển Việt Nam"

Đã có **4 ranh giới** thật từ GeoPackage ([geo_layers.py:76](dashboard/geo_layers.py#L76)): EEZ 200nm (vàng), Lãnh hải 12nm (cyan), Tiếp giáp 24nm (xanh lá), Nội thủy (xanh dương) + nhãn "EEZ Việt Nam — 200 hải lý" ([main.py:128](dashboard/main.py#L128)).

**Owner muốn thêm 1 đường "chỉ về vùng biển VN".** Hai diễn giải:
- **(A) Đường cơ sở (baseline) — khuyến nghị:** đường nối các điểm cơ sở ven bờ, **gốc pháp lý** để đo 12/24/200nm. Rất hợp luận văn VMS/IUU + trực quan "đây là bờ biển VN". Thêm `PathLayer` đậm, màu riêng (đỏ-đô), nhãn "Đường cơ sở VN", bổ sung vào `BOUNDARY_LEGEND`.
- **(B) Đường viền VN nổi bật:** nếu chỉ cần một tuyến **dày, rõ** bao vùng biển VN — tăng `width`/độ đậm `eez_200nm` + màu tương phản.

→ Khuyến nghị **(A)**: vừa đẹp vừa đúng học thuật. Cần file đường cơ sở (hoặc dựng từ baseline points VN) → `build_geo_line_layer_styled(..., "baseline")` với style mới trong `_BOUNDARY_STYLES` ([layers.py:266](dashboard/layers.py#L266)).

---

## 7. Phát hiện hiệu năng

| Vị trí | Vấn đề | Đề xuất |
|--------|--------|---------|
| [main.py:267](dashboard/main.py#L267) | autorefresh toàn trang | → fragment run_every (M1) |
| [vessel_panel.py:312](dashboard/vessel_panel.py#L312) | dựng 500 option mỗi rerun | text-filter / lazy options |
| [sidebar.py:217](dashboard/sidebar.py#L217) | "Ngoài EEZ" đếm cứng = 0 | tính thật hoặc bỏ |
| [layers.py:45](dashboard/layers.py#L45) | `itertuples` build dict ~50 key × 500 | OK (đã cache theo `window_end`); chỉ tối ưu nếu rebuild thường xuyên |
| Layer mặc định bật | giữ tối thiểu để giảm tải WebGL |
| `styles.css` 928 dòng | CSS phình | dọn class chết sau refactor |

---

## 8. Roadmap ưu tiên

**P0 — Sửa cảm giác "reload" (làm trước):**
1. M1: `@st.fragment(run_every)` cho map + bỏ `st_autorefresh` toàn trang.
2. M2: render proto-ổn-định (frame signature).
3. M4(a): không tự reset viewport sau khi user tương tác.

**P1 — Dọn sidebar + notifications:**
4. Cắt **Mật độ H3** khỏi live (sang trang Lịch sử).
5. Sửa bug đếm "Ngoài EEZ".
6. Thiết kế lại **feed cảnh báo** (mục 4).
7. Vessel-search 500-option → text filter.
8. M3: toggle Live/Pause + refresh thích ứng.

**P2 — Chiều sâu + bối cảnh:**
9. Nâng trang "Lịch sử & Ngư trường" thành drill-down (hoặc cắt).
10. Thêm **đường cơ sở (baseline)** vùng biển VN.
11. Dọn CSS chết, sắp xếp lại thứ tự ưu tiên thị giác.

---

*Tài liệu này chỉ đánh giá & đề xuất, chưa sửa code. Khi bắt tay sửa, vào Plan Mode theo từng nhóm P0/P1/P2 (quy ước CLAUDE.md).*
