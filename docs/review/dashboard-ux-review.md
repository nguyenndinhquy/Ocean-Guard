# Đánh giá UX & Hiệu năng — Dashboard Ocean Guard

> **Ngày review:** 2026-06-12
> **Phạm vi:** `dashboard/` — trọng tâm `sidebar.py`, `layers.py`, `zones.py`, `main.py`, `queries.py`, `data_loaders.py`, `state.py`, `config.py`, `vessel_panel.py`, `pages/1_Lich_su_Ngu_truong.py`
> **Phương pháp:** đọc 100% code + grep xác minh từng chức năng có thực sự được gọi/render hay không. Mọi kết luận "chết" bên dưới đều đã verify bằng cross-reference, không đoán.

---

## 1. Verdict tổng quan

Kiến trúc nền tốt: `load_live_dashboard_bundle` dùng single-connection + single-anchor là đúng bài, `st.fragment` cho map là quyết định chuẩn, jitter marker bằng golden angle là chi tiết tinh tế. **Nhưng** lớp UI phía trên đang mắc 3 bệnh kinh điển của dashboard sinh viên/demo:

1. **Chức năng trưng bày** — checkbox không nối dây, legend viết xong không render, time-window có config nhưng không có widget. Người dùng bấm mà không có gì xảy ra = mất niềm tin vào toàn bộ sản phẩm.
2. **Sidebar quá tải widget** — phần "Lịch sử cảnh báo" render tới **~450 Streamlit element** (75 thẻ × 3 cột × 2 nút) **mỗi lần rerun**, mà rerun xảy ra mỗi 30–300 giây do autorefresh. Đây là điểm nghẽn DOM lớn nhất của trang.
3. **Code chết tích tụ** — ~700 dòng (8 hàm queries, 7 hàm layers, 1 nhóm constants, ~10 session-state keys) là tàn dư của feature timeline đã gỡ. Chưa kể **2 query DuckDB chạy mỗi refresh để nuôi dữ liệu không ai hiển thị**.

Nguyên tắc xuyên suốt của bản review này: **một chức năng chỉ đáng tồn tại nếu trả lời được "người giám sát IUU dùng nó để ra quyết định gì?"** Không trả lời được → xóa.

---

## 2. Chức năng CHẾT / không hiển thị (đã verify)

