# Kịch Bản Bảo Vệ Đồ Án — Hỏi & Đáp

> Purpose: Provide concise thesis-defense answers for major engineering choices.
> Use when: Preparing Q&A, slides, or oral defense responses.

## Q1. Kiến trúc ingest

**Câu hỏi**

Vì sao hệ thống không sử dụng Kafka hoặc RabbitMQ mà lại truyền dữ liệu trực tiếp qua TCP?

**Trả lời**

- Ocean Guard được xác định ngay từ đầu là đồ án một nút, trong đó simulator và processor chạy trên cùng một máy; vì vậy yêu cầu chính là đường truyền ngắn, độ trễ thấp và dễ triển khai.
- TCP NDJSON đáp ứng đầy đủ bài toán hiện tại: `sim-rust` đóng vai trò client, `processor-py` nghe tại cổng `5000`, mỗi gói tin là một JSON UTF-8 kết thúc bằng ký tự xuống dòng.
- Nếu bổ sung Kafka hoặc RabbitMQ, hệ thống sẽ phải gánh thêm broker, cổng dịch vụ, chi phí bộ nhớ và thao tác vận hành; các thành phần này không làm tăng giá trị chứng minh cho phạm vi đồ án.
- Quyết định này giúp đường dữ liệu dễ giải thích trong bảo vệ: Rust Simulator → TCP → Python Polars → DuckDB → Streamlit.
- Đánh đổi được chấp nhận là không có hàng đợi bền vững kiểu broker; khi processor gián đoạn, simulator xử lý bằng cơ chế reconnect với exponential backoff.

**Tài liệu tham khảo**

- `docs/adr/0003-tcp-socket-ingest-over-kafka.md`
- `context/RULES.md`
- `context/SPEC.md`

## Q2. Chỉ mục không gian

**Câu hỏi**

Vì sao đề tài chọn H3 thay vì triển khai PostGIS hoặc phép giao cắt đa giác trực tiếp?

**Trả lời**

- Bài toán nóng của Ocean Guard là kiểm tra liên tục một tọa độ tàu có nằm trong vùng cấm hay không, thay vì xử lý các truy vấn GIS tổng quát.
- H3 biến phép kiểm tra không gian thành kiểm tra thành viên tập hợp `h3_index in RESTRICTED_ZONES`, nhờ đó độ phức tạp tại thời gian chạy là `O(1)`.
- Độ phân giải đang dùng là `H3 res-9`, tương đương xấp xỉ `0,5 km`, đủ chi tiết cho mục tiêu phát hiện vi phạm trong phạm vi đồ án.
- PostGIS mạnh hơn cho hệ thống sản xuất quy mô lớn hoặc nhiều loại truy vấn hình học, nhưng nó kéo theo thêm database server và chi phí vận hành ngoài phạm vi single-node đã chốt.
- Cách tiếp cận H3 cũng thuận lợi cho việc tái lập thí nghiệm, vì vùng cấm và water mask được tiền xử lý thành seed JSON và nạp lại nhất quán.

**Tài liệu tham khảo**

- `docs/adr/0004-h3-spatial-index-over-postgis.md`
- `context/RULES.md`
- `context/SPEC.md`

## Q3. Kho lưu trữ phân tích

**Câu hỏi**

Vì sao cơ sở dữ liệu chính của hệ thống là DuckDB thay vì PostgreSQL?

**Trả lời**

- Mục tiêu của đề tài là truy vấn phân tích cục bộ để phục vụ dashboard, xem trạng thái tàu mới nhất, hành trình, cảnh báo và tổng hợp lịch sử.
- DuckDB là cơ sở dữ liệu nhúng dạng cột, không cần cài đặt server riêng, phù hợp với môi trường demo trên một máy phát triển.
- `processor-py` được thiết kế là writer duy nhất, còn dashboard đọc với chế độ `read_only=True`; cách tổ chức này phù hợp với hạn chế single-writer của DuckDB.
- So với PostgreSQL, DuckDB giảm đáng kể chi phí thiết lập và vận hành, giúp tập trung vào đóng góp kỹ thuật dữ liệu thay vì quản trị hạ tầng.
- Đánh đổi là hệ thống chưa hướng đến workload multi-writer hoặc triển khai phân tán; đây là giới hạn đã được chấp nhận theo phạm vi luận văn.

