# Bộ Câu Hỏi Phản Biện — Đồ Án Ocean Guard

> Tài liệu ôn bảo vệ đồ án tốt nghiệp. Soạn theo góc nhìn giảng viên phản biện,
> bám sát cả **báo cáo** (`BaoCaoDoAn-OceanGuard.docx`) lẫn **code thực tế**
> (`processor-py/transformer.py`, `behavior.py`, `config.py`, `benchmarks/results/summary.md`).
>
> Cấu trúc: A) Khung biện luận cốt lõi · B) Câu hỏi biện luận · C) Câu hỏi làm rõ ·
> D) Điểm yếu & cách phòng thủ · E) Checklist demo · F) Câu hỏi bẫy nâng cao.

---

## ⚠️ Cảnh báo đọc trước: mâu thuẫn Báo cáo ↔ Code

Báo cáo (mục 3.2.6 và 5.3) mô tả bộ phát hiện đánh bắt như chỉ là *"ngưỡng tốc độ
0,5–5,0 hải lý/giờ — một heuristic thô"*. **Code thật** (`behavior.py`) lại là **mô hình
chấm điểm đa yếu tố** (`fishing_score`):

| Yếu tố | Điều kiện | Điểm |
|--------|-----------|------|
| Tốc độ trung bình | `0.5 ≤ avg_speed ≤ 6.0` hl/g | +0.25 |
| Đổi hướng | `avg_turn ≥ 25°` hoặc `total_turn ≥ 120°` | +0.25 |
| Độ uốn lượn | `sinuosity ≥ 1.8` | +0.20 |
| Lặp ô H3 | `h3_revisit ≥ 2` | +0.15 |
| Quay vòng | `loop_like` (path≥0.4nm, straight≤0.35nm, sinuosity≥1.8) | +0.20 |

→ `suspected_fishing` khi `fishing_score ≥ 0.55` (cửa sổ 15 phút, tối thiểu 3 điểm).

**Hệ quả:** code *tinh vi hơn* báo cáo đang khai, và dải tốc độ thật là `0.5–6.0` chứ
không phải `0.5–5.0`. **Phải sửa báo cáo trước khi nộp bản cuối** — nếu không, phản biện
đọc code sẽ bắt được điểm vênh và mất uy tín. Sửa Bảng 3.8 + mục 3.2.6/5.3 cho khớp code.

---

## PHẦN A — Khung biện luận cốt lõi

Mạch logic 4 bước phải trình bày dứt khoát:

| Bước | Hội đồng hỏi | Câu trả lời 1 dòng |
|------|--------------|--------------------|
| **1. Vấn đề?** | IUU "thẻ vàng" gây thiệt hại; AIS rời rạc, rà soát thủ công chậm; thiếu công cụ giám sát realtime chi phí thấp. | "Bài toán là *phát hiện sớm* dấu hiệu đánh bắt trong vùng cấm, trên *luồng* dữ liệu lớn, *không cần* hạ tầng đám mây đắt tiền." |
| **2. Có giải quyết?** | Có — ở mức **proof-of-concept**, không phải sản phẩm vận hành. | "Em chứng minh *tính khả thi kỹ thuật* của hướng AIS + H3 + OLAP, không claim thay thế hệ thống quốc gia." |
| **3. Giải quyết thế nào?** | Pipeline 4 tầng tách biệt: Rust sim → TCP → Python processor (H3 + rule-based) → DuckDB → Streamlit. | "Biến Point-in-Polygon O(n) thành tra cứu tập hợp O(1) bằng H3; tách tầng theo single-writer của DuckDB." |
| **4. Khả thi thực tế?** | Một phần — đã kiểm *robustness* trên 40.000 bản ghi GFW thật; *chưa* đo độ chính xác thực địa & độ trễ E2E. | "Em phân biệt rõ *spec-conformance* (đạt 100%) với *field accuracy* (chưa có) — nêu trung thực phần chưa chứng minh." |

