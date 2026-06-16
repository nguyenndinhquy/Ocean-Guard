# Plan 01 — Refactor Sidebar (P0)

> **File đích chính:** `dashboard/sidebar.py` · phụ: `dashboard/main.py`, `dashboard/state.py`
> **Nguồn:** `docs/review/dashboard-ux-review.md` mục 2.1, 2.4, 3.1, 3.3, 3.6
> **Mục tiêu:** sidebar trung thực (mọi control đều có tác dụng), nhẹ (~450 element → ~40), và phân biệt được "0 vi phạm" với "mất kết nối".
> **Thứ tự làm:** T1 → T2 → T3 → T4 (T1–T3 độc lập nhau; T4 nên làm cuối vì đụng cấu trúc render).

---

## T1 — Xóa checkbox chết "Ngư trường AIS 2024"

**Vấn đề:** key `layer_historical` không được đọc ở bất kỳ đâu trong `main.py` — tick/untick không có tác dụng.

**Thay đổi:**

1. `sidebar.py:230` — xóa dòng:
   ```python
   st.checkbox("Ngư trường AIS 2024",     key="layer_historical")
   ```
2. `state.py:74` — xóa `"layer_historical": False,` khỏi `defaults`.
3. `state.py:110-122` — thêm `"layer_historical"` vào tuple `_obsolete` (dọn session của browser đang mở).

**Acceptance:** grep `layer_historical` trong `dashboard/` → 0 kết quả (trừ dòng trong `_obsolete`).

---

## T2 — Footer: bỏ slider auto-refresh, thêm chỉ báo kết nối

**Vấn đề:** (a) slider 30–300s là ops-setting, không phải user-setting, lại có 2 nguồn sự thật (default 120 ở `state.py:83` vs fallback 30 ở `main.py:287`); (b) `db_status`/`bundle_ok` được truyền vào sidebar nhưng không render → DB chết thì sidebar im lặng hiển thị 0 tàu.

**Thay đổi:**

1. `main.py:286-288` — fix cứng interval:
   ```python
   # ── Auto-refresh cố định 60s ─────────────────────────────────────────────
   st_autorefresh(interval=60_000, key="ais_refresh")
   ```
2. `state.py:83` — xóa `"autorefresh_secs": 120,`; thêm `"autorefresh_secs"` vào `_obsolete`.
3. `sidebar.py:244-251` — thay toàn bộ `_render_autorefresh_footer` bằng:
   ```python
   def _render_connection_status(db_status: dict, bundle_ok: bool) -> None:
       """Footer: trạng thái kết nối + độ tươi dữ liệu. Luôn hiện."""
       ok = bool(bundle_ok and db_status.get("ok"))
       if ok:
           last = db_status.get("last_update") or "N/A"
           st.sidebar.markdown(
               f"<div class='og-conn og-conn-ok'>🟢 Live · cập nhật {last}</div>",
               unsafe_allow_html=True,
           )
       else:
           err = db_status.get("error") or "DB chưa sẵn sàng"
           st.sidebar.markdown(
               f"<div class='og-conn og-conn-err'>🔴 Mất kết nối — {err}</div>",
               unsafe_allow_html=True,
           )
   ```
   Trong `render_sidebar`, gọi `_render_connection_status(db_status, bundle_ok)` thay cho `_render_autorefresh_footer()` (giữ `<hr>` phía trên).
4. `styles.css` — thêm 2 class:
   ```css
   .og-conn { font-size: 11px; padding: 4px 8px; border-radius: 6px; }
   .og-conn-ok  { color: #1a7f37; background: #eefaf0; }
   .og-conn-err { color: #b42318; background: #fdecec; font-weight: 600; }
   ```
5. (Tùy chọn, cùng tinh thần) chuyển nút `↺` từ `_render_fleet_overview` (`sidebar.py:64-69`) xuống cạnh dòng status này — refresh thủ công đứng cạnh thông tin độ tươi là đúng ngữ cảnh hơn.

**Acceptance:**
- Tắt `processor-py`, xóa/đổi tên DB → sidebar hiện dòng đỏ, KPI vẫn hiển thị 0 nhưng người dùng biết lý do.
- DB bình thường → dòng xanh + timestamp khớp `fleet_summary["last_updated"]`.
- Grep `autorefresh_secs` → chỉ còn trong `_obsolete`.

---

## T3 — Thay "Lịch sử 75 cảnh báo" bằng preview 5 dòng + nút mở modal

**Vấn đề:** expander render 75 thẻ × (3 `st.columns` + 2 `st.button` + 1 markdown) ≈ 450 element mỗi rerun — điểm nghẽn DOM lớn nhất trang. Modal `show_violation_history_modal` (`vessel_panel.py:51`) đã làm cùng việc, tốt hơn (có search + master-detail).

