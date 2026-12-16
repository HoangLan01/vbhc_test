# Run TRAIN bổ sung 20261216_023257_3f2ca4

Người dùng đã train xong bộ **252 TRAIN + 29 DEV**. Đã kiểm checkpoint,
source/model/dataset hashes và tái suy luận trên DEV. Run hoàn tất hợp lệ,
nhưng **chưa có cải thiện toàn diện** so với run trước.

## Checkpoint được chọn và xác minh

`results/target_field_finetune_v2/20261216_023257_3f2ca4/checkpoint/`.

- Hoàn tất 5 epoch; chọn **epoch 3** theo field score DEV đã định.
- Model SHA-256: `0491b89c6f9035f79366004211e58daffd9e5d1c210070c99c9b178fd62384e3`.
- Đúng dataset `20261216_005417_train_supplement_e1145a/approved_fields_v1`,
  receipt SHA `1f28cf376919b99ea3cf633c586eb97e3d0fdecd29a2bb0247069abb432c73a7`.
- 459 cửa sổ TRAIN, profile `focal_differential_lr_quote_v3`, warm-up 2 epoch,
  cập nhật hai tầng cuối trong 3 epoch tiếp; resume từ checkpoint OTA.
- Cả 29 record DEV **giống hoàn toàn từng record** của run trước
  `20261215_144301_34be37`; input quote và định nghĩa metric không đổi.
- 23 artifact huấn luyện/checkpoint khớp completion manifest; tái suy luận
  checkpoint khớp đúng các metric DEV đã lưu khi chọn. 349 file bảo vệ không đổi.

Epoch 4–5 có loss TRAIN thấp hơn nhưng field score DEV giảm. Vì vậy dùng
`checkpoint/` epoch 3; `latest/` là trọng số cuối, không phải bản được chọn.
Không chọn lại theo EM đẹp hơn: epoch 2 có 8/29 record đúng nhưng field score
thấp hơn epoch 3, nên không đổi tiêu chí sau khi xem số đo.

## So sánh trên cùng 29 task DEV

| Chỉ số | Run trước, TRAIN 152 | Run bổ sung, TRAIN 252 |
|---|---:|---:|
| Bản ghi đủ 7 trường đúng | 6/29 (20,69%) | 7/29 (24,14%) |
| Chủ thể EM trên mẫu có nêu | 0/14 | 1/14 |
| Hạn nguyên văn EM trên mẫu có nêu | 6/9 | 6/9 |
| Sản phẩm EM trên mẫu có nêu | 0/11 | 0/11 |
| Chủ thể F1 ký tự span | 0,1191 | 0,1856 |
| Hạn F1 ký tự span | 0,8037 | 0,7176 |
| Sản phẩm F1 ký tự span | 0,0695 | 0,0467 |
| Điểm trung bình dùng chọn checkpoint | 0,4478 | 0,4393 |

Run mới thêm 3 record đúng nhưng làm sai 2 record mà run trước đúng; cả hai
cùng đúng 4 và cùng sai 20. Tăng ròng một record chưa đủ để kết luận tốt hơn,
đặc biệt khi F1 hạn/sản phẩm và điểm field tổng đều giảm.

Luật cũ trên chính DEV này vẫn đúng 7/29 record; checkpoint OTA + luật cũ
đúng 1/29. Neural target mới chưa vượt luật cũ ở chỉ số record. Đây là DEV
được dùng phát triển/chọn model và có annotation được hỗ trợ bằng cue nguồn;
**không phải test độc lập hoặc E5**. Task text được cấp sẵn qua quote oracle,
không tính việc trả lại quote là trích ranh giới nhiệm vụ thành công.

## Phân tích lỗi để chọn bước sửa

Trong các mẫu DEV gold có nội dung:

- Chủ thể: 8/14 bị bỏ trống, 3 bị lấy cụm ngắn hơn gold, 1 dài hơn, 1 sai cụm,
  1 khớp giá trị. Còn 4 lần đoán chủ thể trên mẫu gold trống.