> **Nguyên tắc sống còn:** mọi lần bị hỏi "hệ thống chính xác không?", KHÔNG nói 100% hay 8/8.
> Phải nói: *"Đó là độ tuân thủ đặc tả trên dữ liệu tự sinh, không phải độ chính xác thực địa."*

---

## PHẦN B — Câu hỏi BIỆN LUẬN (thách thức tiền đề & giá trị đề tài)

### B1. Dữ liệu là *giả lập*. Đồ án chứng minh được điều gì có giá trị thực?
Đồ án không chứng minh *độ chính xác phát hiện* (cần dữ liệu thật có nhãn) mà chứng minh
*tính khả thi kiến trúc*. Simulator cho phép tạo **ground-truth có kiểm soát** (8 kịch bản,
2.367 bản ghi) — điều dữ liệu thật không có. Để chứng minh không "chết" ngoài mô phỏng, đã
nạp **40.000 bản ghi AIS thật từ GFW (6.679 tàu cờ VN, 2024)** qua đúng pipeline → chạy
trọn vẹn không lỗi. Tức: *logic* kiểm bằng dữ liệu giả lập có nhãn, *độ bền* kiểm bằng dữ liệu thật.

### B2. Tại sao không dùng học máy như GFW (~90%) mà dùng rule-based?
(1) **Giải thích được** — mỗi cảnh báo truy ra lý do cụ thể, phù hợp giám sát cần kiểm chứng
pháp lý; ML là hộp đen. (2) **Không cần dataset lớn có nhãn** — VN chưa có. (3) Con số 90%
của GFW trên *dữ liệu thật có nhãn*, không so trực tiếp với con số tuân thủ đặc tả của em
(mục 4.3). Hướng nâng cấp ML đã đề xuất ở 5.4.

### B3. Chạy 1 máy (localhost). Khả thi với hàng chục nghìn tàu cá VN?
Phạm vi là *single-node proof-of-concept* (NFR5) — chứng minh hướng tiếp cận *trước khi* tốn
kém phân tán. Kiến trúc **sẵn sàng mở rộng**: 4 tầng giao tiếp một chiều, không chia sẻ trạng
thái → processor nhân bản theo sharding MMSI, DuckDB thay bằng kho phân tán mà *không đổi logic
nghiệp vụ*. Thừa nhận chưa đo điểm bão hòa thật (5.3) vì simulator mới là yếu tố giới hạn
(`sleep_ms.max(500)` → trần 2 msg/s/tàu); đề xuất test 2.000–5.000 tàu ở 5.4.

### B4. Hệ thống chỉ "làm nổi bật tàu khả nghi" — hơn gì cán bộ tự nhìn bản đồ?
Khác biệt: **tự động hóa + gần thời gian thực**. Tự chuẩn hóa tín hiệu, suy luận hành vi, đối
chiếu vùng cấm O(1), *chủ động đẩy cảnh báo*. Đặc biệt **Innocent Passage** lọc báo động giả:
tàu *quá cảnh* qua vùng cấm không bị gắn cờ, chỉ tàu *đang đánh bắt* trong vùng cấm mới bị —
giảm tải cán bộ so với cảnh báo "có tàu trong vùng cấm" đơn thuần.

### B5. Tên "thời gian thực" nhưng E2E latency để N/A. Claim có cơ sở?
Dùng *"gần thời gian thực"* (near-real-time), không phải hard real-time. Bằng chứng gián tiếp:
531 msg/s không tồn đọng, 0 parse error ở mọi mức tải, micro-batch ghi DuckDB. **Thừa nhận
thẳng** đây là phép đo quan trọng nhất còn thiếu — do lỗi xử lý múi giờ làm mẫu đo bị loại
(mục 4.6). Để trống minh bạch thay vì điền số phỏng đoán; ưu tiên #1 ở 5.4. *(Nếu kịp: fix
timezone và đo trước buổi bảo vệ.)*

---

## PHẦN C — Câu hỏi LÀM RÕ (kiểm tra độ sâu kỹ thuật)

