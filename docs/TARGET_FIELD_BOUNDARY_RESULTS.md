# Kiểm chứng run boundary 511213 ngày 16/12/2026

Run `results/target_field_boundary_v1/20261216_134815_511213/` đã hoàn tất
5 epoch trên bộ approved 252 TRAIN/29 DEV. Tái suy luận từ checkpoint khớp
prediction đã lưu và metric DEV. **Có tiến bộ về F1 span, nhưng chưa tốt hơn
toàn diện: EM bản ghi giảm, sản phẩm chưa khớp trọn mẫu DEV nào.**

Kiến trúc `boundary_joint_v1`: residual BIO, head biên, presence pool token,
decoder một span so với all-O. Khởi tạo từ OTA, không tiếp tục epoch run cũ.
Chọn **epoch 3** bằng field score DEV đã định; giữ nguyên tiêu chí lựa chọn.
Epoch 1 có 7/29 record đúng nhưng field score thấp hơn, không đổi checkpoint
sau khi nhìn số record. `latest/` là epoch 5, không phải checkpoint được chọn.

Model SHA-256:
`c94d4ed231073fede605e074d127c2fabd086d78831d9990189ae515330f0981`.
Receipt dataset:
`1f28cf376919b99ea3cf633c586eb97e3d0fdecd29a2bb0247069abb432c73a7`.

## So sánh cùng 29 DEV, quote oracle

Đối chứng gần nhất: `target_field_finetune_v2/20261216_023257_3f2ca4`,
cùng dataset 252 TRAIN/29 DEV. Đáp án field và quote không thay đổi.

| Chỉ số | BIO/presence cũ | Boundary mới |
|---|---:|---:|
| Điểm field chọn checkpoint | 0,4393 | 0,5114 |
| F1 ký tự span chủ thể | 0,1856 | 0,3922 |
| F1 ký tự span hạn | 0,7176 | 0,8571 |
| F1 ký tự span sản phẩm | 0,0467 | 0,1979 |
| Chủ thể khớp trọn trên mẫu có nêu | 1/14 | 2/14 |
| Hạn khớp trọn trên mẫu có nêu | 6/9 | 6/9 |
| Sản phẩm khớp trọn trên mẫu có nêu | 0/11 | 0/11 |
| Đoán chủ thể khi gold trống | 4/15 | 6/15 |
| Đoán hạn khi gold trống | 2/20 | 0/20 |
| Đoán sản phẩm khi gold trống | 0/18 | 3/18 |
| Bản ghi đủ trường đúng | 7/29 (24,14%) | 5/29 (17,24%) |

Điểm field tăng nhờ mức khớp span tốt hơn; việc lấy đủ cả cụm chủ thể/sản phẩm
và kiểm soát đoán thừa vẫn yếu. Luật cũ cùng quote đạt 7/29 record, OTA+luật
1/29; không tuyên bố neural mới vượt luật về record EM. Role khớp 1/1 mẫu
DEV có role, support quá nhỏ để suy rộng.

## Phạm vi và sử dụng

### TRAIN fit và phân loại lỗi

Inference trên chính252 TRAIN của checkpoint epoch3, chỉ để chẩn đoán:

| Field | EM không rỗng BIO cũ | EM không rỗng boundary mới | F1 span mới |
|---|---:|---:|---:|
| Chủ thể | 8/83 | 44/83 | 0,7290 |
| Hạn | 11/25 | 19/25 | 0,8476 |
| Sản phẩm | 19/48 | 25/48 | 0,6282 |

TRAIN fit đã cải thiện, không còn yếu ở cùng mức ban đầu. Tuy nhiên TRAIN
không là tập kiểm thử; mức tăng này chưa chứng minh tổng quát hóa tốt.
DEV sản phẩm: 9/11 bị lấy thiếu cụm, 1 bỏ trống, 1 sai cụm. Chủ thể: 2/14
khớp trọn, 4 thiếu cụm, 4 bỏ trống, 2 sai cụm, 2 thừa cụm. Mẫu gold trống
có6 FP chủ thể và3 FP sản phẩm. Hạn có6/9 khớp,2 thiếu cụm,1 bỏ trống.

So record theo cặp: cả hai đúng4, chỉ cũ đúng3, chỉ mới đúng1, cả hai sai21.
Không dùng sự tăng F1 để che mất việc mất ròng2 record đúng.

## Giới hạn diễn giải

Đây là DEV đã được dùng chọn cutoff/checkpoint, không phải test độc lập.
Nhãn field được hỗ trợ bằng luật rồi được người dùng chấp nhận theo lô;
không gọi đó là annotation field blind A/B. Task text được cấp qua quote
oracle; không dùng việc trả lại quote để tuyên bố trích ranh giới hay E5.

Giữ checkpoint mới làm bản nghiên cứu có tiến bộ về span. Chưa thay model
nghiệp vụ, chưa thêm epoch hoặc yêu cầu gán lại nhãn. Nếu phát triển tiếp,
cần ưu tiên lỗi biên đầy đủ của chủ thể/sản phẩm và false positive trên
trường trống; đánh giá đồng thời span F1, EM không rỗng và record EM.
Thay head, loss, pooling và decoder cùng lúc nên chưa quy mức tăng cho
một thành phần riêng khi chưa có ablation kiểm soát.

## Lệnh và artifact kiểm chứng

Đã chạy:

```powershell
.\.venv\Scripts\python.exe scripts/compare_target_field_dev.py --approved data/annotations/task_field_packets/20261216_005417_train_supplement_e1145a/approved_fields_v1 --checkpoint results/target_field_boundary_v1/20261216_134815_511213/checkpoint --output results/target_field_boundary_v1/20261216_134815_511213/dev_comparison
.\.venv\Scripts\python.exe evidence/target_field_boundary_checks/20261216_511213/check_run.py
```

`dev_comparison/` chứa prediction/metric/manifest target, luật cũ và OTA trên
cùng mẫu. Diagnostic TRAIN và error categories riêng ở
`evidence/target_field_boundary_checks/20261216_511213/`; không coi TRAIN fit
là kết quả kiểm thử. Các script kiểm chứng chỉ đọc dữ liệu/model, tạo đầu ra
mới; không train lại hoặc sử dụng nhãn holdout để chọn cấu hình.

`verification.json` xác nhận32 source hashes,24 artifact run mới và23 artifact
run cũ khớp;3.243 file được theo dõi giữ nguyên hash trước/sau diagnostic.
Mọi prediction đã kiểm ID/thứ tự, chữ nguồn/span và deadline; prediction DEV
tái suy luận bằng checkpoint giống hệt prediction epoch3 đã lưu.
Tính lại metric cả5 epoch xác nhận chọn epoch3 đúng tiêu chí. Không sửa mã
model/trainer trong bước kiểm này; không có lý do chạy lại test chức năng
chỉ vì bổ sung tài liệu và diagnostic. `git diff --check` được dùng để kiểm
thay đổi tài liệu.
