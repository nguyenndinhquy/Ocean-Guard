# Plan 02 — Bản đồ: Legend, gỡ lớp trùng, tách toggle (P0/P1)

> **File đích chính:** `dashboard/main.py`, `dashboard/sidebar.py` · phụ: `dashboard/config.py`, `dashboard/styles.css`, `dashboard/state.py`, `dashboard/zones.py`, `dashboard/data_loaders.py`
> **Nguồn:** `docs/review/dashboard-ux-review.md` mục 2.2, 3.4, 4.2, 4.3, 4.4
> **Thứ tự làm:** T5 (legend) → T6 (bỏ hex fill) → T7 (res-6) → T8 (tách toggle). T5 nên làm **sau khi chốt T6** vì legend phải phản ánh đúng những gì còn được vẽ.

---

## T5 — Thêm chú giải màu (legend) — P0

**Vấn đề:** bản đồ dùng 11+ màu, toàn UI không có một chú giải nào. `zones.LEGEND` (`zones.py:67`) viết xong chưa bao giờ import.

**Quyết định thiết kế:** legend đặt trong **sidebar, expander "Chú giải" ngay dưới "Lớp bản đồ"**, default `expanded=False`. Lý do: overlay trên map đẹp hơn nhưng Streamlit overlay (container + CSS absolute) dễ vỡ khi resize; sidebar là chỗ rẻ và đủ. Nâng cấp overlay để P2.

**Nguồn màu — dùng đúng màu đang vẽ thật, không dùng `zones.LEGEND`** (màu hex fill sẽ bị gỡ ở T6):

| Nhóm | Mục | Màu | Nguồn code |
|------|-----|-----|------------|
| Trạng thái tàu | Đang di chuyển | `#3789DD` | `config.STATUS_HEX` + `STATUS_LABEL_VI` |
| | Đang đánh bắt | `#D85A30` | |
| | Nghi vấn IUU | `#E24B4A` | |
| | Neo đậu | `#888780` | |
| | Ngoài vùng | `#9550D6` | |
| Ranh giới | EEZ 200 hải lý | `#F0B400` (gold) | `geo_layers.py:83` |
| | Lãnh hải 12 hl | `#00A0C8` (cyan) | `geo_layers.py:90` |
| | Tiếp giáp 24 hl | `#50C878` | `geo_layers.py:97` |
| | Nội thủy | `#64B4FF` | `geo_layers.py:104` |
| Khác | Vùng cấm (fill đỏ) | `#DC3C28` | `config._ZONE_COLORS` |
| | Vào vùng / Ra vùng | `#28AA5A` / `#E17828` | `layers._ZONE_EVENT_COLOR` |

**Thay đổi:**

1. `config.py` — thêm 2 dict tập trung (tránh hardcode màu lần 2):
   ```python
   # ── Legend: ranh giới biển (đồng bộ màu với geo_layers.build_geo_boundary_layers) ──
   BOUNDARY_LEGEND: dict[str, str] = {
       "EEZ 200 hải lý":           "#F0B400",
       "Lãnh hải 12 hải lý":       "#00A0C8",
       "Vùng tiếp giáp 24 hải lý": "#50C878",
       "Nội thủy":                 "#64B4FF",
   }
   EXTRA_LEGEND: dict[str, str] = {
       "Vùng cấm đánh bắt": "#DC3C28",
       "Sự kiện vào vùng":  "#28AA5A",
       "Sự kiện ra vùng":   "#E17828",
   }
   ```