### C1. Giải thích chính xác `is_violation`. Tàu trong vùng cấm có luôn bị gắn cờ?
Không. `is_violation = (nav_status == 7 OR activity_state == "suspected_fishing") AND
(h3_index ∈ RESTRICTED_ZONES)` (`transformer.py:280-283`). Vị trí trong vùng cấm là *điều
kiện cần, không đủ* — phải kèm dấu hiệu đánh bắt (Innocent Passage). `is_outside_zone` tính
**độc lập** để tránh nhập nhằng ngữ nghĩa.

### C2. "Suspected_fishing" quyết định thế nào? *(câu lộ mâu thuẫn báo cáo–code)*
Không phải một ngưỡng tốc độ đơn — là **mô hình chấm điểm cộng dồn** trên cửa sổ 15 phút (xem
bảng đầu tài liệu). `fishing_score ≥ 0.55` → `suspected_fishing`. *(Báo cáo mô tả thiếu — cần sửa.)*

### C3. H3 nói O(1) — tại sao? Cái giá phải trả?
O(1) vì ô vùng cấm **tiền xử lý một lần** thành `set`; mỗi kiểm tra là một hash lookup `is_in`,
không phụ thuộc số đỉnh đa giác (khác Point-in-Polygon O(n)). Cái giá: **sai số biên** ~174 m
ở Res-9 (ô vắt qua ranh giới tính dư/thiếu). Chấp nhận được vì mục tiêu là *làm nổi bật để rà
soát*, không phân định ranh giới pháp lý. Giảm bằng multi-resolution nhưng đồ án cố định Res-9.

### C4. Tại sao DuckDB chứ không PostgreSQL/PostGIS? Ràng buộc lớn nhất?
Tải là **OLAP append-heavy + read-heavy** — đúng sở trường columnar-vectorized của DuckDB,
*in-process* không cần server, hợp 1 máy. Ràng buộc lớn nhất: **single-writer**. Xử lý: Processor
độc quyền ghi, Dashboard read-only → khớp giao tiếp một chiều.

### C5. ERD dùng MMSI liên kết logic, không FK vật lý. Vì sao? Rủi ro?
Tải append-heavy + single-writer → cưỡng chế FK mỗi lần ghi là chi phí thừa; toàn vẹn đảm bảo
ở **tầng xử lý**. Rủi ro: MMSI **không tuyệt đối** — trùng, sai cấu hình, spoofing (GFW cũng
cảnh báo). Giảm thiểu: kiểm định dạng MMSI, dùng cặp `(MMSI, timestamp)`, loại trùng. Xử lý
triệt để spoofing là *giới hạn đã ghi nhận* (5.3).

### C6. Type 99 "Zone Alert" có phải chuẩn AIS?
Không. Type 1/5/18/24 là chuẩn ITU-R M.1371; **Type 99 là sự kiện nghiệp vụ nội sinh** do tầng
xử lý tạo ra, không phải tín hiệu thu từ tàu. Tách bạch để tránh nhầm dữ liệu đầu vào với sự kiện hệ thống.

### C7. Reconnect 29,5 giây — có phải lỗi hiệu năng?
Không, là **tham số thiết kế**. Exponential backoff (`base=1s`, `cap=30s`). Phân bố lưỡng cực:
~0,5s hoặc ~29,5s. Báo cáo theo *điển hình + worst-case* (n=5 nhỏ, phân bố không chuẩn). Khẳng
định được: hệ thống *luôn tự phục hồi*, không chết sau gián đoạn (NFR3).

### C8. Trip_id phân đoạn hành trình theo quy tắc nào?
Theo khoảng trống thời gian: MMSI vắng tín hiệu > `TRIP_GAP_HOURS` (6h) → mở chuyến mới,
`trip_id = f"{mmsi}_{epoch}"`. Trạng thái giữ xuyên batch trong `_vessel_state`.

---

## PHẦN D — Điểm yếu examiner SẼ đánh & cách phòng thủ

### D1. ⚠️ Mâu thuẫn báo cáo ↔ code (sửa NGAY)
Báo cáo: "ngưỡng 0,5–5,0 heuristic thô". Code: scoring 5 yếu tố, dải 0,5–6,0. → Sửa Bảng 3.8
+ mục 3.2.6/5.3 mô tả đúng. Việc này *làm mạnh* đồ án.

