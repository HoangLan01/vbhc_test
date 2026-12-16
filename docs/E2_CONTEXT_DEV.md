# Lượt cải tiến E2 bằng ngữ cảnh và đầu phân loại riêng

Ngày chạy: 07/12/2026. Kết quả DEV ban đầu, không phải TEST hoặc E5. Giữ nguyên
gold v2, split, ID và checkpoint ứng dụng. Không tự sửa nhãn sau khi xem lỗi.

## Phương pháp đã triển khai

E1 được cố định bằng checkpoint full PhoBERT epoch 3 của run
`results/phobert_detection/20261207_013735_target_dev_8e58f6/`. Giữ nguyên cả
encoder và các prediction E1 đã kiểm tra hash; không fine-tune lại encoder.

E2 là classifier nhị phân riêng, học trên 64 nhiệm vụ TRAIN đã được xác nhận:
45 thuộc cấp xã, 19 ngoài phạm vi. Không dùng 103 unit không có nhiệm vụ để
huấn luyện E2. DEV có 36 unit, chỉ 8 gold task được tính metric E2 oracle.

Đầu vào gồm:

- Text unit gốc, giữ nguyên ID và member segment.
- Heading chủ thể gần nhất, tìm trong tối đa 12 block phía trước; nhận cả heading
  nằm giữa block, như chuyển từ mục a sang mục b. Dừng tại mục số/La Mã mới;
  không lấy heading ở phía sau hoặc của tài liệu khác.
- Tối đa 2 block gần trước unit, giới hạn 1.200 ký tự; không kéo phần trước qua
  heading đã tìm được. Ngữ cảnh được chọn từ text/vị trí, không từ nhãn gold.
- 5 cờ về sự xuất hiện của chủ thể cấp xã/cơ quan cấp trên trong text và heading;
  đây là đặc trưng từ nguồn, không phải luật gán nhãn.

PhoBERT đóng băng tạo mean pooling cho unit và ngữ cảnh riêng, mỗi phần tối đa
128 token, loại BOS/EOS và padding. Ghép hai vector cùng 5 cờ thành 1.541 chiều;
chuẩn hóa bằng mean/std từ TRAIN duy nhất. Head MLP 1.541→128→2, ReLU, dropout
0,1; AdamW learning rate 0,001, weight decay 0,01, batch 16, 20 epoch, seed 42,
CPU 4 thread. Encoder không cập nhật, chỉ head được huấn luyện.

Cấu hình này được đặt trước lượt thật; không tìm kiếm nhiều model/seed/ngưỡng.
Ngưỡng cố định 0,5. Chọn checkpoint theo balanced accuracy E2 DEV, F1 là tiêu chí
phụ khi bằng điểm. Balanced accuracy xét cả nhận đúng cấp xã và loại đúng ngoài
phạm vi, tránh chọn mô hình chỉ dự đoán mọi nhiệm vụ là cấp xã. Việc thay tiêu chí
chọn so với run joint trước đó được ghi nhận; đây không phải thí nghiệm chỉ thay
duy nhất ngữ cảnh để đo riêng đóng góp của ngữ cảnh.

## Kết quả thực tế

Checkpoint được chọn ở **epoch 4**. Trên 8 nhiệm vụ DEV:

| Phương án | TP | FP | FN | TN | Precision | Recall | F1 | Balanced accuracy |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Joint 2 tầng trước đó | 5 | 3 | 0 | 0 | 0,6250 | 1,0000 | 0,7692 | 0,5000 |
| Joint full trước đó | 4 | 3 | 1 | 0 | 0,5714 | 0,8000 | 0,6667 | 0,4000 |
| E2 riêng có ngữ cảnh, encoder đóng băng | 3 | 1 | 2 | 2 | 0,7500 | 0,6000 | 0,6667 | 0,6333 |