2. `sidebar.py` — thêm section, gọi trong `render_sidebar` sau `_render_layer_controls()`:
   ```python
   def _legend_row(color: str, label: str, shape: str = "dot") -> str:
       cls = "og-legend-line" if shape == "line" else "og-legend-dot"
       return (
           f"<div class='og-legend-row'>"
           f"<span class='{cls}' style='background:{color};'></span>"
           f"<span>{label}</span></div>"
       )

   def _render_legend() -> None:
       with st.expander("Chú giải", expanded=False):
           rows = ["<div class='og-legend-group'>Trạng thái tàu</div>"]
           rows += [
               _legend_row(config.STATUS_HEX[k], config.STATUS_LABEL_VI[k])
               for k in config.STATUS_PRIORITY  # thứ tự ưu tiên = thứ tự đọc
           ]
           rows += ["<div class='og-legend-group'>Ranh giới biển</div>"]
           rows += [_legend_row(c, lbl, "line") for lbl, c in config.BOUNDARY_LEGEND.items()]
           rows += ["<div class='og-legend-group'>Sự kiện & vùng cấm</div>"]
           rows += [_legend_row(c, lbl) for lbl, c in config.EXTRA_LEGEND.items()]
           st.markdown("".join(rows), unsafe_allow_html=True)
   ```
   (`sidebar.py` cần thêm `import config`.)
3. `styles.css`:
   ```css
   .og-legend-group { font-size: 10px; font-weight: 700; text-transform: uppercase;
                      letter-spacing: .04em; color: #6b7280; margin: 8px 0 2px; }
   .og-legend-row  { display: flex; align-items: center; gap: 8px;
                     font-size: 12px; padding: 2px 0; }
   .og-legend-dot  { width: 10px; height: 10px; border-radius: 50%; flex: none; }
   .og-legend-line { width: 16px; height: 3px; border-radius: 2px; flex: none; }
   ```
4. `zones.py` — xóa `LEGEND` (đã bị thay bằng `BOUNDARY_LEGEND` phản ánh đúng lớp đường vẽ thật; nếu làm T6 thì cả file đi cùng).

**Acceptance:** mọi màu xuất hiện trên bản đồ đều tra được trong legend; không còn màu "mồ côi". Legend không vẽ màu của lớp đã gỡ.

---

## T6 — Gỡ hex fill UNCLOS (lớp trùng vai trò với boundary lines) — P1

**Vấn đề:** bật "Ranh giới & Vùng cấm" → render đồng thời (a) hàng nghìn hex res-5 tô màu vùng (`zone_hexes`), (b) 4 PathLayer ranh giới chính xác, (c) TextLayer EEZ. Hex cạnh ~53km cho ranh giới răng cưa, payload lớn nhất, kể cùng câu chuyện với PathLayer. Gỡ hex fill còn giải phóng `zones.py` + geopandas/shapely khỏi cold start (point-in-polygon tuần tự toàn Biển Đông — `zones.py:98`).

**Thay đổi:**

1. `main.py:113-127` — xóa block `if _show_boundaries and zone_hexes:` (H3HexagonLayer `maritime_zones`).
2. `main.py:327` — xóa `zone_hexes = load_maritime_zone_hexes(...)`; bỏ tham số `zone_hexes` khỏi chữ ký `map_section` (`main.py:57-64`) và call site (`main.py:364-371`).
3. `data_loaders.py:50-62` — xóa `load_maritime_zone_hexes` + `_ZONE_VI_NAME` + import `build_zone_hex_df`.
4. `zones.py` — **xóa cả file** (sau T5 đã chuyển legend sang config; không còn caller nào).
5. Giữ nguyên: 4 lớp boundary PathLayer, TextLayer "EEZ Việt Nam", lớp vùng cấm đỏ.

**Trade-off cần chốt với owner trước khi làm:** map sẽ không còn tô nền màu phân vùng biển — chỉ còn đường ranh giới. Nếu owner muốn giữ hiệu ứng tô màu cho demo/bảo vệ đồ án: phương án thay thế là **PolygonLayer từ chính geometry GPKG đã simplify** (tái dùng `_geom_to_paths` trong `geo_layers.py`, fill alpha ~30) — đẹp hơn hex, payload nhỏ hơn ~100×, vẫn bỏ được `zones.py`. Ghi quyết định vào `context/RULES.md` (decisions table).