| # | Hạng mục | Vị trí | Bằng chứng | Phán quyết |
|---|----------|--------|------------|------------|
| 2.1 | Checkbox **"Ngư trường AIS 2024"** | `sidebar.py:230` | Key `layer_historical` chỉ được set tại `state.py:74` và checkbox này. **Không một dòng nào trong `main.py` đọc nó.** Tick/untick → không có gì đổi trên bản đồ. | **XÓA ngay.** Đây chính xác là loại "nhìn cho có". Tính năng đã chuyển sang trang riêng rồi thì control phải đi theo. |
| 2.2 | **Chú giải màu (legend)** | `zones.py:67` (`LEGEND`) | Dict được viết với comment "Legend cho sidebar" nhưng **chưa bao giờ được import**. Hệ quả: bản đồ đang dùng **11+ màu** (5 trạng thái tàu, 4 vùng UNCLOS, 2 màu zone-event, vùng cấm đỏ) mà **không có một chú giải nào trên toàn UI**. | **P0 — bổ sung.** Một bản đồ giám sát không có legend là bản đồ chỉ tác giả đọc được. Người chấm đồ án/giám khảo nhìn vào chấm tím (`Outside Zone`) sẽ không biết là gì. |
| 2.3 | **Khung thời gian dữ liệu live** | `state.py:45` (`TIME_WINDOW_MINUTES`), `main.py:292` | 4 lựa chọn (5'/30'/1h/24h) được định nghĩa, `main.py` đọc `st.session_state["time_window"]` — nhưng **không có widget nào set key này**. Hệ thống vĩnh viễn chạy 60 phút. | Hoặc thêm 1 selectbox nhỏ (có giá trị thật: "5 phút" giúp lọc tàu mất tín hiệu), hoặc xóa constant và hardcode 60. **Đừng để config giả vờ là tính năng.** |
| 2.4 | **Trạng thái kết nối DB** | `sidebar.py:16-28`, `:56` | `render_sidebar` nhận `db_status` và `bundle_ok` rồi… không dùng. Khi DB lock/mất kết nối, sidebar **im lặng hiển thị 0 tàu** — với hệ thống giám sát, "0 vi phạm vì mất kết nối" hiển thị giống hệt "0 vi phạm thật" là lỗi UX nghiêm trọng. Banner staleness ở `main.py:359` chỉ hiện sau 5 phút. | **P0 — thêm 1 dòng status:** `🟢 Live · cập nhật 10:07:31` / `🔴 Mất kết nối DB`. Chi phí 5 dòng code, dữ liệu đã có sẵn trong tham số. |
| 2.5 | **2 query DB nuôi dữ liệu không ai render** | `main.py:303-315` | `alert_data["violations"]`, `["outside_zone"]`, `["zone_events"]` được build mỗi rerun (comment tự thú: *"Legacy keys (giữ để không break)"*) — nhưng `render_sidebar` chỉ đọc `recent_alerts` + `violation_history`. `load_active_violations()` + `load_outside_zone_vessels()` = **2 connection + 2 query DuckDB lãng phí mỗi chu kỳ cache 5s**. | **XÓA.** Đây là chi phí runtime thật, không chỉ là code thừa. `zone_events` layer trên map dùng `_zone_events_cached` trực tiếp, không qua dict này. |
| 2.6 | **Hàm chết trong `queries.py`** (~450 dòng) | `load_db_status` (:858), `load_live_range_summary` (:900), `load_seed_range_summary` (:958), `load_timeline_points` (:1036), `load_seed_timeline_points` (:1077), `load_historical_vessel_track` (:1128), `load_historical_fishing_ground_at` (:1180), `load_zone_event_history` (:726) | Grep toàn `dashboard/`: không nơi nào gọi. Tàn dư feature timeline đã gỡ (xem danh sách key obsolete tự liệt kê tại `state.py:110-122`). | **XÓA.** Mỗi dòng code chết là chi phí đọc-hiểu cho người review đồ án và cho chính bạn 2 tháng sau. |
| 2.7 | **Hàm chết trong `layers.py`** (~190 dòng) | `prepare_historical_vessel_route` (:498), `build_historical_route_path_layer` (:571), `build_historical_route_points_layer` (:589), `build_historical_current_point_layer` (:611), `build_historical_fishing_ground_layer` (:633), `build_historical_activity_layer` (:332 — chỉ được gọi bởi wrapper chết :633), `build_geo_line_layer` (:277 — bản không-styled, đã bị `build_geo_line_layer_styled` thay) | Không call-site nào ngoài lẫn nhau. | **XÓA.** Trang `pages/1_Lich_su_Ngu_truong.py` hiện chỉ có bảng + bar chart, không có map — nếu sau này muốn thêm map lịch sử thì viết lại theo nhu cầu thật, đừng giữ "phòng khi". |
| 2.8 | **Constants chết trong `config.py`** | `TIMELINE_*` (6 hằng, :54-56, :75-77), `MAP_SOURCE_LABEL_VI` (:110), `WATER_MASK_JSON` (:23), `REQUIRED_BOUNDARY_KEYS` (:26) | Không được import/đọc ở đâu. | **XÓA.** |
| 2.9 | **Session-state keys chết** | `state.py:68-80` | `layer_vessels`, `layer_track`, `track_data`, `view_override`, `search_mmsi`, `selected_mmsi`, và toàn bộ nhóm `hist_*` (6 keys) — trang Lịch sử dùng widget cục bộ, không đọc các key này. | **XÓA** + gom vào danh sách migrate-obsolete sẵn có. |
| 2.10 | `data_loaders.load_historical_activity` + `load_historical_top_vessels`? | `data_loaders.py:83`, `:94` | `load_historical_activity` (bản cache) **không ai gọi** — trang Lịch sử chỉ import `metadata/summary/top_vessels`. | Xóa `load_historical_activity` wrapper + `queries.load_historical_activity` nếu xác nhận không có kế hoạch vẽ map ở trang Lịch sử. |

