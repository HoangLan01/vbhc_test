# Kết quả fine-tune field TRAIN/DEV ngày 15/12/2026

Đã hoàn thành gói nhãn được người dùng xác nhận và fine-tune PhoBERT từ
checkpoint OTA. **Bản PhoBERT thuần chưa tốt hơn luật trên DEV này**; không
thay mô hình nghiệp vụ hoặc báo cáo điểm đẹp hơn số đo thật.

## Nhãn và checkpoint đã có

Người dùng xác nhận nguyên gói 181 task, gồm trường trống. Bản riêng tại
`data/annotations/task_field_packets/20261215_141505_review_2737eb/approved_fields_v1/`;
reviewer `user_in_conversation`, xác nhận theo lô, không giả review GUI riêng.
Giữ 162 ID cũ và 19 ID DEV bổ sung có mapping, không đổi split/gold holdout.

| Nhãn được chấp nhận | TRAIN | DEV |
|---|---:|---:|
| Task | 152 | 29 |
| Chủ thể có nội dung | 22 | 14 |
| Hạn có nội dung | 10 | 9 |
| Sản phẩm có nội dung | 11 | 11 |
| Vai trò có nội dung | 7 | 1 |

207 unit âm chỉ tái dùng auxiliary task-presence; không suy nhãn field vắng
mặt từ unit gold. Lượt train lấy 152 unit âm TRAIN theo lựa chọn cố định.
152 task không đồng nghĩa 152 ví dụ dương cho từng trường. Các field dương
còn ít và nhãn được hỗ trợ bằng luật trước khi người dùng chấp nhận theo lô;
không mô tả như một vòng field blind A/B mới.

Checkpoint:
`results/target_field_finetune_v2/20261215_144301_34be37/checkpoint/`.
Profile `focal_differential_lr_quote_v3`, hoàn tất **5 epoch**, chọn **epoch 5**.
SHA-256 model: `873074a37bf5cc2269cb13621f83db194825881ec2781fad686a9b3de7886577`.

Kế thừa encoder/task/actor heads của checkpoint OTA `20261215_133103_ota_pilot_fde615`;
thêm deadline/product BIO, presence và role. Hai epoch đầu warm-up head, ba
epoch tiếp cập nhật hai tầng encoder cuối. LR encoder=1e-5, actor=2e-4,
head mới=1e-3; focal loss, lấy mẫu tăng trọng số cửa sổ TRAIN có field dương.
317 cửa sổ, seed 43, batch 4, CPU 4 threads.

Toàn bộ nhãn trường TRAIN nằm trong quote đã chọn. Model nhận quote oracle
và giữ quote làm task text; context đầy đủ vẫn nằm trong gói review. Không
tính việc trả lại task text được cấp sẵn là thành tích trích ranh giới.

```powershell
.\.venv\Scripts\python.exe scripts/finetune_target_fields_balanced.py --approved data/annotations/task_field_packets/20261215_141505_review_2737eb/approved_fields_v1 --checkpoint results/task_extraction/20261215_133103_ota_pilot_fde615/checkpoint --epochs 5 --warmup-epochs 2 --input-mode quote --actor-learning-rate 0.0002 --train-layers 2 --threads 4
```

Run có config/source hashes, log, chỉ số/prediction/cache DEV từng epoch,
lựa chọn lấy mẫu và `completion.json`. Chọn checkpoint bằng trung bình field:
1/2 F1 ký tự span + 1/4 EM trên mẫu có nội dung + 1/4 độ đúng vắng mặt.
Ngưỡng presence chọn trên DEV; không dùng holdout để train/chọn/đo lại.

Hai lượt trước được giữ nguyên artifacts, có receipt dừng trong evidence:

- `results/target_field_finetune/20261215_142418_e7c749/`: dừng sau hai epoch vì
  ba field đều trống dù loss giảm; không phát hành completion nghiệm thu.
- `results/target_field_finetune_v2/20261215_143543_347e16/`: lịch context rộng
  được thay trong phát triển DEV sau khi xác minh nhãn TRAIN đều trong quote.

## So sánh trên cùng 29 task DEV, quote oracle

| Phương pháp | Bản ghi đủ 7 trường đúng | EM bản ghi |
|---|---:|---:|
| Luật cũ | 7/29 | 24,14% |
| PhoBERT OTA + luật cũ | 1/29 | 3,45% |
| PhoBERT fine-tune target, neural cho field | 6/29 | 20,69% |
| PhoBERT target + ràng buộc cú pháp nguồn | 23/29 | 79,31% |
| Chỉ cú pháp nguồn chặt | 27/29 | 93,10% |