**Tài liệu tham khảo**

- `docs/adr/0002-duckdb-for-olap.md`
- `context/RULES.md`
- `context/SPEC.md`

## Q4. Ngôn ngữ mô phỏng

**Câu hỏi**

Vì sao mô-đun giả lập tàu được viết bằng Rust kết hợp Tokio thay vì Python hoặc mô hình đa luồng truyền thống?

**Trả lời**

- Simulator phải duy trì nhiều thực thể tàu đồng thời, gửi bản tin AIS liên tục và phục vụ cả chế độ random lẫn scenario; mô hình async của Tokio phù hợp với dạng tải này hơn thread-per-vessel.
- Rust cung cấp an toàn bộ nhớ và kiểm tra kiểu mạnh tại thời điểm biên dịch, giúp giảm rủi ro lỗi runtime trong thành phần tạo dữ liệu nền cho toàn bộ pipeline.
- Quyết định này đặc biệt hữu ích cho các kịch bản cần tái lập, vì simulator hỗ trợ `SIM_SEED`, `SIM_MODE=scenario` và xuất ground truth nhất quán.
- Ở góc độ bảo vệ, Rust/Tokio thể hiện rõ lập luận kỹ thuật: ưu tiên hiệu năng, tính xác định và độ an toàn cho thành phần sinh telemetry cường độ cao.
- Dự án vẫn giữ được tính thực dụng vì phần phân tích dữ liệu và dashboard tiếp tục dùng Python, phù hợp với thế mạnh của bài toán ETL và trực quan hóa.

**Tài liệu tham khảo**

- `context/RULES.md`
- `docs/implementation/sim-rust-state.md`
- `context/THESIS.md`

## Q5. Kiểu xử lý dữ liệu

**Câu hỏi**

Vì sao hệ thống dùng Polars theo cơ chế micro-batch thay vì xây dựng streaming engine thực thụ?

**Trả lời**

- Phần processor cần thực hiện các bước xác thực bản tin, làm giàu H3, gán trip, tính cờ vi phạm và ghi vào DuckDB; các thao tác này phù hợp với mô hình batch nhỏ theo nhịp ingest.
- Polars cho phép diễn đạt rõ ràng các phép biến đổi dạng cột và đạt hiệu năng cao trong Python mà không cần kéo thêm hạ tầng streaming độc lập.
- Với mục tiêu single-node, micro-batch giúp giảm độ phức tạp triển khai đáng kể so với việc đưa vào một hệ stream processor đầy đủ.
- Độ trễ đạt được vẫn đủ để xem là gần thời gian thực trong bối cảnh demo, vì pipeline nhận TCP liên tục và flush xuống DuckDB theo batch ngắn.
- Đánh đổi là hệ thống chưa có cơ chế checkpoint, stateful stream operator hay exactly-once semantics; đây là điểm có thể mở rộng sau khi rời phạm vi đồ án.

**Tài liệu tham khảo**

- `context/RULES.md`
- `context/THESIS.md`
- `context/SPEC.md`

## Q6. Đánh giá theo kịch bản

**Câu hỏi**

Nhóm đánh giá độ chính xác của bộ phát hiện vi phạm theo cách nào, và kết quả hiện tại có ý nghĩa gì?

**Trả lời**