**Tổng dọn dẹp ước tính: ~700–750 dòng, 2 query DB/refresh, 10+ session keys.** Không mất chức năng nào người dùng đang thấy.

---

## 3. Mổ xẻ sidebar — từng phần một

### 3.1 Cấu trúc 2 tab — `sidebar.py:24` ❌ Bỏ

**Để làm gì?** Tách "Giám sát Live" và "Lịch sử & Ngư trường".
**Thực tế:** Tab 2 chứa đúng **một câu mô tả + một `st.page_link`** (`sidebar.py:34-44`). Tức là 50% diện tích thanh tab để chứa một cái link — trong khi Streamlit multipage **đã tự render navigation** ở đầu sidebar.

**Phán quyết:** Bỏ `st.sidebar.tabs` hoàn toàn, sidebar thành một cột phẳng. Lợi ích kép: (a) bớt 1 click + 1 tầng nhận thức; (b) nội dung Live không còn bị nén trong tab container (tabs trong sidebar hẹp 300px vốn đã chật).

### 3.2 Tổng quan tàu cá — `sidebar.py:56` ✅ Giữ, sửa nhẹ

4 metric (Vi phạm / Đang khai thác / Đang hoạt động / Tổng) là **đúng trọng tâm** của VMS — trả lời ngay "hạm đội đang thế nào". Giữ.

Hai điểm tinh chỉnh:
- Thứ tự đang là Vi phạm → Khai thác → Hoạt động → Tổng. Theo mức độ nghiêm trọng thì đúng, nhưng "Vi phạm" nên có **delta hoặc màu đỏ** khi >0 (`st.metric(delta=...)`) — hiện 4 ô trông đồng cấp, mắt không bị hút vào con số quan trọng nhất.
- Nút `↺` cache-bust: giữ được (hữu ích khi demo), nhưng nên gắn vào dòng status kết nối (mục 2.4) thay vì nép cạnh caption.

### 3.3 Khối cảnh báo — `sidebar.py:186` ⚠️ Đây là điểm nghẽn lớn nhất

**Banner đếm vi phạm 3 phút** (`og-alert-status`): ✅ tốt, giữ — đây là "nhịp tim" của trang.

**"Vi phạm gần đây" (≤5 thẻ đầy đủ):** ✅ giữ. 5 thẻ với tọa độ + nút focus là hợp lý.

**"📋 Lịch sử (75 cảnh báo)":** ❌ **thiết kế sai ở cả 3 tầng:**

1. **Hiệu năng:** 75 hàng × (1 markdown + 2 `st.button` + 3 `st.columns`) ≈ **450 element** rebuild mỗi rerun. Mỗi `st.button` là một widget có state riêng phải diff qua WebSocket. Đây là lý do chính sidebar "nặng".
2. **Trùng chức năng:** modal `show_violation_history_modal` (`vessel_panel.py:51`) đã có **danh sách 75 tàu + ô tìm kiếm + chi tiết từng tàu** — làm tốt hơn hẳn expander này. Một chức năng, hai UI.
3. **UX:** không ai scroll 75 thẻ mini trong cột 300px để tìm một tàu. Danh sách dài thuộc về modal/bảng, không thuộc về sidebar.

**Phán quyết:** thay toàn bộ expander lịch sử bằng **một dòng tóm tắt + một nút**: `"📋 75 tàu có cảnh báo — Xem lịch sử đầy đủ"` → mở modal sẵn có. Sidebar giảm ~440 element. Nếu vẫn muốn xem nhanh, hiển thị tối đa 5–10 hàng **không có nút** (markdown thuần), click qua modal.

