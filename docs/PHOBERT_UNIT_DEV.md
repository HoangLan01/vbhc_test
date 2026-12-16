# Kết quả PhoBERT nhận diện nhiệm vụ trên DEV

Lượt full fine-tune tiếp theo được báo cáo riêng tại
[PHOBERT_FULL_DEV.md](PHOBERT_FULL_DEV.md); lượt 2 tầng bên dưới được giữ nguyên.

Ngày chạy: 07/12/2026. **Kết quả phát triển, không phải TEST cuối cùng, E3,
E4 hoặc E5.** Không có tuyên bố chất lượng trích xuất bản ghi/phân luồng đầu cuối.

## Nguồn và phương pháp

- Gold: `data/annotations/gold_batch_01_units_approved_v2.csv`, bản được người
  dùng xác nhận trước đó. Hash được kiểm tra với manifest v2.
- Split: `data/splits/batch_01_unit_split.csv`, kiểm tra hash và nhóm family.
  Chỉ nạp train/dev vào dataset: train 167 unit, dev 36 unit. Không dự đoán,
  đánh giá hoặc chọn mô hình trên TEST; không đổi ID, text, nhãn hay split.
- PhoBERT-base revision `01daacda68afe13d83023d16ec647239e344a1e6`.
- Fine-tune một phần: 2 tầng encoder cuối + classifier; 14.768.643 tham số được
  cập nhật, các phần còn lại đóng băng. Không huấn luyện mô hình nền từ đầu.
- Joint classification `0/0`, `1/0`, `1/1`, trọng số loss từ phân bố TRAIN.
- Underthesea 6.8.4 tách từ; max length 128, batch 2, seed 42, AdamW learning
  rate 2e-5, weight decay 0,01, clip norm 1, CPU 4 thread, 3 epoch.
- 12 unit TRAIN bị cắt ở 128 token; DEV không có unit bị cắt. Đây là giới hạn
  cần ghi rõ khi mô tả phương pháp. App chia đoạn nguồn dài thành cửa sổ vừa
  tokenizer thay vì bỏ phần cuối tài liệu; kết quả app chưa được đo đầu cuối.
- Ngưỡng cố định: P(task) >= 0,5; P(commune|task) >= 0,5. E2 oracle tính trên
  unit có gold task=1, không phụ thuộc việc E1 đã phát hiện hay chưa.
- Chọn checkpoint theo trung bình DEV F1 của E1 và E2 oracle. Epoch 2 được chọn,
  không phải epoch 3. DEV được dùng chọn checkpoint nên đây không là đánh giá
  độc lập cuối cùng. Không thử nhiều model/seed hoặc tối ưu ngưỡng theo TEST.

## Kết quả checkpoint được chọn

| Tác vụ | n | TP | FP | FN | TN | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| E1, phát hiện nhiệm vụ ở cấp unit | 36 | 6 | 0 | 2 | 28 | 1,0000 | 0,7500 | 0,8571 |
| E2, phạm vi cấp xã với đầu vào gold task | 8 | 5 | 3 | 0 | 0 | 0,6250 | 1,0000 | 0,7692 |

E1 Precision=1 chỉ dựa trên 6 dự đoán dương. Với E2 oracle, mô hình dự đoán cả
8 unit là liên quan cấp xã, gồm 3 false positive: **chưa chứng minh được khả năng
loại nhiệm vụ ngoài phạm vi**. Không diễn giải điểm F1 này thành hiệu quả tổng
quát tốt. Corpus DEV rất nhỏ; phần review gold DEV trước đây nhắm vào lỗi của
baseline và không thay thế kiểm định độc lập.

Đây là đo nhận diện trên annotation unit. Tác vụ trích xuất chủ thể/thời hạn/
sản phẩm vẫn do luật và người dùng xử lý; chưa có kết quả định lượng E3/E4/E5.
Không dùng metric PAP_NER/OTA thay cho kết quả này.

## Artifact kiểm chứng

Run: `results/phobert_detection/20261207_011842_target_dev_3234e5/`:

- `run_manifest.json`: cấu hình, source hash, phiên bản thư viện, số mẫu, giới hạn.
- `training_log.jsonl`: loss và metric từng epoch, thời gian thực tế.
- `dev_predictions_epoch_1.json` đến `dev_predictions_epoch_3.json`: ID, gold,
  probability và prediction; không có toàn văn.
- `best_dev_metrics.json`, `checkpoint/`: checkpoint epoch 2 và metric.
- `completion.json`: trạng thái hoàn tất và hash các đầu ra lúc kết thúc.
- `training_source.py`: snapshot đã đối chiếu hash của script dùng trong run.
- `metrics_for_paper.csv`, `report_manifest.json`: bảng tính lại từ prediction,
  đối chiếu metric và checksum, sinh bằng `scripts/report_phobert_dev.py`.

CPU train/đánh giá 3 epoch mất khoảng 85,6 giây (không gồm tải model, import,
tách từ và ghi checkpoint sau cùng); RSS quan sát khoảng 1,25–1,28 GiB. Đây là
đo trên máy này cho cấu hình này, không phải cam kết tốc độ cho dữ liệu khác.

Bản deploy: `models/task_detector/20261207_011842_target_dev_3234e5/`.
Trainer bản đầu có lỗi đưa hash của manifest cũ vào artifact list khi lưu best
epoch sau; loader đã phát hiện và từ chối. Đã sửa trainer để không tự hash
manifest. Khi xuất bản deploy, chỉ loại mục tự tham chiếu đó, giữ nguyên toàn bộ
trọng số và metric; manifest deploy ghi hash manifest gốc và thao tác sửa. Run
nghiên cứu gốc vẫn giữ nguyên. Mã runtime tiếp tục được hoàn thiện sau lúc train
ở phần khóa/nạp model, xử lý nguồn và API; không thay công thức giải mã/metric
đã dùng trong run.