### D2. Field-level match chỉ 36–66%
Field-level là thước đo *nghiêm ngặt nhất* (mọi trường khớp tuyệt đối). Trường *quyết định*
(đánh bắt/vi phạm) buộc khớp — nếu không kịch bản đã không PASS. Phần lệch ở trường *dẫn xuất/phụ
trợ* (mức rủi ro theo ngưỡng, H3 giáp ranh, trip_id) — không đổi kết luận hành vi. 36–66% phản
ánh *độ chặt phép so*, không phải sai sót cốt lõi.

### D3. E2E latency & CPU/RAM để N/A
Thành thật là điểm cộng. **Nếu kịp**: fix lỗi timezone (`datediff('millisecond', timestamp,
ingest_time)`) và chạy `bench_resources.py` (`pip install psutil`) → biến điểm yếu thành điểm mạnh.

### D4. Dữ liệu thật ra 0 cảnh báo
Con số 0 phản ánh *độ phân giải dữ liệu*, không phải năng lực. GFW *gộp theo ngày, lưới 0,1°*,
mất vận động tức thời → detector hành vi không có chuỗi để kích hoạt. Thử nghiệm tách biệt (vùng
cấm trùng quỹ đạo thật) → 25/25 gắn cờ đúng → nhánh phát hiện chạy đúng. 0 là *kết quả hợp lệ
theo Innocent Passage*, không phải bug.

### D5. Throughput 531 msg/s là trần simulator, không phải processor
Đúng, đã ghi rõ (4.2). Khẳng định được: toàn dải tải processor xử lý hết, không tồn đọng, 0
parse error → *chưa thấy nghẽn*. Điểm bão hòa thật cần bộ phát tải cao hơn — giới hạn đã nêu.

### D6. Không có xác thực/phân quyền
Có chủ đích — công cụ cục bộ 1 người dùng (3.1.1, 3.4). Đa người dùng cần xác thực + audit log
(5.4). Là *quyết định phạm vi*, không phải thiếu sót.

### D7. Blockchain "đã thiết kế nhưng chưa hiện thực"
Giữ đúng một câu: "Ý tưởng mở rộng mức thiết kế cho truy xuất nguồn gốc, *không* trong phạm vi
hiện thực" (1.4.5, 5.4). **Đừng** để trong phần đóng góp/kết quả. Nếu bị hỏi sâu → khẳng định future work.

### D8. Ngưỡng score là heuristic — cơ sở khoa học?
Dựa Kroodsma et al. (2018, *Science*): hành vi đánh bắt suy từ tốc độ thấp + đổi hướng. Vận
dụng thành nhiều đặc trưng (sinuosity, đổi hướng, lặp ô) thay vì 1 ngưỡng, giảm dương tính giả.
*Con số* cụ thể (0.55, 25°) là hiệu chỉnh thực nghiệm chưa tối ưu trên dữ liệu thật — giới hạn,
hướng ML ở 5.4.

---

## PHẦN E — Checklist CHỨNG MINH "hoạt động tốt" tại buổi bảo vệ

**Phải có (bắt buộc):**
1. ✅ Demo live 3 tiến trình đúng thứ tự (processor → simulator 500 tàu → dashboard).
2. ✅ Cho thấy 3 violator (V1 vùng cấm, V2 ngoài EEZ, V3 nhảy vị trí/tắt AIS) với màu rủi ro đúng.
3. ✅ Chạy evaluator live: `8/8 PASS`, `2367/2367` — và *tự nói trước* "đây là spec-conformance".
4. ✅ Bench conformance 140/140 + giải thích TP=40 / FP=0 / FN=0.
5. ✅ Thử nghiệm vùng cấm trùng quỹ đạo thật 25/25 — bằng chứng nhánh vi phạm chạy trên dữ liệu thật.