Chi tiết phụ: mỗi hàng hiện có 2 nút `→` (focus) và `📋` (modal) — hai hành động cho một đối tượng là thừa ở mức danh sách. Trong modal đã có đủ ngữ cảnh; ngoài danh sách chỉ cần một hành động chính.

### 3.4 Lớp bản đồ — `sidebar.py:225` ⚠️ Sửa

- `"Ngư trường AIS 2024"` → **xóa** (mục 2.1 — checkbox chết).
- `"Ranh giới & Vùng cấm"` ✅ giữ — nhưng xem mục 4.3 về việc nó đang bật 2 lớp trùng vai trò.
- `"Mật độ H3"` ✅ giữ (default off là đúng).
- `"Lộ trình & Sự kiện vùng"` ❌ **gộp sai hai thứ không liên quan**, và tạo **silent failure**: lộ trình tàu chỉ hiện khi `layer_track_and_events` **VÀ** người dùng bấm "Hiện lộ trình" trong panel tàu (`main.py:101-106`). Nếu checkbox master đang tắt, nút "Hiện lộ trình" bấm xong **không có gì xảy ra, không báo lỗi**. Người dùng không thể nào tự suy ra mối liên hệ giữa một checkbox tên "Sự kiện vùng" và nút lộ trình.
  → **Tách:** checkbox chỉ điều khiển zone events (đổi tên "Cảnh báo vào/ra vùng"); lộ trình do nút trong panel tàu quyết định độc lập — bấm nút là intent rõ ràng rồi, không cần master switch.

### 3.5 Bộ lọc tàu — `sidebar.py:233` ✅ Giữ

Radio 4 trạng thái là đủ và đúng (filter theo `STATUS_FILTER_MAP` hoạt động thật trong `main.py:70-82`). Một gợi ý nhỏ: hiển thị **số tàu mỗi nhóm** ngay trên nhãn (`Vi phạm IUU (3)`) — dữ liệu đã có trong `fleet_summary`, giúp người dùng biết có gì đáng lọc trước khi bấm.

### 3.6 Slider auto-refresh — `sidebar.py:244` ❌ Hạ cấp

**Để làm gì?** Cho người dùng chỉnh chu kỳ làm mới 30–300s.
**Critical thinking:** người giám sát có thật sự cần quyết định việc này không? Không — đây là **ops setting**, không phải user setting. Mỗi lần kéo slider gây full rerun + remount component autorefresh. Thêm bug nhỏ: default trong `state.py:83` là 120s nhưng fallback trong `main.py:287` là 30s — hai nguồn sự thật.

**Phán quyết:** bỏ slider, fix cứng 60s (hoặc một selectbox 3 mức nếu nhất quyết giữ). Footer sidebar đổi thành dòng trạng thái kết nối (mục 2.4) — hữu ích hơn nhiều cho cùng diện tích.

---

## 4. Hiệu năng — những chỗ trả giá thật

### 4.1 `prepare_vessel_data` chạy `iterrows()` mỗi rerun — `layers.py:45` 🔴 Nặng nhất phía Python

500 tàu × `df.iterrows()` (chậm nhất trong các API pandas) × ~45 trường/dict, chạy lại **mỗi autorefresh và mỗi interaction ngoài fragment**. Hai tầng fix:

1. **Cache theo anchor:** kết quả chỉ phụ thuộc `(max_ts, time_window, _bust)` — bọc `@st.cache_data` với key đó. Autorefresh khi không có dữ liệu mới → 0 chi phí rebuild.
2. **Vectorize:** thay `iterrows` bằng `itertuples` (rẻ, ~5–10× nhanh) hoặc tính các cột phái sinh (status, color, tooltip) bằng pandas vectorized rồi `df.to_dict("records")`.

### 4.2 Payload vùng cấm: ~38K+ hex serialize mỗi render — `config.py:148` 🔴 Nặng nhất phía network