- Hệ thống sử dụng 8 kịch bản mô phỏng có ground truth để kiểm tra toàn bộ pipeline từ simulator, processor đến evaluator.
- Bộ đánh giá ghép bản ghi detector với ground truth trong cửa sổ thời gian `±45 giây`, sau đó kiểm tra các tiêu chí chấp nhận theo từng loại kịch bản thay vì chỉ so khớp từng dòng một cách máy móc.
- Kết quả đã được xác minh trong Session A: `2367/2367` bản ghi ground truth được ghép đúng, tương đương `100,0%` match rate.
- Toàn bộ `8/8` loại kịch bản đều đạt `PASS`, cho thấy các luật phát hiện đang khớp với hành vi mục tiêu đã định nghĩa trong scenario.
- Ý nghĩa học thuật của kết quả là đề tài không chỉ trình bày kiến trúc mà còn có bằng chứng định lượng, tái lập được, về độ đúng của detector trong các tình huống tiêu biểu.

**Tài liệu tham khảo**

- `context/STATE.md`
- `context/SPEC.md`
- `docs/implementation/sim-rust-state.md`

## Q7. Phạm vi single-node

**Câu hỏi**

Vì sao Ocean Guard chỉ triển khai ở quy mô single-node? Khi nào thì cần mở rộng sang kiến trúc phân tán?

**Trả lời**

- Quy mô single-node là quyết định có chủ đích để tối ưu cho mục tiêu tốt nghiệp: trình bày rõ đường dữ liệu, giảm chi phí vận hành và giữ khả năng chạy demo trên một máy.
- Các thành phần hiện tại đã đủ để minh họa đầy đủ vòng đời dữ liệu: ingest, xử lý, lưu trữ, truy vấn và trực quan hóa.
- Nếu chuyển sang phân tán quá sớm, luận văn sẽ phải giải quyết thêm các vấn đề broker, orchestration, đồng bộ state và vận hành cụm, làm mờ đóng góp chính về kỹ thuật dữ liệu.
- Hướng mở rộng chỉ nên đặt ra khi xuất hiện nhu cầu thực tế như nhiều nguồn AIS đồng thời, nhiều consumer độc lập, yêu cầu lưu hàng đợi bền vững hoặc quy mô người dùng vượt quá khả năng một máy.
- Khi đó có thể cân nhắc các thành phần như broker, database server hoặc triển khai tách dịch vụ, nhưng đây là bước hậu kỳ sau giai đoạn chứng minh ý tưởng.

**Tài liệu tham khảo**

- `context/RULES.md`
- `docs/thesis/business-context.md`
- `docs/adr/0001-record-architecture-decisions.md`

## Q8. Tính toàn vẹn dữ liệu

**Câu hỏi**

Ocean Guard hiện bảo vệ tính toàn vẹn dữ liệu và hỗ trợ phát hiện việc sửa đổi trái phép bản ghi hành trình bằng cách nào?

**Trả lời**

- Đồ án giải quyết bài toán toàn vẹn theo hướng thực dụng: tách biệt nguồn sinh dữ liệu, pipeline xử lý và kết quả đánh giá để người kiểm định có thể đối chiếu chéo.
- Ở chế độ scenario, simulator xuất `ground_truth.jsonl` độc lập với dữ liệu được processor ghi vào DuckDB; nhờ đó có thể so sánh detector output với nguồn chuẩn tái lập được.
- Processor áp dụng các luật xác thực và làm giàu có cấu trúc thay vì cho phép ghi tự do; điều này giảm nguy cơ sai lệch do nhập liệu tùy tiện trong quá trình demo.
- DuckDB được sử dụng theo mô hình một writer, nhiều reader, giúp giảm bề mặt xung đột ghi và đơn giản hóa việc kiểm soát thay đổi ở môi trường single-node.
- Tuy nhiên, đề tài chưa triển khai cơ chế bất biến mật mã như blockchain hay ký số; vì vậy khả năng chống chỉnh sửa hậu kiểm mới dừng ở mức kiểm tra đối soát và tái lập thí nghiệm, chưa phải non-repudiation hoàn chỉnh.

**Tài liệu tham khảo**

- `docs/thesis/business-context.md`
- `context/RULES.md`
- `context/SPEC.md`
- `context/STATE.md`

