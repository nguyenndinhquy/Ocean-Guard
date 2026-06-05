# Kịch Bản Bảo Vệ Đồ Án — Hỏi & Đáp

> Purpose: Provide concise thesis-defense answers for major engineering choices.
> Use when: Preparing Q&A, slides, or oral defense responses.

## Q1: Vì sao không dùng Kafka/RabbitMQ?

Hệ thống được thiết kế cho mô hình demo một nút, với Rust simulator gửi trực tiếp dữ liệu AIS sang Python processor qua TCP. Kafka/RabbitMQ phù hợp khi cần broker trung gian, lưu hàng đợi bền vững và mở rộng nhiều consumer. Trong phạm vi đồ án, các yếu tố đó làm tăng độ phức tạp vận hành, tiêu thụ RAM và thêm một bước truyền dữ liệu không cần thiết. TCP NDJSON đủ để chứng minh năng lực ingest gần thời gian thực.

## Q2: Vì sao dùng H3 thay vì PostGIS?

PostGIS mạnh cho phân tích GIS tổng quát, nhưng bài toán nóng của Ocean Guard chỉ là kiểm tra một tọa độ có thuộc vùng cấm hay không. H3 chuyển bài toán không gian thành kiểm tra tập hợp:

```text
h3_index in RESTRICTED_ZONES
```

Phép kiểm tra này có độ phức tạp O(1), phù hợp với luồng dữ liệu liên tục. Độ phân giải H3 được quản lý trong `processor-py/config.py` và đồng bộ với file seed JSON.

## Q3: Vì sao chọn DuckDB thay vì PostgreSQL?

DuckDB là cơ sở dữ liệu nhúng dạng cột, phù hợp cho truy vấn phân tích cục bộ như lấy vị trí mới nhất, thống kê trạng thái và dựng dashboard. Dự án không cần một database server riêng, nên DuckDB giúp giảm chi phí triển khai. Nhược điểm single-writer được xử lý bằng batch insert ngắn và dashboard đọc `read_only=True`.
