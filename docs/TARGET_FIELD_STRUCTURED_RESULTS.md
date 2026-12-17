# Kiểm chứng run structured e47578 ngày 16/12/2026

Run `results/target_field_structured_v2/20261216_141901_e47578/` hoàn tất
5 epoch trên cùng bộ approved 252 TRAIN/29 DEV. Tái suy luận checkpoint
khớp prediction/metric đã lưu. Chọn **epoch 3** đúng tiêu chí field score.

**Giảm đoán thừa và tăng record EM trên DEV; chưa giải quyết đầy đủ việc
lấy trọn cụm.** Không trình bày như cải thiện ở mọi chỉ số hoặc test độc lập.

Model SHA-256:
`3a2a3f4ea0c3a6f62fde80f00663d7f4fa6e4d7e89ffe8b34a186101bf08f809`.
Dataset receipt:
`1f28cf376919b99ea3cf633c586eb97e3d0fdecd29a2bb0247069abb432c73a7`.

## So với boundary v1 trên cùng 29 DEV

Đối chứng: `target_field_boundary_v1/20261216_134815_511213`, cùng nhãn,
quote oracle, split, các trường chấm và tiêu chí chọn checkpoint.

| Chỉ số | Boundary v1 | Structured v2 |
|---|---:|---:|
| Điểm field tổng | 0,5114 | 0,5339 |
| Bản ghi đúng đủ trường | 5/29 (17,24%) | 9/29 (31,03%) |
| Chủ thể EM trên mẫu có nêu | 2/14 | 2/14 |
| Hạn EM trên mẫu có nêu | 6/9 | 6/9 |
| Sản phẩm EM trên mẫu có nêu | 0/11 | 1/11 |
| FP chủ thể trên gold trống | 6/15 | 2/15 |
| FP hạn trên gold trống | 0/20 | 0/20 |
| FP sản phẩm trên gold trống | 3/18 | 0/18 |
| F1 ký tự span chủ thể | 0,3922 | 0,2163 |
| F1 ký tự span hạn | 0,8571 | 0,7757 |
| F1 ký tự span sản phẩm | 0,1979 | 0,3279 |

Bản mới ít đoán thừa hơn, sản phẩm khớp tốt hơn, nhưng mất một phần recall/
span chủ thể và hạn. Tăng record EM không đồng nghĩa đã lấy trọn cụm tốt
ở mọi field. Luật cũ trên cùng DEV đạt 7/29 record, OTA+luật 1/29; mức9/29
của v2 chỉ là kết quả phát triển trên DEV đã dùng chọn cấu hình.

## Epoch và phạm vi

### Diagnostic TRAIN và lỗi DEV

Inference trên chính 252 TRAIN của checkpoint epoch3, không là kiểm thử:

| Field | EM không rỗng v1 | EM không rỗng v2 |
|---|---:|---:|
| Chủ thể | 44/83 | 31/83 |
| Hạn | 19/25 | 10/25 |
| Sản phẩm | 25/48 | 18/48 |

TRAIN record EM giảm153/252→142/252. FP chủ thể giảm27→3, hạn4→1, sản phẩm
15→8; nhưng số mẫu có field bị bỏ trống tăng: chủ thể10→40, hạn3→14,
sản phẩm2→22. Vì vậy v2 đang bảo thủ hơn, chưa chứng minh học lấy đủ cụm
tốt hơn trên TRAIN. Vai trò TRAIN EM có nội dung giảm11/26→0/26; DEV role
0/1, cần nêu rõ khi đánh giá bản ghi.

DEV chủ thể: 2/14 khớp,9 bỏ trống,1 thiếu cụm,1 thừa cụm,1 sai cụm.
DEV sản phẩm: 1/11 khớp,5 bỏ trống,4 thiếu cụm,1 thừa cụm. Hạn:6/9 khớp,
2 bỏ trống,1 thiếu cụm. Ít lỗi thiếu cụm hơn v1 đi kèm nhiều lần trả trống
hơn; không diễn giải số lỗi thiếu cụm giảm riêng lẻ như đã giải quyết xong.

Theo cặp record DEV: cả hai đúng4, chỉ mới đúng5, chỉ cũ đúng1, cả hai sai19.

## Lựa chọn checkpoint

| Epoch | Field score | Record đúng | Loss TRAIN |
|---|---:|---:|---:|
| 1 | 0,2784 | 8/29 | 1,9497 |
| 2 | 0,4868 | 8/29 | 1,3735 |
| 3 | 0,5339 | 9/29 | 1,0643 |
| 4 | 0,5211 | 8/29 | 0,9504 |
| 5 | 0,4944 | 8/29 | 0,7942 |

Loss giảm tiếp nhưng field score DEV thấp hơn epoch3; không mặc định tăng
epoch hoặc chọn `latest/`. Cutoff posterior chọn trên DEV là chủ thể0,1,
hạn0,5, sản phẩm0,2; không đổi sau kiểm chứng. Posterior chưa được chứng
minh hiệu chuẩn.

Nhãn field được luật hỗ trợ rồi người dùng chấp nhận theo lô, không phải
annotation field blind A/B. DEV được dùng chọn cutoff/checkpoint qua nhiều
lượt phát triển. Task text vẫn là quote oracle được cấp sẵn; không có E5
hoặc đánh giá test field độc lập mới. Giữ nhãn/split/holdout/run/model nghiệp
vụ; chưa tự thay model ứng dụng hoặc khởi động train tiếp.

Các thay đổi loss/decoder/sampling cùng lúc chưa có ablation nên không quy
mức tăng cho một thành phần riêng. Nếu tiếp tục nghiên cứu, ưu tiên giảm
bỏ sót/thiếu cụm chủ thể và sản phẩm, giữ mức false positive đã giảm; không
chỉ tối ưu độ đúng ô trống hoặc chỉ tăng epoch.

## Artifact kiểm chứng

Đã chạy:

```powershell
.\.venv\Scripts\python.exe scripts/compare_target_field_dev.py --approved data/annotations/task_field_packets/20261216_005417_train_supplement_e1145a/approved_fields_v1 --checkpoint results/target_field_structured_v2/20261216_141901_e47578/checkpoint --output results/target_field_structured_v2/20261216_141901_e47578/dev_comparison
.\.venv\Scripts\python.exe evidence/target_field_structured_checks/20261216_e47578/check_run.py
```

`dev_comparison/` chứa prediction, metric, manifest của target/luật/OTA.
`evidence/target_field_structured_checks/20261216_e47578/` chứa script kiểm,
verification, prediction/metric diagnostic TRAIN, error categories và hash
file được bảo vệ. Diagnostic TRAIN không là kết quả kiểm thử độc lập.

Kiểm chứng33 source hashes và25 artifact run mới khớp;24 artifact v1 cũng
khớp.3.245 file được theo dõi không đổi hash. Năm epoch đều dùng đủ459
cửa sổ TRAIN đúng một lần/epoch, không replacement; metric từng epoch đã
tính lại từ prediction. Checkpoint tái suy luận khớp hệt prediction epoch3.
Không sửa mã model/trainer trong lần kiểm này; không train lại hoặc dùng
nhãn holdout để chọn cấu hình. `git diff --check` kiểm thay đổi tài liệu.