## Khung Trình Bày Kết Quả Đánh Giá Kịch Bản

### Methodology

Ocean Guard được đánh giá bằng phương pháp scenario-based evaluation. Mỗi kịch bản mô phỏng một hành vi hàng hải cụ thể, đồng thời sinh ground truth độc lập từ simulator. Processor xử lý luồng AIS/VMS như trong vận hành bình thường, sau đó evaluator đối chiếu kết quả phát hiện với ground truth trong một cửa sổ thời gian cho phép.

### Scenarios

Tập kiểm thử hiện gồm `8` loại kịch bản, bao phủ cả trường hợp vi phạm thật và trường hợp không nên bị gắn cờ, nhằm quan sát đồng thời false positive và false negative. Các kịch bản này được chạy tuần tự, hợp nhất ground truth và kiểm tra theo tiêu chí chấp nhận riêng cho từng loại.

### Metrics

- Match rate giữa detector output và ground truth trong cửa sổ `±45 giây`
- Độ chính xác trường dữ liệu theo logic của từng kịch bản
- Tỷ lệ kịch bản đạt tiêu chí chấp nhận ở mức scenario

### Results

- Tổng số bản ghi ground truth: `2367`
- Tổng số loại kịch bản: `8`
- Detector match rate: `2367/2367 = 100,0%`
- Scenario acceptance: `8/8 PASS`

Kết quả này cho thấy trong phạm vi bộ dữ liệu mô phỏng hiện tại, toàn bộ pipeline của Ocean Guard tái hiện đúng các hành vi mục tiêu và không bỏ sót kịch bản nào trong tập đánh giá chính thức.

### Threats to Validity

- Ground truth được sinh từ simulator của chính hệ thống, nên kết quả phản ánh độ đúng trong môi trường mô phỏng nhiều hơn là tính khái quát đối với dữ liệu AIS thực tế.
- Cửa sổ ghép `±45 giây` phù hợp với mô hình tick hiện tại, nhưng có thể cần hiệu chỉnh nếu tốc độ phát bản tin hoặc độ trễ hệ thống thay đổi.
- Tám kịch bản là tập tiêu biểu cho phạm vi luận văn, chưa bao phủ hết các biến thể hành vi ngoài thực địa.

## Hạn Chế Và Hướng Phát Triển

- Hệ thống mới dừng ở kiến trúc single-node, nên giới hạn về khả năng mở rộng ngang.
  Hướng phát triển: tách ingest, processing và serving thành các dịch vụ độc lập khi có nhu cầu tải lớn hơn.
- Nguồn dữ liệu hiện tại chủ yếu là mô phỏng và seed lịch sử, chưa phải luồng AIS/VMS thật từ thiết bị ngoài thực địa.
  Hướng phát triển: tích hợp nguồn feed thật hoặc bộ dữ liệu đối chuẩn từ cơ quan quản lý để đánh giá ngoại suy.
- Tập scenario tuy đạt `8/8 PASS` nhưng vẫn hữu hạn, chưa đại diện cho toàn bộ biến động biển, thời tiết và hành vi tàu.
  Hướng phát triển: mở rộng thư viện kịch bản, thêm stress test, drift test và các tình huống tín hiệu nhiễu.
- Cơ chế đảm bảo toàn vẹn dữ liệu mới ở mức đối soát và tái lập thí nghiệm, chưa cung cấp bằng chứng bất biến mật mã.
  Hướng phát triển: bổ sung chữ ký số, audit trail hoặc cơ chế anchoring bất biến nếu bài toán được nâng lên mức triển khai thực tế.
- Dashboard hiện ưu tiên giám sát vận hành và demo, chưa tập trung vào phân tích chuyên sâu hoặc báo cáo quản trị.
  Hướng phát triển: bổ sung bộ lọc phân tích, báo cáo xuất bản và so sánh lịch sử khi phạm vi sản phẩm được mở rộng.
