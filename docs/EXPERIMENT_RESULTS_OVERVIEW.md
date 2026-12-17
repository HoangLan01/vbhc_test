# Bảng tổng hợp kết quả E1–E5 hiện có

Đối chiếu ngày17/12/2026 từ artifact metric, không lấy số trong ảnh bảng mẫu
làm kết quả. Bảng này là **inventory kết quả khác phạm vi**, chưa phải bảng
so sánh thống nhất trên một bộ test độc lập. Không thay TEST bằng DEV cao hơn.

| Tác vụ / phương pháp | P (%) | R (%) | F1 / Top-1 (%) | Phạm vi |
|---|---:|---:|---:|---|
| E1: Luật/regex | — | — | — | Chưa có lượt đo cùng TEST37 unit trong bảng này |
| E1: PhoBERT | 60,00 | 46,15 | 52,17 F1 | TEST lịch sử37 unit/12 tài liệu |
| E2: Lọc nhiệm vụ cấp xã | 75,00 | 90,00 | 81,82 F1 | Oracle13 unit gold task của TEST lịch sử |
| E3: Structured PhoBERT,3 trường | 78,81 | 22,28 | 34,74 F1 | DEV29 task, quote oracle; micro ký tự span |
| E4: Từ khóa | — | — | 57,14 Top-1 | Oracle35 task có phòng |
| E4: Embedding | — | — | 22,86 Top-1 | Cùng35 task oracle |
| E4: Kết hợp + ràng buộc | — | — | 60,00 Top-1 | Cùng35 task oracle |
| E5: Toàn chuỗi, bản ghi nghiêm ngặt + phòng | 1,52 | 5,88 | 2,41 F1 | Tự động, thăm dò;85 task tham chiếu/330 output |

## Định nghĩa và bằng chứng

- E1/E2: `results/heldout_test/20261207_073422_237666a0/metrics.json`.
  E1 TP6/FP4/FN7; E2 TP9/FP3/FN1. E2 vẫn dự đoán nhầm cả3 nhiệm vụ ngoài
  cấp xã, không kết luận lọc tốt chỉ từ F1 cao của lớp dương chiếm đa số.
- Regex đã có DEV36: P38,46/R62,50/F1 47,62, từ
  `results/unit_detection/rules_gold_v2_dev_20261202_071541_777955/metrics.csv`.
  Không điền hàng TEST bằng điểm DEV này; cần đo cùng dữ liệu/giao thức nếu
  muốn so sánh chính thức với PhoBERT trên TEST.
- E3: `results/target_field_structured_v2/20261216_141901_e47578/dev_comparison/target_finetuned_metrics.json`.
  Cộng TP/FP/FN ký tự của toàn3 field học: source_actor,deadline_raw,
  deliverable, được398/107/1.388. P=398/505, R=398/1.786, F1=796/2.291.
  Không tính task_text cấp sẵn qua quote như thành tích trích xuất. Đây không
  bao gồm role/ISO/type và không là F1 đầy đủ mọi thành phần E3. Record EM
  DEV7 field của run đó là9/29; không dùng field selection score0,5339 làm F1.
- E4: metric trong ba thư mục `E4_rule`, `E4_embedding`, `E4_hybrid` dưới
  `results/task_experiments/20261215_133505_locked_v1/`. Top-1 tương ứng
 20/35,8/35,21/35; hybrid không hơn luật ở mọi chỉ số, macro-F1 thấp hơn luật.
- E5: `results/e5_pipeline/20261217_frozen_v1/automatic_evaluation_v1/metrics.json`.
  Detection riêng: P12,42/R48,24/F1 19,76. Bản ghi đủ7 field và đúng phòng:
  TP5/FP325/FN80, F1 2,41. Không gọi19,76 là F1 đúng toàn bản ghi/phòng.
  Reference coverage semantic chưa được xác nhận đầy đủ, protocol chấm
  tự động định nghĩa sau prediction; điểm có điều kiện theo reference,
  không phải test độc lập mới. Đọc `docs/E5_AUTOMATIC_RESULTS.md`.

## Điều kiện cho bảng chính thức giống mẫu

1. Khóa phương pháp/model/tiền xử lý/ngưỡng và giao thức chấm.
2. Dùng bộ test mới chưa tham gia TRAIN/DEV/chọn phương án/đọc lỗi và kiểm
   nhóm gần trùng; gold phải có xác nhận người, không từ prediction.
3. Chạy đủ đối chứng E1/E4 và các tác vụ còn lại theo đơn vị đánh giá/đầu vào
   oracle đã định, ghi n và phạm vi. Oracle E3/E4 và end-to-end E5 vẫn phải
   phân biệt dù chung tài liệu.
4. Tạo bảng từ artifact thật. Các mức73/82/86/75/53 trong ảnh không được
   đưa vào bài nếu không có log/prediction/gold chứng minh; không cam kết
   sẽ đạt đúng các mốc đó chỉ bằng đổi lệnh hoặc train thêm.

Không triển khai app hoặc TRAIN trong bước tổng hợp này.