**Nên có (gây ấn tượng, nếu kịp):**
6. 🔧 Fix lỗi timezone → đo E2E latency (dù chỉ p50/p95).
7. 🔧 Đo CPU/RAM bằng `psutil` → chứng minh "chạy nhẹ trên máy cá nhân".
8. 📄 Sửa mâu thuẫn D1 trong báo cáo trước khi nộp bản cuối.

**3 câu thần chú phản xạ:**
- *"Đây là độ tuân thủ đặc tả, không phải độ chính xác thực địa."*
- *"Số 0 / N/A là minh bạch về giới hạn, không phải lỗi che giấu."*
- *"Đề tài là proof-of-concept chứng minh khả thi kỹ thuật, không phải sản phẩm vận hành."*

---

## PHẦN F — Câu hỏi BẪY nâng cao (examiner hỏi xoáy để kiểm tra "hiểu thật")

Đây là loại câu hỏi examiner kỳ cựu dùng để phân biệt sinh viên *hiểu sâu* với sinh viên
*học thuộc*. Mỗi câu kèm cái bẫy và cách thoát.

### F1. "DuckDB có đảm bảo ACID không? Nếu processor crash giữa batch insert thì sao?"
**Bẫy:** tưởng DuckDB chỉ là "file đọc nhanh", không có giao dịch.
**Trả lời:** DuckDB **có ACID**, hỗ trợ transaction MVCC. Mỗi `executemany` batch chạy trong một
transaction — crash giữa chừng thì batch đó *rollback*, DB không ở trạng thái nửa vời. Mất mát tối
đa là *một micro-batch chưa commit* từ phía simulator, không phải hỏng DB. Đánh đổi đã chấp nhận
trong phạm vi PoC: em ưu tiên *at-least-once* ở mức pipeline hơn *exactly-once* phức tạp.

### F2. "Vectorized execution là gì? Khác gì xử lý từng dòng? Đừng nói chung chung."
**Bẫy:** trả lời "nhanh hơn vì cột" mà không giải thích cơ chế.
**Trả lời:** Thay vì vòng lặp xử lý từng hàng (tuple-at-a-time, mỗi giá trị một lần gọi hàm →
nhiều cache miss, overhead diễn giải), DuckDB xử lý **một "vector" ~1024–2048 giá trị cùng cột
trong một lần** trên dữ liệu liền kề trong bộ nhớ. Lợi ích: tận dụng *CPU cache locality*, *SIMD*,
giảm số lần gọi hàm/branch. Đây là điểm giữa giữa Volcano model (chậm) và full materialization (tốn RAM).

### F3. "H3 là lục giác, nhưng quả cầu không lát kín được bằng lục giác. Vậy có lỗ hổng không?"
**Bẫy:** câu hỏi hình học sâu — nhiều SV không biết.
**Trả lời:** Đúng — theo định lý Euler, không thể lát mặt cầu *chỉ* bằng lục giác. H3 dựng trên
**icosahedron (20 mặt tam giác)** chiếu ra, và buộc phải có đúng **12 ngũ giác (pentagon)** tại
các đỉnh icosahedron. H3 cố tình đặt 12 pentagon này **rơi vào vùng biển/đại dương** để hiếm khi
ảnh hưởng dữ liệu đất liền. Với vùng biển VN (gần xích đạo, xa các pentagon), méo dạng (area
distortion) là nhỏ và không ảnh hưởng kết luận. Đây là giới hạn lý thuyết em *biết* nhưng nằm
ngoài phạm vi ảnh hưởng thực tế của đề tài.

### F4. "TCP là stream không có ranh giới bản tin. Làm sao tách đúng từng JSON khi gói bị chẻ?"
**Bẫy:** kiểm tra hiểu về *message framing* — lỗi kinh điển của người mới làm socket.
**Trả lời:** Em dùng **NDJSON (newline-delimited JSON)**: mỗi bản tin một dòng kết bằng `\n`.
Ingestor giữ một *buffer*, đọc từng chunk TCP, *nối vào buffer*, rồi tách theo `\n` — phần dư
(dòng chưa trọn) giữ lại chờ chunk sau. Nhờ vậy gói bị chẻ giữa dòng (TCP segmentation) vẫn ghép
đúng. Báo cáo mục 4.4 đã xác nhận: "không lỗi kể cả qua TCP với gói bị chẻ giữa dòng".

