# Đánh giá TEST của phương án PhoBERT đã chốt

Ngày đánh giá: 07/12/2026. Phương án được khóa trước khi nạp text/nhãn TEST:
PhoBERT fine-tune 2 tầng cuối và classifier, checkpoint epoch 2, max length 128,
tách từ Underthesea 6.8.4, ngưỡng P(task)=0,5 và P(commune|task)=0,5.
Không thử bản full/E2 context trên TEST để chọn lại model, không đổi ngưỡng
sau khi thấy kết quả. Không fine-tune hoặc cập nhật trọng số trong lượt này.

## Dữ liệu và điều kiện đánh giá

- Gold v2 đã được con người xác nhận: giữ nguyên `document_id`, unit ID, text,
  nhãn, mapping và split theo tài liệu/nhóm đã khóa.
- TEST gồm **37 annotation unit từ 12 văn bản**, có 13 unit được gán nhãn có
  nhiệm vụ. Trong 13 nhiệm vụ gold: 10 thuộc cấp xã, 3 ngoài phạm vi.
- E1 đo phát hiện nhiệm vụ ở cấp unit trên cả 37 unit.
- E2 oracle đo phạm vi cấp xã trên 13 unit có gold task=1, kể cả khi E1 bỏ sót.
- Chỉ số phụ `joint_relevant_unit` đo phát hiện unit có nhiệm vụ cấp xã sau
  khi áp cả E1 và E2, không phải trích xuất bản ghi hoặc E5 từ tài liệu gốc.
- Checkpoint đã chọn theo tiêu chí trung bình DEV E1/E2 của hai lượt joint,
  không chọn bằng TEST. DEV nhỏ và đã được dùng phát triển nhiều lần.

## Kết quả kiểm chứng

| Tác vụ | n | TP | FP | FN | TN | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| E1 phát hiện nhiệm vụ ở cấp unit | 37 | 6 | 4 | 7 | 20 | 0,6000 | 0,4615 | 0,5217 |
| E2 phạm vi cấp xã, đầu vào gold task | 13 | 9 | 3 | 1 | 0 | 0,7500 | 0,9000 | 0,8182 |
| Phát hiện unit nhiệm vụ cấp xã, E1 và E2 | 37 | 6 | 4 | 4 | 23 | 0,6000 | 0,6000 | 0,6000 |

Metric đã được tính lại trực tiếp từ prediction, khớp kết quả lưu; checksum
của toàn bộ đầu ra được kiểm tra. Có 11 unit lỗi theo hợp của lỗi E1 và lỗi
E2 oracle; không cộng chồng các lỗi ở cùng unit.

### Diễn giải đúng mức

E1 giảm từ F1 DEV 0,8571 xuống TEST 0,5217, bỏ sót 7/13 nhiệm vụ và báo nhầm
4 unit không có nhiệm vụ. Đây là bằng chứng khả năng tổng quát chưa tốt ở phạm
vi dữ liệu này, không đủ để khẳng định mô hình nhận diện đã đạt chất lượng cao.
Chưa có đánh giá đủ để quy nguyên nhân cho một yếu tố cụ thể như phân đoạn,
truncation, thiếu ngữ cảnh hoặc cỡ TRAIN.

F1 E2 oracle=0,8182 cần đọc cùng ma trận nhầm lẫn: mô hình nhận nhầm **cả 3
nhiệm vụ ngoài phạm vi** và bỏ sót 1/10 nhiệm vụ cấp xã. Specificity=0,
balanced accuracy=0,45. F1 tương đối cao gắn với phân bố 10 mẫu dương/3 mẫu âm,
không chứng minh khả năng lọc đúng nhiệm vụ ngoài phạm vi.

Chỉ số phụ F1=0,6000 cho thấy chất lượng phát hiện unit nhiệm vụ cấp xã sau
cả hai bước còn hạn chế. Không diễn giải thành độ chính xác giao đúng phòng,
trích đúng chủ thể/thời hạn/sản phẩm hoặc xử lý end-to-end từ PDF/DOCX.

Kết quả âm hoặc chưa cao vẫn là kết quả thực nghiệm có thể báo cáo trung thực.
Chưa có cơ sở tuyên bố hệ thống đạt chất lượng nghiệp vụ tốt hoặc dùng các số
DEV cao hơn thay cho TEST. Các thử nghiệm full/E2 context trước đó vẫn chỉ có
kết quả DEV, không trộn chúng vào bảng này thành một cấu hình giả định.

## Bằng chứng và lệnh đã chạy

```powershell
.\.venv\Scripts\python.exe scripts\evaluate_phobert_test.py prepare
.\.venv\Scripts\python.exe scripts\evaluate_phobert_test.py run
```

Run: `results/heldout_test/20261207_073422_237666a0/`.

- `evaluation_plan.json`: phương án, ngưỡng, preprocessing và source/model hash
  được khóa trước khi nạp nhãn TEST.
- `evaluation_source.py`, `runtime_source.py`: snapshot mã dùng để đánh giá.
- `test_access_started.json`: ghi mốc TEST được mở.
- `predictions.json`: ID, gold, probability và prediction, không có toàn văn.
- `metrics.json`, `metrics_for_paper.csv`, `errors.json`: số đo và lỗi.
- `completion.json`: trạng thái hoàn tất và hash các đầu ra.
- `evidence/heldout_test/selection_lock.json`: khóa phương án/mốc đánh giá,
  không cho tự chọn lại model hoặc chạy lượt khác để tối ưu theo TEST.

Gold SHA-256: `70c71a39885b1a67de49fe38efae2b908e2d4b99f955b3c48f9f2925fb10f252`.
Split SHA-256: `e7c1bcb29fb9657174a94a33d41cd6ebbdf4ffc9f4cf57434f4d9e4653f2908d`.

Suy luận 37 unit khoảng 5,17 giây, không gồm import/nạp model. Đây chỉ là thời
gian trên máy/cấu hình/dữ liệu này, chưa phải benchmark xử lý văn bản thực có OCR.

## Sau khi đã mở TEST

Từ thời điểm này TEST đã được sử dụng để đánh giá. Không dùng lỗi/nhãn TEST để
tối ưu rồi tiếp tục gọi điểm trên chính tập này là kết quả độc lập. Nếu phát
triển theo những gì quan sát được từ TEST, cần một tập kiểm thử mới giữ riêng
hoặc công bố rõ các lần đo tiếp là thăm dò, không chọn lọc kết quả đẹp.

Các manifest khóa split/gold cũ được giữ nguyên như lịch sử; trường
`test_evaluated=false` trong manifest tạo ngày 02/12 không còn mô tả trạng thái
hiện tại. Mốc TEST mới được ghi riêng ở artifact và tài liệu này, không sửa
manifest bất biến để tránh làm hỏng provenance.

Ứng dụng vẫn dùng checkpoint đã chọn trước TEST, có người kiểm tra/xác nhận;
không tự nâng mức tự động giao việc. Dữ liệu/trọng số/prediction ở ngoài Git.
Chưa có bộ chuẩn bản ghi nhiệm vụ và cấu hình phòng nghiên cứu được xác nhận,
nên chưa có đánh giá E3/E4/E5. Việc hoàn thiện phần đó cần nguồn và quyết định
người có thẩm quyền, không thể tự sinh gold từ dự đoán máy.
