# Bối Cảnh Nghiệp Vụ & Đồ Án (Business Context & Project Overview)

> Purpose: Provide thesis-ready business context, problem framing, and project value.
> Use when: Writing report chapters, introductions, or stakeholder explanations.

**Doc Type:** Academic & Business Context
**Audience:** Human Reviewers, Thesis Advisors, Evaluators
**Language:** Vietnamese (Tiếng Việt)

---

## 1. Tóm tắt Đồ án tốt nghiệp

Hệ thống **Ocean Guard** là một Nền tảng giám sát hành trình và truy xuất nguồn gốc hải sản nhằm chống đánh bắt bất hợp pháp, không báo cáo và không theo quy định (IUU).

Hệ thống được thiết kế theo mô hình kiến trúc **Single-node** gọn nhẹ và hiệu năng cực kỳ cao, tối ưu hóa cho quy trình **Kỹ thuật dữ liệu (Data Engineering)** hơn là lập trình Web truyền thống.

### Luồng Dữ liệu Cốt lõi (Core Data Pipeline)
```
Rust Simulator (Giả lập tàu) → TCP stream (NDJSON) → Python Polars (ETL Pipeline)
→ DuckDB (Lưu trữ columnar) → Streamlit (Giao diện bản đồ PyDeck)
```

---

## 2. Bối cảnh nghiệp vụ & Vấn đề thực tế

### Thực trạng
Ngành thủy sản Việt Nam hiện đang phải chịu **"Thẻ vàng" (Yellow Card)** cảnh báo từ Ủy ban Châu Âu (EC) do các hoạt động đánh bắt hải sản vi phạm IUU (Illegal, Unreported, Unregulated).

### Các điểm nghẽn kỹ thuật (Pain Points):
1.  **Dữ liệu rời rạc:** Nhật ký đánh cá giấy và dữ liệu hành trình vệ tinh (VMS) nằm tách biệt, gây khó khăn cho việc kiểm định chất lượng xuất khẩu sang EU.
2.  **Nguy cơ gian lận:** Dữ liệu vị trí lưu trữ tập trung dễ bị can thiệp retroactive nhằm xóa bỏ vết đi vào vùng biển cấm.
3.  **Tải trọng xử lý lớn:** Hệ thống cũ khó xử lý luồng tin AIS liên tục từ hàng nghìn tàu cá trong thời gian thực trên phần cứng thông thường.

### Giải pháp kỹ thuật từ Ocean Guard:
*   **Real-time Ingestion:** Xử lý hàng nghìn gói tin AIS/giây thông qua TCP Socket tối ưu bằng Rust và Python.
*   **Automated Compliance:** Tự động phát hiện vi phạm vùng cấm (Geofencing) tức thời sử dụng chỉ mục không gian H3 độ phức tạp $O(1)$.
*   **Scenario Evaluation:** Sử dụng các kịch bản mô phỏng có ground truth để đánh giá false positive/false negative của bộ phát hiện vi phạm.

---

## 3. Các Bên liên quan (Stakeholders)

1.  **Cán bộ cảng biển (Monitor):** Giám sát thời gian thực các tàu ngoài khơi, nhận cảnh báo vi phạm tức thì để xử lý.
2.  **Doanh nghiệp xuất khẩu (Exporter):** Cần chứng minh dữ liệu hải trình sạch (không vi phạm vùng cấm) để hoàn thiện hồ sơ xuất khẩu sang EU.
3.  **Người kiểm định (Auditor):** Kiểm chứng tính toàn vẹn và chống sửa đổi của dữ liệu chuyến đi lịch sử.