### F5. "Vì sao bắt buộc polars, cấm pandas? Pandas phổ biến hơn mà."
**Bẫy:** kiểm tra lựa chọn công nghệ có *lý do kỹ thuật* hay chỉ theo trend.
**Trả lời:** (1) Polars dựng trên **Apache Arrow columnar** + lõi Rust **đa luồng**, còn pandas
đơn luồng, nhiều thao tác copy. (2) Polars có **lazy/expression API** tối ưu cả query, hợp ETL
theo lô. (3) Nhất quán với triết lý OLAP-columnar của toàn pipeline (cùng "ngôn ngữ" với DuckDB
qua Arrow → zero-copy). Với tải append-heavy theo batch, polars cho throughput cao hơn và bộ nhớ
ổn định hơn.

### F6. "Tokio chạy concurrency hay parallelism? 500 tàu = 500 thread à?"
**Bẫy:** lẫn lộn concurrency vs parallelism, async task vs OS thread.
**Trả lời:** **Không** — không phải 500 OS thread (tốn tài nguyên, context-switch đắt). Mỗi tàu
là một **async task nhẹ** (state machine, vài KB), được Tokio điều phối **cooperative scheduling**
trên một *thread pool nhỏ* (thường = số core). Đây chủ yếu là **concurrency** (xen kẽ tác vụ
I/O-bound — phần lớn thời gian tàu đang `sleep` chờ tick); parallelism chỉ ở mức thread pool.
Vì workload là I/O-bound (gửi socket rồi chờ), mô hình async cho phép hàng trăm–nghìn tàu với
tài nguyên thấp.

### F7. "Bạn xử lý theo event-time hay processing-time? Tàu gửi tín hiệu trễ thì sao?"
**Bẫy:** khái niệm cốt lõi của stream processing.
**Trả lời:** Cửa sổ hành vi 15 phút trong `behavior.py` dùng **event-time** (`timestamp` của bản
tin), sắp xếp theo `_ts` rồi cắt cửa sổ — đúng nguyên tắc xử lý dữ liệu trễ/đảo thứ tự. Tuy nhiên
em *chưa* hiện thực **watermark** đầy đủ: bản tin đến quá trễ sau khi cửa sổ đã đẩy có thể bị bỏ.
Đây là đơn giản hóa hợp lý cho PoC; hệ thống production cần watermark + allowed-lateness.

### F8. "Pipeline đảm bảo exactly-once, at-least-once hay at-most-once? Trùng bản ghi xử lý sao?"
**Bẫy:** semantics phân phối — đa số PoC né câu này.
**Trả lời:** Mức **at-least-once** — nếu mất kết nối, simulator reconnect và có thể phát lại; em
*không* claim exactly-once. Khử trùng dựa **idempotency key `(MMSI, timestamp)`**: hai bản ghi
cùng cặp này được coi là một, validator loại trùng. Vậy dù phát lại, kết quả phân tích vẫn nhất
quán. Exactly-once thật cần transaction phối hợp đầu-cuối (ngoài phạm vi).

### F9. "Water mask để làm gì? Khác restricted zone thế nào? Tàu trên cạn bị tính sao?"
**Bẫy:** kiểm tra hiểu mô hình không gian — dễ lẫn 2 tập H3.
**Trả lời:** Hai tập H3 *độc lập*: `RESTRICTED_ZONES` (vùng cấm — gắn `is_violation`) và
`WATER_CELLS` (mặt nước hợp lệ thuộc vùng giám sát VN). `is_outside_zone = NOT in_water AND NOT
in_restricted` (`transformer.py:209-225`) — đánh dấu tàu *ngoài vùng giám sát*. Ô đất liền không
nằm trong water mask → nếu một bản ghi rơi vào đó (lỗi GPS/spoof) sẽ thành outside_zone, không
thành vi phạm — đúng ý nghĩa. Restricted được ưu tiên hơn outside.

