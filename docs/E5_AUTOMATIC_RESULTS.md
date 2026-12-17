# E5 tự động trên bộ tham chiếu đã rà — ngày17/12/2026

Đã chấm trực tiếp330 prediction của pipeline PDF gốc với85 task cấp xã
trong reference116 task đã review/chốt phòng. **Không yêu cầu rà339 hàng**,
không tạo xác nhận người cho matching máy, không sửa gold hoặc TRAIN thêm.

## Kết quả thật theo giao thức tự động v1

| Mức chấm | TP | FP | FN | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|
| Phát hiện nhiệm vụ | 41 | 289 | 44 | 12,42% | 48,24% | 19,76% |
| Bản ghi đầy đủ nghiêm ngặt + phòng | 5 | 325 | 80 | 1,52% | 5,88% | 2,41% |

Điểm đầu cuối còn thấp, nhất là bản ghi đầy đủ. Giữ nguyên số đo để báo cáo
và phân tích giới hạn; không thay ngưỡng/model hoặc bỏ output để làm đẹp bảng.
31 task ngoài cấp xã trong reference không là mẫu số gold E5 cấp xã; mọi
prediction vẫn giữ trong mẫu số, kể cả output trên tài liệu âm/ngoài phạm vi.

## Giao thức chấm

- Chỉ ghép trong cùng document_id, một-một bằng Hungarian, có dummy cho
  task bỏ sót/output thừa. Không dùng phòng hoặc độ đúng field để chọn cặp.
- Một cặp đủ điều kiện khi **IoU ký tự span nguồn ≥0,5 và F1 token nội dung
  ≥0,5**; trọng số chọn cặp0,8 IoU +0,2 token F1. Không ép cặp dưới ngưỡng.
- ID segment raw mới và reference cũ được đưa về cùng tọa độ bằng document,
  source_location và toàn bộ text segment giống hệt. Nếu không ánh xạ được
  chính xác, scorer từ chối, không đoán offset. Lượt thật khớp1.342 segment.
- Field so bằng NFC và chuẩn hóa khoảng trắng, không suy diễn giá trị.
- Bản ghi nghiêm ngặt phải khớp đủ7 trường: task_text/source_actor/actor_role/
  deadline_raw/deadline_iso/deadline_type/deliverable và đúng phòng.
- Field P/R/F1 riêng tính cả unmatched và không lấy ô trống làm TP.

Giao thức ở `config/e5_auto_evaluation_v1.json`; bản lock được lưu **trước
khi tính điểm**, kèm hash reference, prediction và evaluator. Không sweep
ngưỡng.76 cặp trong gói matching cũ chỉ là gợi ý theo tiêu chí khác, không
phải76 TP; không dùng các cờ đề xuất đúng/sai của gói cũ để chấm tự động.

## Phạm vi diễn giải bắt buộc

Đây là **đánh giá E5 tự động, thăm dò, có điều kiện theo bộ tham chiếu hiện
có**, không phải test độc lập mới. Giao thức tự động được định nghĩa sau
khi đã có prediction, không được mô tả là protocol đăng ký trước inference.
Bộ tài liệu đã được xem trong quá trình phát triển.

Các trường/phòng tham chiếu có quyết định người thật. Tuy nhiên chưa có xác
nhận semantic coverage độc lập cho mọi nhiệm vụ trong toàn24 tài liệu;
`reference_semantic_coverage_confirmed=false` được giữ nguyên. Nếu reference
còn thiếu nhiệm vụ, số FP có thể bị tính cao và P/R/F1 phụ thuộc giới hạn đó.
Không tự đặt cờ đủ nguồn/gold hoặc giả339 review người để vượt gate cũ.

Workflow matching thủ công vẫn là tùy chọn cho adjudication sau này, không
chặn bộ chấm tự động v1. Không yêu cầu người dùng quay lại rà339 hàng.

## Artifact và tái lập

Output:
`results/e5_pipeline/20261217_frozen_v1/automatic_evaluation_v1/`.

- `metrics.json`: chỉ số thật và field metrics đầu cuối.
- `evaluation_protocol_LOCKED.json`: tiêu chí/hash cố định của lượt chấm.
- `automatic_pairs.json`:41 cặp đủ tiêu chí, ghi rõ do máy chấm.
- `unmatched_inventory.json`:44 gold chưa ghép và289 output chưa ghép.
- `automatic_matching.csv`: đủ inventory85 gold và330 prediction.
- `completion.json`: hash toàn bộ output; không có review người mới.

```powershell
.\.venv\Scripts\python.exe scripts/evaluate_e5_automatic.py --output results/e5_pipeline/REPRO_NEW/automatic_evaluation_v1
```

Output phải mới. Đường dẫn mặc định đọc đúng run/reference/model đã khóa;
không chạy lại TRAIN hoặc inference chỉ để chấm lại cùng prediction.

30 test E5 qua, gồm7 test scorer mới về tọa độ raw khác ID, ngưỡng biên,
matching một-một, output lặp/âm, field/phòng sai và giữ đủ FN/FP. Hậu kiểm
độc lập tính lại P/R/F1 từ số cặp/record, kiểm toàn bộ output hash và29 file
gốc không đổi. Bằng chứng: `evidence/e5_auto_eval/20261217_v1/verification.json`.