**Không trình bày 93,10% hoặc 79,31% là điểm PhoBERT thuần hay test độc lập.**
Cú pháp nguồn chặt dùng đúng module từng hỗ trợ điền annotation, sau đó người
dùng chấp nhận gói. DEV thuận lợi cho luật và đã được dùng để phát triển/chọn
model. Ablation không neural còn hơn bản kết hợp: chưa có bằng chứng neural
fallback giúp cải thiện trên gói này. Mẫu DEV bổ sung cũng ưu tiên cue trường,
không đại diện một tập kiểm thử tự nhiên độc lập mới.

Không so trực tiếp 6/29 với 0/61 holdout trước: khác tập và task text nay được
giữ từ quote oracle. Chưa có kết quả E3 độc lập mới hoặc E5.

### PhoBERT thuần trên các trường có nội dung

| Trường | Support DEV | EM không rỗng | F1 ký tự span |
|---|---:|---:|---:|
| Chủ thể | 14 | 0/14 | 0,1191 |
| Hạn nguyên văn | 9 | 6/9 | 0,8037 |
| Sản phẩm | 11 | 0/11 | 0,0695 |

Mô hình đã học hạn, nhưng chưa trích đủ cụm chủ thể/sản phẩm. Không lấy nhiều
ô trống đúng hoặc role khớp một mẫu làm bằng chứng chất lượng cao. Epoch 4 có
EM bản ghi 8/29 nhưng điểm field thấp hơn epoch 5; giữ tiêu chí chọn đã định,
không đổi sang chọn số đẹp hơn sau khi xem DEV.

## Artifact và kiểm chứng

Các thư mục dưới run:

- `dev_comparison/`: tái suy luận checkpoint, đối chiếu luật cũ/OTA/target.
- `dev_source_guard/`: bản kết hợp, công khai cờ luật trùng hỗ trợ annotation.
- `dev_source_syntax_only/`: ablation không neural, cùng input/mẫu số.

Mỗi bản có prediction, metric và manifest/hash. Mã: `compare_target_field_dev.py`,
`target_field_source_guard.py`, `evaluate_guarded_target_dev.py`. Decoder nhận
ID/quote/source refs và prediction neural; không nhận đáp án field/phòng hoặc
dùng task ID làm luật. Cú pháp nguồn và neural fallback có provenance riêng.

```powershell
.\.venv\Scripts\python.exe scripts/compare_target_field_dev.py --approved data/annotations/task_field_packets/20261215_141505_review_2737eb/approved_fields_v1 --checkpoint results/target_field_finetune_v2/20261215_144301_34be37/checkpoint --output results/target_field_finetune_v2/REPRO_NEW/dev_comparison
.\.venv\Scripts\python.exe scripts/verify_target_field_run.py
```

Output tái lập phải mới. Chứng cứ:
`evidence/target_fields/20261215_140451_380996/verification.json` xác nhận chọn
epoch đúng tiêu chí, tái suy luận khớp log, tính lại mọi bảng từ prediction,
field literal/span/ISO và hash hợp lệ. **43 test qua; 274 file bảo vệ không đổi.**
Giữ nguyên model ứng dụng, gold/split, holdout, cấu hình phòng và các run cũ.

## Kết luận sử dụng

Giữ neural checkpoint làm bản nghiên cứu, **chưa thay model ứng dụng**.
Cú pháp nguồn là baseline tốt hơn trên DEV hiện tại; cần tập field gán độc lập
để xác nhận ưu thế ngoài annotation đã được hỗ trợ bởi cùng luật. Giữ nguyên
kết quả thấp của neural, không sửa nhãn/số đo để làm đẹp bảng.

Muốn nâng PhoBERT cần tăng **field dương TRAIN được xác nhận**, nhất là cụm
chủ thể dài, sản phẩm và liên kết về từng task. Tái dùng 181 quyết định đã chốt,
không gán lại holdout. Chỉ tăng epoch trên 22/10/11 mẫu dương hiện tại chưa đủ
căn cứ kỳ vọng chất lượng tốt. Giữ DEV cố định; kết luận cuối cần test field
phù hợp độc lập mới.
