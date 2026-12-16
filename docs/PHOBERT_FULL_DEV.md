# Fine-tune toàn bộ PhoBERT trên TRAIN hiện có

Ngày chạy: 07/12/2026, theo yêu cầu người dùng cập nhật toàn bộ các tầng PhoBERT.
Đây vẫn là fine-tune từ trọng số tiền huấn luyện, không huấn luyện mô hình nền
từ đầu và không sử dụng toàn bộ PAP_NER/OTA.

## Cấu hình và dữ liệu

Lệnh đã chạy:

```powershell
.\.venv\Scripts\python.exe scripts\train_task_phobert.py --train-layers 12 --smoke
.\.venv\Scripts\python.exe scripts\train_task_phobert.py --train-layers 12
```

Lượt smoke 4 TRAIN/4 DEV chỉ kiểm tra bộ nhớ và phần mềm, không được dùng làm
kết quả nghiên cứu. Lượt thật dùng 167 TRAIN và 36 DEV với cùng gold v2/split
đã khóa. Không đánh giá TEST, không đổi nhãn hoặc ID.

PhoBERT-base revision `01daacda68afe13d83023d16ec647239e344a1e6`; tách từ
Underthesea 6.8.4, max length 128, batch 2, seed 42, learning rate 2e-5,
AdamW weight decay 0,01, 3 epoch, CPU 4 thread. AdamW dùng `foreach=False`
để hạn chế bộ nhớ tạm. 12 unit TRAIN bị cắt ở giới hạn token, DEV không bị cắt.

`--train-layers 12` cập nhật **135.000.579/135.000.579 tham số**, bao gồm
embedding, toàn bộ 12 tầng encoder và classifier. Số tầng nhỏ hơn 12 giữ cách
fine-tune một phần như trước. Đã thêm test cho cả hai chế độ.

## Kết quả DEV

Chọn checkpoint theo trung bình F1 E1 và E2 oracle trên DEV, giữ nguyên ngưỡng
0,5 của lượt trước. Checkpoint tốt nhất của lượt này là **epoch 3**.

| Chế độ | Epoch được chọn | E1 F1, n=36 | E2 oracle F1, n=8 | Trung bình dùng chọn checkpoint |
|---|---:|---:|---:|---:|
| 2 tầng cuối + classifier, lượt trước | 2 | 0,8571 | 0,7692 | 0,8132 |
| Toàn bộ embedding + 12 tầng + classifier | 3 | 0,9412 | 0,6667 | 0,8039 |

Chi tiết checkpoint full:

| Tác vụ | TP | FP | FN | TN | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| E1 phát hiện nhiệm vụ trên unit | 8 | 1 | 0 | 27 | 0,8889 | 1,0000 | 0,9412 |
| E2 phạm vi cấp xã với đầu vào gold task | 4 | 3 | 1 | 0 | 0,5714 | 0,8000 | 0,6667 |

Full fine-tune tăng điểm phát hiện nhiệm vụ nhưng giảm điểm phạm vi cấp xã.
E2 vẫn không loại được 3 mẫu âm trong 8 gold task. Chưa có cơ sở kết luận full
fine-tune tốt hơn tổng thể; theo tiêu chí trung bình đã đặt, bản 2 tầng vẫn có
điểm cao hơn. Đây là DEV dùng chọn checkpoint, mẫu rất nhỏ; không phải đánh giá
độc lập TEST hoặc E3/E4/E5. Không suy diễn thành chất lượng trích xuất bản ghi
hay phân luồng thực tế.

## Artifact và trạng thái ứng dụng

Run: `results/phobert_detection/20261207_013735_target_dev_8e58f6/`.

- `run_manifest.json`, `training_log.jsonl`: cấu hình, số tham số, loss/metric,
  thời gian từng epoch và source hash.
- `dev_predictions_epoch_1.json` đến `dev_predictions_epoch_3.json`: ID, nhãn,
  probability và prediction, không chứa toàn văn.
- `checkpoint/`, `best_dev_metrics.json`: model được chọn và kết quả.
- `training_source.py`, `runtime_source.py`: snapshot mã đã xác nhận hash.
- `metrics_for_paper.csv`, `report_manifest.json`: số đo tính lại từ prediction.
- `completion.json`: run hoàn tất và hash các đầu ra.

Đã nạp lại checkpoint, kiểm tra hash và dự đoán lại cả 36 DEV: nhãn và
probability khớp hoàn toàn file epoch 3 (chênh lệch probability lớn nhất 0).
Bằng chứng tại `evidence/ai_smoke/20261207_015554_500248_full_checkpoint_reload.json`.
116 unittest, Python compile và kiểm tra diff đạt. Không chạy lại TEST.

Log ghi khoảng 995,4 giây elapsed cho vòng train/dev, RAM quan sát khoảng
2,3–3,0 GiB. Có khoảng giãn lớn giữa các mốc step 20 và 40 của epoch 3; log
hiện không đủ xác định nguyên nhân. Vì vậy không coi thời gian elapsed này là
benchmark hiệu năng CPU có kiểm soát.

Checkpoint cũ, cấu hình `config/ai_runtime.json` và dữ liệu vận hành giữ nguyên.
Chưa tự thay model ứng dụng bằng lượt full. Các artifact/data/model tiếp tục
ở ngoài Git; thay đổi mã và tài liệu của lượt này chưa commit/push.