Comment trong code tự ghi: Trường Sa res-7 ≈ 38K cells ≈ 7MB. `RESTRICTED_ZONE_RECORDS` (cả 3 vùng) được đưa vào `pdk.Layer` mới **mỗi lần fragment render** → serialize qua WebSocket lặp lại. Với bản đồ zoom 5–6, mắt người không phân biệt res-7 với res-6 (~5.5K cells, giảm ~7×). Đề xuất:
- Hạ `_MAP_DISPLAY_RESOLUTION` xuống 6 cho display (violation check vẫn res-9, không ảnh hưởng);
- Hoặc tốt hơn: render vùng cấm bằng **PolygonLayer từ boundary GeoJSON** precompute — payload từ MB xuống KB.

### 4.3 Hai lớp cùng vẽ một thứ: hex UNCLOS + đường ranh giới — `main.py:113-162` 🟠

Khi bật "Ranh giới & Vùng cấm", bản đồ render **đồng thời**: (a) hàng nghìn hex res-5 tô màu 4 vùng UNCLOS (`zone_hexes`), (b) 4 lớp PathLayer ranh giới chính xác từ GPKG, (c) TextLayer nhãn EEZ. Hex res-5 cạnh ~53km cho ranh giới răng cưa xấu, trong khi PathLayer đã vẽ ranh giới mượt và đúng. Hai lớp kể cùng một câu chuyện, lớp xấu hơn lại tốn payload nhất.

**Phán quyết:** bỏ hex fill UNCLOS (hoặc tách thành toggle riêng default-off "Tô màu vùng biển"). Giữ đường ranh giới + nhãn. Bản đồ sạch hơn, payload giảm mạnh, và `zones.py` + geopandas + shapely **thoát khỏi runtime dashboard** (xem 4.4).

### 4.4 `build_zone_hex_df` — point-in-polygon tuần tự lúc cold start — `zones.py:98` 🟠

Mỗi lần khởi động process: load 4 GPKG bằng geopandas → `polyfill` toàn Biển Đông res-5 → check `shape.contains(point)` từng hex một. Đây là việc **làm một lần lúc build, không phải lúc runtime**. Dự án đã có pattern đúng cho việc này: `restricted_zones_h3.json` là seed precompute. Làm tương tự: script generate `unclos_zones_h3.json`, dashboard chỉ đọc JSON. (Nếu theo 4.3 mà bỏ hex fill thì mục này tự biến mất.)

### 4.5 `build_h3_density_layer` đếm bằng vòng lặp `iterrows` — `layers.py:363` 🟡

Thay bằng `fishing_rows["h3_index"].value_counts()`. Nhỏ nhưng tiện tay khi sửa 4.1.

### 4.6 Vessel dict mang ~45 trường lên browser — `layers.py:90-144` 🟡

Mỗi tàu serialize cả registry + static AIS + analytics + 4 chuỗi tooltip vào deck JSON, dù map chỉ cần ~10 trường (position, color, tooltip). 35 trường còn lại chỉ phục vụ panel chi tiết của **một** tàu được chọn. Tối ưu đáng kể nhưng đụng chạm `vessel_panel`: tách `vessels_map` (gọn, cho deck) và lookup chi tiết theo MMSI khi chọn. **Để P2** — chỉ làm sau khi 4.1/4.2 xong mà vẫn thấy chậm.

### 4.7 Search selectbox build 500 options mỗi rerun — `vessel_panel.py:312` 🟡 Chấp nhận được

500 chuỗi format là rẻ. Không đụng vào trừ khi VESSEL_COUNT tăng 10×.

---

## 5. Những gì PHẢI THÊM (đang thiếu, không phải đang thừa)