**Thay đổi — `sidebar.py:214-222` (`_render_alerts`):**

Thay block `if history:` bằng:

```python
if history:
    with st.expander(f"📋 Lịch sử ({len(history)} tàu)", expanded=False):
        # Preview tối đa 5 dòng, markdown thuần — KHÔNG button per-row
        for row in history[:5]:
            reg = fmt_alert_mmsi(row.get("mmsi"))
            ts  = fmt_alert_time(row.get("timestamp"))
            atype = _ALERT_TITLE.get(row.get("alert_type", "violation"), "Cảnh báo")
            st.markdown(
                f"<div class='og-alert-item og-alert-item-red' style='padding:3px 8px;'>"
                f"<span style='font-size:11px;'><b>{_html.escape(reg)}</b>"
                f" <span style='opacity:0.75;'>· {_html.escape(atype)}</span></span>"
                f"<span style='font-size:10px;opacity:0.7;'>{_html.escape(ts)}</span></div>",
                unsafe_allow_html=True,
            )
        if st.button(
            f"Xem toàn bộ {len(history)} tàu →",
            key="btn_open_history_modal",
            width="stretch",
        ):
            first_mmsi = int(history[0]["mmsi"])
            st.session_state["modal_open_mmsi"] = first_mmsi
            st.session_state["modal_sel_mmsi"] = first_mmsi
            st.session_state["modal_sel_mmsi_init"] = first_mmsi
            st.rerun()
```

**Dọn kèm theo:** sau thay đổi này, nhánh `compact=True` của `_render_alert_card` (`sidebar.py:131-153`) không còn caller → xóa tham số `compact` và toàn bộ nhánh compact; `_render_alert_card` chỉ còn phục vụ "Vi phạm gần đây" (≤5 thẻ đầy đủ — giữ nguyên, gồm cả 2 nút `→`/`📋` vì với 5 thẻ chi phí không đáng kể).

**Acceptance:**
- Sidebar khi có 75 cảnh báo lịch sử: số `st.button` trong expander = **1** (trước: 150).
- Nút "Xem toàn bộ" mở modal đúng tàu mới nhất; search trong modal hoạt động như cũ.
- Đo cảm quan: kéo scroll sidebar mượt, rerun autorefresh không khựng.

---

## T4 — Bỏ cấu trúc 2 tab, sidebar thành một cột phẳng

**Vấn đề:** tab "Lịch sử & Ngư trường" chỉ chứa 1 câu mô tả + 1 `st.page_link` (`sidebar.py:34-44`) — Streamlit multipage đã tự render navigation. 50% thanh tab để chứa một cái link.

**Thay đổi — `sidebar.py:16-51` (`render_sidebar`):**

```python
def render_sidebar(
    fleet_summary: dict,
    db_status: dict,
    bundle_ok: bool,
    alert_data: dict[str, list[dict]],
) -> None:
    """Sidebar một cột: tổng quan → cảnh báo → lớp bản đồ → bộ lọc → footer."""
    with st.sidebar:
        _render_fleet_overview(fleet_summary, bundle_ok, db_status)
        _render_alerts(alert_data)
        _render_layer_controls()
        _render_live_filters()

    st.sidebar.markdown(
        "<hr style='margin: 12px 0; border: none; border-top: 1px solid #d8e0ec;'/>",
        unsafe_allow_html=True,
    )
    _render_connection_status(db_status, bundle_ok)
```

- Xóa toàn bộ block `tab_live, tab_hist = st.sidebar.tabs(...)` và nội dung tab 2. Trang Lịch sử vẫn truy cập qua nav mặc định của Streamlit (đầu sidebar).
- Kiểm tra `styles.css` có selector nào trỏ vào tab sidebar (`stTabs` trong sidebar) → xóa nếu có.

**Acceptance:**
- Sidebar không còn tab; trang "Lịch sử & Ngư trường" vẫn mở được từ nav mặc định.
- Không còn click thừa để thấy bộ lọc/lớp bản đồ.

---

## Checklist hoàn tất Plan 01

- [ ] T1 checkbox chết — xóa
- [ ] T2 footer status + fixed 60s
- [ ] T3 history 75 → preview 5 + modal
- [ ] T4 bỏ tabs
- [ ] Chạy `streamlit run main.py`, smoke test: KPI, alert card, focus `→`, modal `📋`, filter, layer toggles
- [ ] Cập nhật `context/STATE.md` + `docs/implementation/dashboard-state.md`
- [ ] Commit: `fix: sidebar honest UI + lightweight alert history (plan-01)`
