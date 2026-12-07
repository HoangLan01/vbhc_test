# Baseline luật E1/E2 trên annotation units batch 01

Ngày chạy: 02/12/2026. Kết quả phát triển trên DEV, chưa phải kết quả TEST.

Đây là báo cáo lịch sử trên gold v1. Sau review đã có gold v2 và phép đo lại với
prediction/split không đổi; xem `docs/BASELINE_UNIT_E1_E2_DEV_V2.md`.

## Dữ liệu và chia tập

Gold được người dùng xác nhận: 240 annotation units, 79 văn bản. Không lấy pilot
80 unit làm mẫu đánh giá. Các văn bản thuộc pilot và toàn bộ nhóm liên quan được
đưa vào train để tránh dùng lại tài liệu phát triển cho dev/test.

Split có seed 42, không chọn theo nhãn. Nhóm tài liệu là thành phần liên thông
của family_id đã có, hash file trùng và 34 cặp gần trùng được máy gợi ý trên corpus.
Việc gộp cặp gợi ý là biện pháp bảo thủ cho split, không phê duyệt lại family_id;
không khẳng định đã phát hiện mọi trường hợp gần trùng.

| Tập | Văn bản | Nhóm | Unit |
|---|---:|---:|---:|
| Train | 55 | 50 | 167 |
| Dev | 12 | 11 | 36 |
| Test | 12 | 11 | 37 |

Split: `data/splits/batch_01_unit_split.csv` và manifest hash đi kèm. Chưa chạy
dự đoán/metric test. Không chọn lại seed sau khi xem kết quả.

## Phương pháp

Dùng nguyên TASK_RX và COMMUNE_RX trong `scripts/workflow.py`, chuẩn hóa dấu và
chữ thường, chỉ đọc text của unit hiện tại. Không huấn luyện trọng số, không
fine-tune PhoBERT, không dùng ngữ cảnh lân cận trong baseline này.

- E1: phát hiện unit có nhiệm vụ trên toàn bộ 36 unit dev.
- E2: lọc phạm vi cấp xã trên 10 unit mà gold xác nhận có nhiệm vụ (oracle).
  E2 được đo độc lập với việc E1 dự đoán đúng hay sai; không phải end-to-end.

## Kết quả DEV

| Tác vụ | n | TP | FP | FN | TN | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| E1 | 36 | 5 | 8 | 5 | 18 | 0,3846 | 0,5000 | 0,4348 |
| E2 oracle | 10 | 3 | 0 | 5 | 2 | 1,0000 | 0,3750 | 0,5455 |

E2 chỉ có 8 mẫu dương và 2 mẫu âm; precision 1,0 dựa trên 3 dự đoán dương,
không chứng minh độ chính xác cao trên corpus. Gold được lấy mẫu theo unit,
không phải mọi nhiệm vụ trong toàn văn bản; chưa hỗ trợ kết luận E5.

## Bằng chứng và tái lập

Run: `results/unit_detection/rules_dev_20261202_015020_026092/` gồm
`predictions.csv`, `metrics.csv`, `errors.csv`, `run_manifest.json`.
Các bảng dự đoán/lỗi dùng ID và nhãn, không chép text nguồn.

```powershell
.\.venv\Scripts\python.exe scripts\unit_detection.py run-dev
```

Mỗi lần tạo run mới; kiểm tra hash gold, split, manifest nguồn, mapping, pilot,
family pairs, mã luật và runner trước khi chạy. Lệnh `prepare` chỉ dùng khi chưa
có split; không có tùy chọn ghi đè. Nếu thay mã/phương pháp sau này cần thiết kế
run phiên bản mới trên cùng split; không tạo lại split để tìm kết quả tốt hơn.

Kiểm thử toàn bộ sau triển khai: 73/73 unittest đạt. Bước tiếp theo là phân tích
lỗi DEV và bổ sung baseline/PhoBERT theo cùng đơn vị đánh giá trước khi khóa TEST.

Phân tích lỗi đã hoàn tất tại `docs/DEV_ERROR_ANALYSIS_BATCH01.md`, kèm
`results/quality/batch01_dev_error_review.csv` phủ đủ 15 unit trong errors.csv.
Có 8 unit cần người duyệt kiểm tra tiêu chí/gold; chưa thay nhãn hoặc luật.