| Ưu tiên | Hạng mục | Lý do |
|---------|----------|-------|
| **P0** | **Legend màu trên bản đồ** (tận dụng `zones.LEGEND` + `config.STATUS_HEX` sẵn có) | Bản đồ 11 màu không chú giải = không tự đọc được. Đặt dạng overlay góc dưới-trái bản đồ (cùng pattern `map_search_overlay`) hoặc expander cuối sidebar. |
| **P0** | **Chỉ báo kết nối/độ tươi dữ liệu trong sidebar** | "0 vi phạm" phải phân biệt được với "mất kết nối". Dữ liệu (`bundle_ok`, `db_status["last_update"]`) đã được truyền vào sidebar sẵn, chỉ thiếu render. |
| P1 | Selectbox khung thời gian live (nếu giữ tính năng) | Biến config chết thành tính năng thật, hoặc xóa hẳn — đừng để lưng chừng. |
| P2 | Số đếm trên các lựa chọn filter trạng thái | Chi phí gần 0, tăng tính định hướng. |

---

## 6. Roadmap đề xuất

**Đợt 1 — Trung thực hóa UI (P0, ~nửa ngày):**
1. Xóa checkbox "Ngư trường AIS 2024" chết.
2. Thêm dòng trạng thái kết nối ở footer sidebar (thay slider autorefresh → fix 60s).
3. Thêm legend màu (status + vùng biển).
4. Gỡ 2 query legacy `load_active_violations`/`load_outside_zone_vessels` + 3 key `alert_data` không dùng.
5. Thay expander "Lịch sử 75 cảnh báo" bằng 1 nút mở modal (+ tối đa 5 hàng preview không nút).

**Đợt 2 — Hiệu năng (P1, ~1 ngày):**
6. Cache `prepare_vessel_data` theo `(max_ts, window, bust)` + chuyển `itertuples`.
7. Hạ vùng cấm display xuống res-6 (1 dòng `config.py`) — đo lại payload.
8. Bỏ hex fill UNCLOS, giữ boundary lines + nhãn EEZ.
9. Bỏ tabs sidebar, tách checkbox "Lộ trình & Sự kiện vùng" → "Cảnh báo vào/ra vùng", lộ trình độc lập theo nút.

**Đợt 3 — Dọn nhà (P2, ~nửa ngày, thuần cơ học):**
10. Xóa 8 hàm chết `queries.py`, 7 hàm chết `layers.py`, constants chết `config.py`, ~10 session keys chết `state.py`.
11. (Tùy chọn) Precompute UNCLOS hex JSON nếu quyết định giữ hex fill; gỡ geopandas/shapely khỏi runtime.
12. (Tùy chọn) Tách vessel dict map-payload vs detail-lookup.

**Đo lường:** trước/sau đợt 2, đo bằng `time.perf_counter` quanh `prepare_vessel_data` và kích thước message WebSocket (DevTools → Network → WS). Kỳ vọng: thời gian script rerun giảm 40–60%, payload bản đồ giảm 5–10×.

---

## 7. Những gì ĐÚNG — giữ nguyên, đừng đụng

Để công bằng (và để tránh "tối ưu" nhầm chỗ):

- **`load_live_dashboard_bundle`** (`queries.py:343`) — single connection, single MAX(timestamp) anchor, fleet summary derive từ chính DataFrame của map → số liệu sidebar và marker **luôn khớp nhau**. Đây là phần thiết kế tốt nhất của dashboard.
- **`st.fragment` cho map** (`main.py:56`) — click tàu không rerun cả trang.
- **Jitter golden-angle cho marker trùng vị trí** (`layers.py:70-79`) — tách render, không sửa dữ liệu thật. Tinh tế.
- **Query params `?mmsi=`** — chọn tàu shareable qua URL, đúng chuẩn.
- **Optional-schema guards** (`_table_columns`, `_optional_select`) — dashboard chạy được trên DB cũ.
- **Modal lịch sử vi phạm** (`vessel_panel.py:51`) — search + master-detail trong dialog là pattern đúng; nó nên trở thành **nơi duy nhất** xem danh sách dài (thay vì cạnh tranh với sidebar).