So với joint full, lỗi nhận nhầm nhiệm vụ ngoài phạm vi giảm 3→1, nhưng bỏ sót
nhiệm vụ đúng tăng 1→2. Precision và balanced accuracy tăng, F1 không tăng.
So với bản 2 tầng, F1 vẫn thấp hơn. **Không kết luận đây là cải thiện toàn diện,
không thay model ứng dụng bằng phương án này.** E1 cố định nên F1 E1 vẫn 0,9412
trong thí nghiệm; điều này không có nghĩa app hiện đã chuyển sang model full.

## Bằng chứng và tái lập

```powershell
.\.venv\Scripts\python.exe scripts\train_e2_context.py --smoke
.\.venv\Scripts\python.exe scripts\train_e2_context.py
.\.venv\Scripts\python.exe scripts\predict_e2_context.py --run results/e2_context/20261207_071552_dev_399bbb
```

Run thật: `results/e2_context/20261207_071552_dev_399bbb/`.

- `run_manifest.json`: nguồn, model nền, cỡ mẫu, cấu hình, tiêu chí chọn, phiên bản.
- `training_source.py`, `context_source.py`: snapshot mã dùng trong run.
- `context_mapping.json`: member/heading/context IDs, vị trí và hash; không chứa
  toàn văn, không sửa mapping gốc hoặc tự ghép unit.
- `training_log.jsonl`: loss, metric từng epoch; `best_dev_metrics.json` chọn epoch 4.
- `dev_predictions.json`: 36 ID/prediction, giữ E1 và nhãn gốc.
- `e2_head.pt`: head đã học và scaler TRAIN; không chứa encoder mới.
- `completion.json`: hash output và trạng thái hoàn tất.
- `reload_verification.json`: nạp lại head/encoder và tạo lại prediction DEV;
  E1, nhãn dự đoán, source hash khớp; sai khác probability lớn nhất khoảng 1,2e-7.
- `metrics_for_paper.csv`: bảng tổng hợp tính từ prediction đã lưu.

Feature encoding và huấn luyện head của lượt thật khoảng 21,4 giây, chưa gồm
thời gian import/nạp model trước đó. RSS ghi lúc kết thúc khoảng 0,55 GiB sau
khi đã giải phóng encoder, không được diễn giải là peak RAM. Các lần chạy tạo
thư mục riêng, không ghi đè run/model cũ. Chưa commit/push thay đổi của lượt này.

## Giới hạn và cách diễn giải

- Chỉ có 8 nhiệm vụ DEV và DEV đã được xem để thiết kế, chọn checkpoint; không
  phải đánh giá độc lập. Không mở TEST hoặc điều chỉnh theo TEST.
- Heading chủ thể được tìm thấy cho 1/64 nhiệm vụ TRAIN và 3/8 gold task DEV.
  Bộ nhận heading hiện có độ phủ thấp; không thể coi là đã giải quyết chủ thể
  kế thừa nói chung. Ngữ cảnh không được kiểm chứng lại bằng PDF ở lượt này.
- Có 6 nhiệm vụ TRAIN bị cắt ở 128 token; context bị cắt ở 15 TRAIN và 3 DEV.
- Head lớn so với 64 mẫu; loss TRAIN giảm rất nhanh trong khi DEV dao động,
  cho thấy nguy cơ overfit. Không tiếp tục thử hàng loạt cấu hình trên 8 mẫu này.
- Thay cả ngữ cảnh, đặc trưng, cách tổ chức nhãn/head và tiêu chí chọn; chưa có
  ablation để quy kết mức cải thiện riêng cho một thành phần.
- Phương án mới là prototype nghiên cứu, có script suy luận riêng; chưa nối
  E2 mới vào workflow nghiệp vụ vì trade-off Recall/F1 chưa đáp ứng mục tiêu.
- Các artifact chỉ là kết quả nhận diện/phạm vi cấp xã, chưa phải trích xuất
  chủ thể/thời hạn/sản phẩm hoặc phân luồng phòng. Không gọi là E3/E4/E5.