- Hạn: 6/9 khớp, 2 lấy thiếu, 1 bị bỏ trống; 2 lần đoán trên gold trống.
- Sản phẩm: 7/11 bị bỏ trống, 3 lấy thiếu, 1 sai cụm; chưa có giá trị khớp đủ.

Inference chẩn đoán trên chính TRAIN (không dùng làm kết quả kiểm thử):

| Field | Số mẫu TRAIN có nội dung | Khớp trọn giá trị | F1 ký tự span |
|---|---:|---:|---:|
| Chủ thể | 83 | 8/83 | 0,3692 |
| Hạn | 25 | 11/25 | 0,7580 |
| Sản phẩm | 48 | 19/48 | 0,3863 |

Như vậy nguồn lỗi xuất hiện cả trên TRAIN. Chưa nên quy toàn bộ cho việc
DEV khác miền hoặc tiếp tục chỉ tăng epoch/thêm mẫu. Cần kiểm tra khả năng
head học field, presence gate và cách chọn span đầy đủ cùng với chất lượng
liên kết nhãn — không tự sửa nhãn đã chấp nhận để làm tăng metric.

Kiểm cơ học biên từ: TRAIN có 80/83 chủ thể, 23/25 hạn, 46/48 sản phẩm có
biên gold khôi phục được bằng biên từ hiện tại; DEV tương ứng 12/14, 9/9, 10/11.
Một số trường không thể EM hoàn hảo với cách gán nhãn từ hiện tại, nhưng lỗi
biên này chưa giải thích hết mức bỏ sót lớn.

### Ablation cổng hiện diện, chỉ dùng cache DEV

Trong các prediction bị trống ở mẫu gold có nội dung, đã có BIO token dương
nhưng bị presence gate lọc ở 6 mẫu chủ thể, 1 hạn và 5 sản phẩm. Thử bỏ gate
trên cùng output đã cache cho F1 span chủ thể=0,2524, hạn=0,7312, sản phẩm=0,1186,
nhưng tăng false positive; số record đúng giảm từ 7/29 xuống **2/29**.
Không áp ablation này hoặc thay ngưỡng của checkpoint đã chọn. Đây là chẩn
đoán cho việc cần sửa gate và decoder cùng nhau, không chứng minh cứ bỏ gate
là tốt. Không chạy train hoặc đo lại holdout trong kiểm tra này.

## Artifact kiểm chứng và tái lập

Trong run mới, `dev_comparison/` có prediction/metric/manifest của target,
luật cũ và OTA; giữ nguyên các file huấn luyện. Lệnh đã chạy:

```powershell
.\.venv\Scripts\python.exe scripts/compare_target_field_dev.py --approved data/annotations/task_field_packets/20261216_005417_train_supplement_e1145a/approved_fields_v1 --checkpoint results/target_field_finetune_v2/20261216_023257_3f2ca4/checkpoint --output results/target_field_finetune_v2/20261216_023257_3f2ca4/dev_comparison
```

Không chạy lại lệnh vào thư mục output đã tồn tại. Bằng chứng ở
`evidence/target_field_run_checks/20261216_025245_3f2ca4/`:

- `verification.json`: đối chiếu hai run, paired record changes, TRAIN fit,
  phân loại lỗi, biên từ và ablation; mọi số đo được tính từ prediction/nhãn.
- `field_error_categories.csv`: ID/split/field/loại lỗi/số ký tự, không chép
  toàn văn vào bảng chẩn đoán.
- `TRAIN_diagnostic_predictions.json`, `TRAIN_diagnostic_metrics.json`:
  diagnostic trên TRAIN, không dùng như điểm test.
- `presence_gate_ablation_predictions.json`, `presence_gate_ablation_metrics.json`.
- `check_run_source.py`: mã kiểm chứng/inference diagnostic được lưu lại.

Không đổi gold, split, ứng dụng hay các run cũ; không khởi động train thêm.
Checkpoint mới vẫn là bản nghiên cứu. Bước phù hợp tiếp theo là thí nghiệm
có kiểm soát head/presence/span decoding trên TRAIN/DEV, giữ dữ liệu đã chốt,
trước khi lại yêu cầu bổ sung hoặc gán lại nhãn.