### F10. "Micro-batch giảm chi phí ghi đĩa, nhưng nó *thêm* độ trễ. Hai mục tiêu mâu thuẫn — bạn cân bằng sao?"
**Bẫy:** đẩy vào thế phải thừa nhận đánh đổi.
**Trả lời:** Đúng, đây là đánh đổi **latency ↔ throughput** kinh điển. Ghi từng bản ghi → latency
thấp nhất nhưng I/O đĩa đắt (mỗi insert một fsync); ghi lô lớn → throughput cao nhưng latency tăng
theo kích thước lô. Em chọn **micro-batch** (lô *nhỏ*) làm điểm cân bằng: đủ nhỏ để giữ độ trễ ở
mức "gần thời gian thực", đủ gộp để tránh fsync mỗi bản ghi. Con số độ trễ chính xác đáng lẽ
chứng minh được bằng phép đo E2E — đó là lý do phép đo này quan trọng và em đã nêu là việc còn thiếu (4.6).

### F11. "Innocent Passage là luật cho tàu *nước ngoài*. Tàu cá VN trong vùng biển VN có áp dụng nguyên tắc đó không?"
**Bẫy:** câu hỏi pháp lý sắc — bắt lỗi áp dụng UNCLOS sai ngữ cảnh.
**Trả lời:** Chính xác về mặt UNCLOS, Innocent Passage áp cho tàu nước ngoài qua lãnh hải. Trong
đề tài em dùng nó như **nguyên lý thiết kế logic** ("hiện diện ≠ vi phạm; phải kèm hành vi đánh
bắt"), không phải tuyên bố pháp lý về quyền đi lại. Mục tiêu là *giảm dương tính giả* cho tàu quá
cảnh hợp pháp qua vùng cấm khai thác (ví dụ luồng hàng hải cắt qua khu bảo tồn). Cách diễn đạt
trong báo cáo nên làm rõ đây là *vận dụng nguyên lý*, không phải hiện thực hóa điều khoản luật.

### F12. "Nếu tàu tắt AIS để né, hệ thống của bạn vô dụng. Vậy giá trị thực còn lại là gì?"
**Bẫy:** đánh vào điểm yếu cố hữu của mọi hệ AIS.
**Trả lời:** Đúng, AIS-off là điểm mù *cố hữu* của mọi hệ dựa AIS (kể cả GFW). Nhưng (1) chính
*hành vi tắt AIS đột ngột* là tín hiệu khả nghi — violator V3 mô phỏng đúng việc này
(`position_quality=unreliable` khi nhảy vị trí). (2) Giá trị còn lại: giám sát *đa số tàu tuân
thủ bật AIS*, và *làm tốn kém hơn* việc né tránh. (3) Hướng phát triển (5.4): tích hợp **VMS**
(thiết bị niêm phong, khó tắt) bổ trợ AIS để giảm điểm mù. Em không claim bắt được 100% — claim
là *nâng chi phí vi phạm và phủ phần lớn đội tàu tuân thủ*.

### F13. "Bạn nói O(1) cho mỗi lookup. Nhưng dựng tập restricted H3 từ polygon tốn bao nhiêu? Có thật sự rẻ không?"
**Bẫy:** chỉ khoe O(1) lookup mà quên chi phí tiền xử lý.
**Trả lời:** Tiền xử lý polygon → tập H3 (`polyfill`) là O(số ô phủ) và chạy **một lần offline**
(scripts seed), không nằm trong đường nóng realtime. Chi phí này *khấu hao* trên hàng triệu lookup
sau đó. Đánh đổi: tốn RAM giữ tập H3 (mỗi ô ~8 byte/uint64) — với vùng biển VN ở Res-9 vẫn nhỏ,
vừa RAM máy cá nhân. Nếu vùng cực lớn ở Res cao → RAM tăng, lúc đó cân nhắc multi-resolution.

### F14. "Confidence/fishing_score trông như xác suất nhưng là tổng heuristic. Nói nó là 'xác suất' có gây hiểu nhầm không?"
**Bẫy:** tính trung thực khoa học của con số.
**Trả lời:** Câu hỏi xác đáng. `fishing_score` **không phải xác suất hiệu chỉnh** (calibrated
probability) — nó là *điểm tin cậy dạng heuristic* cộng dồn từ các đặc trưng. Docstring
`behavior.py` ghi rõ: *"returns an explainable probability-style signal. It does not claim legal
certainty"*. Em trình bày nó như *chỉ báo để xếp ưu tiên rà soát*, không phải xác suất thống kê.
Muốn thành xác suất thật cần huấn luyện + calibration trên dữ liệu có nhãn (hướng 5.4).

### F15. "Toàn bộ đánh giá dùng nhãn *do chính bạn sinh ra theo quy tắc đang kiểm*. Đây có phải lập luận vòng (circular) không?"
**Bẫy:** câu hỏi phương pháp luận nặng ký nhất — đánh vào tính giá trị của toàn bộ Chương 4.
**Trả lời:** Em thừa nhận thẳng đây là **giới hạn phương pháp**, và báo cáo *chủ động* nêu ra
(4.1, 4.3, 5.3) thay vì giấu. Nó **không** chứng minh độ chính xác thực địa — chỉ chứng minh
**hệ thống hiện thực đúng đặc tả đã định nghĩa** (spec-conformance), tức *không có bug logic giữa
thiết kế và code*. Đó là một câu hỏi *khác và hợp lệ*: "code có làm đúng điều ta định nghĩa
không?". Để phá vòng lặp, cần nhãn *độc lập* từ dữ liệu thật — em xác định rõ đây là việc chưa
làm và là ưu tiên nghiên cứu tiếp theo (5.4). Chính sự phân biệt minh bạch *conformance vs
accuracy* này là điểm trung thực khoa học của đồ án.

### F16. "Pipeline của bạn là ETL hay ELT? Bảng tên `raw_vms` nhưng chứa toàn cột dẫn xuất — mâu thuẫn không?"
**Bẫy:** hai bẫy lồng nhau — (1) gọi nhầm ELT vì "load vào warehouse" nghe giống ELT; (2) tên bảng
`raw_vms` gợi ý dữ liệu thô trong khi schema có ~20 cột enriched.
**Trả lời:** Đây là **ETL** (chính xác hơn: *streaming micro-batch ETL*): dữ liệu được validate,
tính H3, gán `trip_id`, phân tích hành vi **trong process Python (Polars) trước khi** ghi vào
DuckDB — Transform đứng trước Load. ELT đúng nghĩa phải load dữ liệu thô vào warehouse trước rồi
transform bằng SQL bên trong. Em chọn ETL có chủ đích: (1) transform là **stateful theo thời gian
thực** — `trip_id` cần trạng thái chuyến qua các batch, behavior detector cần lịch sử 30 phút theo
MMSI — phù hợp giữ trong process hơn là chạy lại SQL batch; (2) DuckDB là **single-writer**, nên
enrich xong mới ghi một lần giúp giảm số lần chạm DB và tránh tranh chấp lock với dashboard.
Về tên bảng: em thừa nhận `raw_vms` là **tên lịch sử không còn chính xác** — bảng chứa bản ghi
*đã validate + enriched* (spec đã ghi chú rõ). "Raw" ở đây nên hiểu là *bản ghi ở mức message,
chưa tổng hợp* (mỗi dòng = một position report), đối lập với các view/aggregation ở tầng dashboard.

---

> **Tổng kết tinh thần phòng thủ:** đồ án mạnh ở *trung thực về giới hạn* và *kiến trúc rõ ràng*,
> yếu ở *chưa có bằng chứng độ chính xác thực địa & độ trễ*. Đừng phòng thủ những thứ không phòng
> thủ được (dữ liệu giả lập, latency N/A) — hãy *thừa nhận + chỉ ra đã nêu trong báo cáo + nêu
> hướng khắc phục*. Sự thành thật có kiểm soát thắng mọi nỗ lực che giấu.
