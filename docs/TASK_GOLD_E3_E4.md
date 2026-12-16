# Gold nhiệm vụ và phân phòng E3/E4 ngày 15/12/2026

Người dùng đã xác nhận theo lô: “áp gói QC này để hoàn thiện gold E3/E4 nhé bro”.
Đã áp đúng gói `evidence/task_gold_review_checks/20261215_084516_434214_complete_qc/`
và phát hành gold riêng, không cần nhập lại hay xác nhận lại các task.

## Bản được nghiệm thu

Thư mục gold:
`data/annotations/research_refresh/20261207_074912_493f94d5/holdout_labels_v1/task_gold_review_v1/exports/20261215_092650_547535_approved/`.

- `tasks_gold.csv`: **61 task chuẩn**, trường/span và quyết định phòng đã xác nhận.
- `duplicate_aliases.json`: 2 alias giữ nguyên ID và bản ghi trước gộp trong `review_state.json`.
- `task_unit_mapping.csv`: mapping về annotation unit; không sửa ID segment/unit.
- `approval_manifest.json`: `approved=true`, phạm vi `E3_TASK_FIELDS_AND_E4_ROUTING`,
  người xác nhận `user_in_conversation`, hash các đầu ra và provenance chấp nhận QC theo lô.
- `unit_label_differences.json`: giữ 3 khác biệt phạm vi đã có giữa review task
  và unit gold; không sửa nhãn/số đo E1/E2.

| Thống kê gold | Số lượng |
|---|---:|
| Task chuẩn | 61 |
| Task cấp xã có phòng chủ trì | 35 |
| Task ngoài phạm vi cấp xã | 26 |
| Chủ trì KT / VHXH / HTDTMT / VP | 17 / 8 / 6 / 4 |
| Chủ trì NVTP | 0 |
| Task sửa trường theo gói | 15 |
| Alias trùng được giữ | 2 |
| Cờ QC / task chờ review | 0 / 0 |
| Danh mục unit đã chốt | 1.342 / 1.342 |
| Văn bản đã xác nhận đủ trang cho E5 | 0 / 24 |

Sửa 10 ô chủ thể, 4 thời hạn nguyên văn, 4 loại thời hạn, 1 ISO có ngày đầy đủ
và 4 sản phẩm, gộp trong 15 task. Giữ các khoảng quý/hạn định kỳ với ISO trống.
35 phòng chủ trì là số sau bỏ hai bản trùng (trước đó 37); không đổi phòng,
phối hợp, thời điểm, căn cứ hoặc người đã chốt của bất kỳ quyết định gốc nào.
Không thêm task để cân bằng lớp NVTP.

## Truy vết và kiểm chứng

Manifest gói QC được chấp nhận có SHA-256:
`f3a7eb9c7afc75917d76de0cfb06d720364b9ef1e8288f31cdc9662f3bd39b24`.

State chuyển revision **63 → 64**, đúng một giao dịch
`accept_source_grounded_qc_packet_in_batch`. Không giả thêm 15 lần bấm GUI
hoặc một vòng review phòng mới. Field review cũ được giữ trong `previous_review`;
quyết định phòng cũ chỉ gắn lại fingerprint task sau sửa với provenance QC.

- State trước: `2fe35f6694b14b70e30eb65dd42122a699cd5255a3bc100e6db1d3c9d8adc699`.
- State sau: `27331eb4dd2f6b52e3a2608a1118d2019e722baa908e990944bebf356c7c6374`.
- Snapshot trước sửa, audit, mã áp dụng và toàn bộ gói đã duyệt:
  `data/annotations/research_refresh/20261207_074912_493f94d5/holdout_labels_v1/task_gold_review_v1/qc_acceptances/20261215_092650_074813_6cebea/`.
- Báo cáo kiểm chứng:
  `evidence/task_gold_qc_acceptances/20261215_092649_060359_accepted/verification.json`.

Đã kiểm tra loader gold thật, mọi output hash/span/ngày, 64 giao dịch và backup,
15 task sửa đúng candidate, 2 alias, toàn bộ 63 quyết định phòng gốc, và 103
file được bảo vệ trước/sau (nguồn, nhãn A/B, gold unit, split, cấu hình, model,
run E1/E2 và các file nghiệp vụ hiện có). Các file này giữ nguyên hash.

Kiểm thử dữ liệu tổng hợp: **27 test đạt** bằng lệnh:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p '*task_gold*.py' -v
```

## Lệnh áp gói và giới hạn

`scripts/accept_task_gold_qc.py` yêu cầu đường dẫn gói, fingerprint manifest,
người xác nhận, lý do và nguyên văn xác nhận. Lệnh đã chạy với gói và hash ở
trên, reviewer `user_in_conversation`; ghi snapshot rồi một giao dịch và xuất
gold approved riêng. Thêm `--validate-only` để chỉ đối chiếu mà không ghi.
Không chạy lại trên revision 64: gói revision 63 sẽ bị từ chối nhằm bảo vệ
quyết định mới. Khi cần, dùng bản approved đã phát hành, không tạo lại nhãn.

Manifest approved của phiên bản xuất là căn cứ nghiệm thu; cờ `gold_approved`
trong tiến độ state workbench vẫn là cờ draft kế thừa, không đại diện cho các
phiên bản đã xuất. Workbench vẫn cho phép làm phiên review tiếp theo; mọi sửa
sau này phải xuất phiên bản mới, không ghi đè bản này.

Đây là gold được hỗ trợ đề xuất rồi người dùng xác nhận theo lô sau review
task/phòng. Không mô tả như một vòng gán trường/phòng hoàn toàn độc lập mới.
Phân luồng theo cơ cấu được xác nhận hiệu lực 01/12/2026, thời điểm áp dụng
15/12/2026; không gọi là phân công lịch sử vào ngày văn bản.

Sau nghiệm thu gold, đã triển khai PhoBERT extractor thử trên OTA và ba bộ
phân luồng, khóa cấu hình, tạo prediction/log/hash và chấm đủ 5 đối chứng.
Code, checkpoint và số đo thật tại [E3_E4_EXPERIMENTS.md](E3_E4_EXPERIMENTS.md).
Lượt đầu là E3 oracle quote và E4 oracle task. Sau đó đã có target field
fine-tuning và đối chiếu DEV tại [TARGET_FIELD_RESULTS.md](TARGET_FIELD_RESULTS.md).
E4 vẫn có 35 task có phòng, thiếu mẫu NVTP chủ trì. E5 còn thiếu rà đủ trang
24 văn bản và prediction/matching thực tế, không suy từ các điểm oracle này.
