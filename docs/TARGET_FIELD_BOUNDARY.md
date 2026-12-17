# Thử nghiệm sửa head field, presence và decoder

Ngày 16/12/2026, đã triển khai kiến trúc tùy chọn `boundary_joint_v1`.
Người dùng đã train xong run `20261216_134815_511213`; tái suy luận DEV khớp.
F1 span tăng nhưng record EM giảm 7/29 → 5/29; chưa tốt hơn toàn diện.
Kết quả: [TARGET_FIELD_BOUNDARY_RESULTS.md](TARGET_FIELD_BOUNDARY_RESULTS.md).
Tái dùng nguyên bộ approved 252 TRAIN/29 DEV; không cần nhập/gán lại nhãn.
Không sử dụng holdout để phát triển hoặc chọn tham số.

## Thay đổi

Mã chính: `scripts/target_field_boundary.py`. Kiến trúc giữ encoder và BIO
heads OTA, thêm MLP phần dư cho mỗi field và head dự đoán biên đầu/cuối.
MLP phần dư khởi tạo đầu ra bằng 0 để giữ logits BIO kế thừa lúc bắt đầu.
Warm-start vẫn từ OTA; đây là thí nghiệm kiến trúc mới trên cùng dataset,
không phải tiếp tục epoch của run `3f2ca4`.

Presence dùng focus pool, mean pool và max pool trên **subtoken đầu của từ**;
max/mean bỏ special token, padding và subtoken phụ. Loss thêm biên (hệ số
0,5) và tính nhất quán giữa presence/BIO (0,1). Field unknown của unit âm
không nhận loss field, biên hoặc tính nhất quán. Nhãn unit âm vẫn chỉ dạy
task-presence như trước.

Decoder lấy trung bình xác suất cùng tọa độ từ trong các cửa sổ chồng nhau,
rồi tìm một đường BIO hợp lệ `B I*`. Điểm so với all-O gồm:

```text
sum log(P(tag)/P(O))
+ 0.5 * (logit(P(start)) + logit(P(end)))
+ logit(mean(P(presence) trên span)) - logit(cutoff)
```

Chỉ trả span có điểm lớn hơn 0; nếu không thì trả trống. Presence thấp không
còn loại ngay cả cửa sổ trước khi xét span. Biên và BIO phải hỗ trợ cụm
được chọn; không dùng từ khóa/luật annotation để điền trường. Cutoff trong
manifest mới là cutoff **điểm chung**, khác ý nghĩa gate cứng của bản cũ.
Chọn cutoff từ lưới DEV cũ, giữ tiêu chí chọn checkpoint cũ.

Giới hạn định trước: một span liên tục tối đa 128 từ mỗi field; không giải
quyết trường rời nhiều cụm hoặc ranh giới nằm giữa một từ đã tách. Task text
vẫn được trả từ quote oracle; đây không phải E5. Hệ số loss/decoder và giới
hạn span được lưu trong manifest, chưa được chứng minh tối ưu.

## Chạy trên Windows

Kiểm nhãn và receipt, không tải model/không train:

```powershell
.\.venv\Scripts\python.exe scripts/finetune_target_fields_balanced.py --approved data/annotations/task_field_packets/20261216_005417_train_supplement_e1145a/approved_fields_v1 --architecture boundary_joint_v1 --check-data
```

Lệnh train, để người dùng chủ động chạy theo lựa chọn trước:

```powershell
.\.venv\Scripts\python.exe scripts/finetune_target_fields_balanced.py --approved data/annotations/task_field_packets/20261216_005417_train_supplement_e1145a/approved_fields_v1 --architecture boundary_joint_v1 --input-mode quote --epochs 5 --warmup-epochs 2 --threads 4
```

Mặc định lấy checkpoint OTA cục bộ đã pin, seed 43, hai tầng encoder cuối,
LR encoder 1e-5/actor 2e-4/head mới 1e-3. Tạo run mới trong
`results/target_field_boundary_v1/<run>/`; không ghi đè run/checkpoint cũ.
`--architecture bio_v2` là mặc định cũ. Không thay mô hình nghiệp vụ.

Run mới có architecture/decoder/loss/source hashes, snapshot mã boundary,
log/cache/prediction DEV từng epoch và checkpoint được chọn. Khi complete:

```powershell
.\.venv\Scripts\python.exe scripts/compare_target_field_dev.py --approved data/annotations/task_field_packets/20261216_005417_train_supplement_e1145a/approved_fields_v1 --checkpoint results/target_field_boundary_v1/<run>/checkpoint --output results/target_field_boundary_v1/<run>/dev_comparison
```

Thay `<run>` bằng thư mục thật; output phải chưa tồn tại. Tool đọc architecture
từ manifest và tái suy luận/chấm bằng đúng decoder. So với run cũ trên cùng
29 DEV: điểm field, EM có nội dung, false positive trường trống và EM record;
không chỉ chọn riêng chỉ số đẹp hơn. Cần xem lại TRAIN fit sau train vì đây
là nguồn chẩn đoán ban đầu. Giữ nguyên các kết quả thấp đã có.

Lưu ý tái lập lịch sử: mã trainer/comparison dùng chung đã thay đổi nên
`source_hashes` của run cũ có thể báo khác mã hiện tại. Không sửa hash trong
manifest cũ để vượt kiểm tra; dùng đúng phiên bản mã đã ghi khi tái lập.

## Kiểm chứng triển khai

`tests/test_target_field_boundary.py` kiểm gradient head mới, mask unknown,
biên qua subtoken, gate mềm/abstention, đường BIO hợp lệ, ghép cửa sổ và
nạp state đầy đủ chính xác. `tests/test_target_field_training.py` chạy trọn
epoch/checkpoint/DEV selection trên model và dữ liệu tổng hợp ở thư mục tạm.
Các kiểm thử tổng hợp không phải metric nghiên cứu.
Đã chạy bộ kiểm thử field bên dưới: **33 test qua**, gồm epoch tích hợp
cho cả kiến trúc cũ và mới; `git diff --check` không có lỗi whitespace.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_*target_field*.py' -v
```

Kiểm `--check-data` thật đã đạt 252 TRAIN/29 DEV; support TRAIN chủ thể83,
hạn25, sản phẩm48; DEV chủ thể14, hạn9, sản phẩm11. Kiểm encoding nguồn thật
và hash đầu vào lưu cục bộ ở `evidence/target_field_boundary_checks/`.
Encoding thật: 268 cửa sổ TRAIN, 31 DEV; 290 cửa sổ chiếu NFC/tách từ và
9 cửa sổ fallback khoảng trắng giữ tọa độ. 36 file được theo dõi trong
gói field/split/checkpoint run gần nhất giữ nguyên hash trước/sau kiểm tra;
không mở nhãn holdout. Receipt: `20261216_134323_encoding.json`.