**Acceptance:**
- Cold start không còn import geopandas qua `zones.py` (đo: lần chạy đầu nhanh hơn rõ rệt).
- DevTools → Network → WS: message render map giảm tương ứng (~vài nghìn hex × ~60 byte).
- Ranh giới các vùng vẫn đọc được nhờ 4 đường màu + legend (T5).

---

## T7 — Hạ vùng cấm hiển thị res-7 → res-6 — P1, 1 dòng

**Vấn đề:** `RESTRICTED_ZONE_RECORDS` res-7 ≈ 38K cells (~7MB, comment tại `config.py:170`) serialize vào deck JSON **mỗi lần fragment render**.

**Thay đổi:** `config.py:148`:
```python
_MAP_DISPLAY_RESOLUTION = 6  # ~7× ít cell hơn res-7; đủ mịn ở zoom 5–8 của dashboard
```
Violation check vẫn dùng `RESTRICTED_ZONE_CELLS` res-9 (`config.py:189`) — **không ảnh hưởng logic compliance**.

**Acceptance:**
- In `len(RESTRICTED_ZONE_RECORDS)` trước/sau: kỳ vọng giảm ~6–7×.
- Zoom 6 nhìn vùng cấm Vịnh Bắc Bộ / Hoàng Sa / Trường Sa: ranh giới chấp nhận được, không vỡ hình. Nếu răng cưa quá mức chấp nhận → rollback 1 dòng, chờ phương án PolygonLayer (T6 trade-off).

---

## T8 — Tách "Lộ trình & Sự kiện vùng" thành toggle độc lập — P1

**Vấn đề:** checkbox master `layer_track_and_events` gộp 2 thứ không liên quan và gây **silent failure**: nút "Hiện lộ trình" (`vessel_panel.py:272`) không có tác dụng khi checkbox tắt (`main.py:101-106`), không báo lỗi.

**Thay đổi:**

1. `sidebar.py:229` — đổi:
   ```python
   st.checkbox("Cảnh báo vào/ra vùng", key="layer_zone_alerts")
   ```
2. `state.py` — defaults: thay `"layer_track_and_events": True` bằng `"layer_zone_alerts": True`; thêm `"layer_track_and_events"` vào `_obsolete`.
3. `main.py:100-106` — bỏ điều kiện master, lộ trình chỉ phụ thuộc nút:
   ```python
   if (
       st.session_state.get("layer_track_fragment")
       and _track_df is not None
       and not _track_df.empty
   ):
       trail_path, trail_points = layers.prepare_vessel_trail_data(_track_df)
   ```
4. `main.py:351-353` — gate zone events theo key mới:
   ```python
   if st.session_state.get("layer_zone_alerts", True) and _zone_events_cached:
       zone_event_points = layers.prepare_zone_events_data(_zone_events_cached)
   ```

**Acceptance:**
- Tắt "Cảnh báo vào/ra vùng" → chấm xanh/cam biến mất; nút "Hiện lộ trình" **vẫn vẽ trail bình thường**.
- Bấm "Hiện lộ trình" trong mọi tổ hợp checkbox → trail luôn xuất hiện (hết silent failure).

---

## Checklist hoàn tất Plan 02

- [ ] T5 legend (sau khi chốt T6 trade-off với owner)
- [ ] T6 gỡ hex fill UNCLOS + xóa `zones.py` (⚠️ hỏi owner về phương án PolygonLayer trước)
- [ ] T7 res-6 vùng cấm + kiểm tra hình ảnh
- [ ] T8 tách toggle zone-alerts / trail
- [ ] Smoke test: bật/tắt từng checkbox, click tàu, "Hiện lộ trình", tooltip vùng cấm
- [ ] Cập nhật `context/STATE.md`, `docs/implementation/dashboard-state.md`, decisions table trong `context/RULES.md` (T6)
- [ ] Commit: `feat: map legend + drop duplicate UNCLOS fill + decouple layer toggles (plan-02)`
