# Rà độ phủ nguồn trước E5

Đã có gói79 ngoại lệ điền sẵn, giữ61 task cũ, tại
`data/annotations/e5_coverage_packets/20261216_source_review_v1/`.
Đọc `docs/E5_COVERAGE_PACKET.md`, mở `Mo_Goi_Ra_DoPhu_E5.cmd`.
Gói vẫn pending; chưa xác nhận toàn bộ24 văn bản đã đủ gold, chưa chấm E5.

Cập nhật ngày16/12/2026. Người dùng chỉ tự chạy TRAIN; Codex làm các bước
đọc nguồn, suy luận, thực nghiệm và kiểm chứng. Không yêu cầu người dùng
tick lại24 văn bản hoặc nhập lại61 task. Không giả xác nhận con người.

## Đã kiểm được

- Có24/24 PDF đúng hash đã khóa, tổng110 trang; giữ nguyên nguồn và gold.
- Đã render và xem toàn bộ7 trang không có segment:1 trang trắng,6 trang chỉ
  có số trang; không thấy nội dung nhiệm vụ trên7 trang này.
- Đã render và xem8 trang ít chữ native nhưng có segment:6 trang của một
  kế hoạch scan và2 trang của một giấy mời. Cả8 có nội dung đọc được và
  snapshot OCR đã có. Chưa xác minh mọi ký tự OCR hoặc semantic coverage
  của toàn bộ110 trang.
-29 file theo dõi từ audit đầu giữ nguyên hash. Không ghi document_checks,
  không sửa tasks_gold, unit labels, ID, split hoặc tạo metric E5.

## Phát hiện chặn chấm E5

Văn bản `399_KH_tuk_kiem_ke_nha_đat_0001_a23cae56` có nội dung giao việc
đọc được trên PDF và trong snapshot OCR, nhưng không có task nào trong bản
approved61 task. Ví dụ ở trang5:

1. Đầu mối hoàn thiện báo cáo tổng hợp, trình UBND phường và báo cáo theo
   thời hạn nêu trong nguồn.
2. Đơn vị văn hóa-xã hội phối hợp rà soát các cơ sở thuộc lĩnh vực phụ trách.

Đây là dấu hiệu thiếu độ phủ nhãn, không phải lỗi mất trang ở7 trang trắng.
Không được chấm output đúng trên tài liệu này như FP chỉ vì chưa có gold.
Không loại văn bản khỏi E5 để né vấn đề hoặc tự bổ sung máy thành gold.

Hai ví dụ đã lưu thành đề xuất có quote/actor/deadline nguyên văn và offset
thật: `coverage_proposals_PENDING.json`. Chưa phải danh sách đầy đủ, chưa có
task ID gold mới, không suy phòng chủ trì từ actor được nêu. Span actor lặp
được neo vào quote cụ thể, không lấy tùy tiện lần đầu trong toàn trang.

## Bằng chứng cục bộ

- Inventory cơ học: `evidence/e5_coverage_audits/20261216_initial/source_inventory.json`.
- Kết quả xem15 trang được gắn cờ, ảnh render và script ghi nhận:
  `evidence/e5_coverage_audits/20261216_visual_findings/`.
- `visual_review.json`: phạm vi chỉ15 trang được gắn cờ, reviewer=Codex,
  không ghi như con người đã xác nhận hoặc24 văn bản đã đủ gold.
- `coverage_proposals_PENDING.json`: hai ví dụ đề xuất, `human_confirmed=false`,
  không dùng để train hoặc chấm điểm.

## Bước tiếp theo

1. Tiếp tục rà nguồn theo tài liệu, trước hết hoàn thiện danh sách thiếu của
   kế hoạch399; đối chiếu các văn bản còn lại với61 task hiện có. Lập một gói
   ngoại lệ điền sẵn, có mapping/nguồn, để chỉ người dùng chốt nhãn thay đổi.
2. Giữ nguyên61 task và provenance; khi có xác nhận nhãn mới, xuất phiên bản
   gold mới riêng, không ghi đè bản approved cũ hoặc sửa unit gold ngầm.
3. Chuẩn bị/khóa pipeline E5 và chạy từ toàn bộ tài liệu gốc, không lấy quote
   gold làm đầu vào; giữ mọi output và lỗi OCR. Có thể phát triển mã trong khi
   review nguồn còn pending, nhưng chưa phát hành metric E5 đầy đủ.
4. Đề xuất ghép prediction-gold để người dùng chốt các trường hợp cần quyết
   định nhãn, rồi chấm đủ TP/FP/FN. Bộ24 tài liệu đã được xem lỗi trước đó;
   kết quả phải ghi là đánh giá đầu cuối trên bộ đã sử dụng trong nghiên cứu,
   không mô tả như test độc lập mới.

Không có nhu cầu train thêm ở bước này. E5 chưa đủ điều kiện chấm vì độ phủ
task gold còn pending; việc rà trang của Codex không tự nâng nhãn máy thành
gold được con người xác nhận.
