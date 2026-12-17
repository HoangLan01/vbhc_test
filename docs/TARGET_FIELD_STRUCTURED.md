# Học span đầy đủ và trả trống: structured_span_v2

Đã triển khai, người dùng train xong và đã kiểm chứng run `20261216_141901_e47578`.
DEV record EM tăng5/29→9/29 và giảm FP; nhưng F1 chủ thể/hạn và TRAIN fit
giảm, chưa tốt hơn toàn diện. Chi tiết tại
[TARGET_FIELD_STRUCTURED_RESULTS.md](TARGET_FIELD_STRUCTURED_RESULTS.md).
Tái dùng nguyên252 TRAIN/29 DEV approved; không yêu cầu gán lại nhãn.

## Vì sao thay đổi

Run boundary511213 tăng F1 span nhưng giảm record EM7/29→5/29. DEV sản phẩm
có9/11 cụm bị cắt ngắn; chủ thể/sản phẩm có6/3 FP khi gold trống. Bản mới
giữ head/encoder v1, sửa mục tiêu học và quyết định span/null, không bổ sung
regex để điền trường và không tự sửa gold.

`scripts/target_field_structured.py` dùng một phân phối chung trên mọi span
liên tục hợp lệ tối đa128 từ và một lớp null. Điểm ứng viên:

```text
start_logit + end_logit
+ 0.25 * mean(log P(B I*) - log P(O))
+ presence_logit - log(number_of_candidate_spans)
```

Null có logit0. Cross entropy học đúng span đầy đủ hoặc null theo nhãn thật,
cho span bị cắt ngắn/sai biên cạnh tranh trực tiếp trong cùng mẫu số.
BIO trung bình thay tổng cộng dồn, để mỗi từ đuôi không tự tạo thêm một khoản
phạt chiều dài. TrừlogN tránh việc chỉ tăng số ứng viên đã làm tăng prior
cho trường có nội dung; đó không phải bảo đảm loại mọi bias chiều dài.

Giữ focal BIO, role và loss biên0,5; thêm structured loss1,0. Bỏ consistency
max-token của v1 và đặt trọng số dương presence BCE bằng1. Mỗi cửa sổ TRAIN
được dùng đúng một lần/epoch theo thứ tự shuffle có seed, thay lấy mẫu lặp
trọng số4 cho field dương. Những thay đổi này nhằm giảm xu hướng đoán thừa;
phải đo lại sau train để xác nhận tác dụng thực tế.

Decoder dùng cùng hàm điểm/phân phối như loss. Chỉ trả span khi posterior
của span tốt nhất vượt cutoff **và** lớn hơn posterior null. Posterior chưa
được chứng minh hiệu chuẩn. Cửa sổ chồng nhau gộp log probabilities/logits
theo tọa độ từ; không nhân bằng chứng vì xuất hiện lặp. Cache v2 lưu logits
gốc, tránh mất tín hiệu khi sigmoid bị làm tròn về 0 hoặc 1.

Lưới cutoff định trước:0,01/0,025/0,05/0,1/0,2/0,35/0,5/0,65/0,8.
DEV chọn cutoff/checkpoint theo field score đã dùng trước; không chuyển sang
tiêu chí record đẹp hơn sau khi xem kết quả. Lưới mới có ý nghĩa posterior,
khác cutoff log-odds của v1. Vẫn báo cả span F1, EM không rỗng, FP trên gold
trống và record EM; không chỉ lấy riêng chỉ số tăng.

## Bảo toàn nhãn và giới hạn

207 unit âm vẫn chỉ giám sát task-presence; field/biên/structured của chúng
đều unknown. Chỉ dùng field trống đã được xác nhận trong gói task để dạy null.
Không đổi ID, giá trị field, evidence hay split.

Mẫu nhiều cụm, span vượt128 từ hoặc cụm bị cắt ngang cửa sổ không được ép
thành một span đầy đủ cho structured loss: giữ nhãn BIO/biên và ghi số đếm
trong manifest. Vẫn còn giới hạn biên từ và một span liên tục mỗi field;
chưa giải quyết exact span nằm giữa từ hoặc nhiều cụm rời.

Quote oracle vẫn được cấp sẵn; đây chưa phải E5. Holdout không dùng chọn
cấu hình. Giữ checkpoint/nghiệp vụ và mọi kết quả thấp cũ.

## Lệnh đã dùng để train

Tại root workspace:

```powershell
.\.venv\Scripts\python.exe scripts/finetune_target_fields_balanced.py --approved data/annotations/task_field_packets/20261216_005417_train_supplement_e1145a/approved_fields_v1 --architecture structured_span_v2 --input-mode quote --epochs 5 --warmup-epochs 2 --threads 4
```

Khởi tạo từ checkpoint OTA cục bộ đã pin như các lượt trước, không tiếp tục
epoch của511213. Seed43, hai tầng encoder cuối, LR giữ như trước. Run mới:
`results/target_field_structured_v2/<run>/`; không ghi đè run v1.
`COMPLETED` chỉ có khi xong kiểm hash/đầu ra. Người dùng chủ động chạy;
Codex không khởi động train thật trong bước chuẩn bị; run người dùng đã chạy
hiện đã complete và được kiểm chứng, không cần chạy lại để kiểm đơn thuần.

Kiểm nhãn trước train nếu muốn:

```powershell
.\.venv\Scripts\python.exe scripts/finetune_target_fields_balanced.py --approved data/annotations/task_field_packets/20261216_005417_train_supplement_e1145a/approved_fields_v1 --architecture structured_span_v2 --check-data
```

Sau train, dùng `compare_target_field_dev.py` với checkpoint run mới và output
mới, tool tự đọc architecture. Source hashes mã dùng chung của các run lịch
sử sẽ khác mã phát triển tiếp; không sửa manifest cũ để vượt kiểm tra.

## Kiểm chứng triển khai

44 test field qua, gồm train một epoch trên fixture tổng hợp cho cả ba phiên
bản, save/reload/reinference khớp, mỗi cửa sổ dùng đúng một lần, gradient
đầy đủ-biên/null, mask unknown, span cắt cửa sổ và cùng hàm điểm train/decode.
Fixture tổng hợp không phải kết quả nghiên cứu.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_*target_field*.py' -v
```

`--check-data` thật đã xác nhận252 TRAIN/29 DEV, support83/25/48 và14/9/11.
Audit encoding/hash cục bộ ở
`evidence/target_field_structured_checks/20261216_ready/encoding_verification.json`.
Encoding thật có 268 cửa sổ task TRAIN, 31 DEV và 191 cửa sổ âm phụ trợ TRAIN
(tổng 459 TRAIN). Cả ba field học đều có single-span đủ trong cửa sổ; không
có trường hợp field bị cắt/nhiều cụm/vượt giới hạn trong bộ này. 59 file
được theo dõi giữ nguyên hash, gồm gói field/split/artifact run boundary cũ.
Vẫn có biên gold không khớp biên từ: TRAIN 3 chủ thể/2 hạn/2 sản phẩm, DEV
2 chủ thể/1 sản phẩm. Không sửa các nhãn đó để ép exact match.
