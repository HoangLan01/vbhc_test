# E5: phòng đã chốt, pipeline đã chạy, matching chờ đối chiếu

**Cập nhật mới:** người dùng không muốn rà339 hàng và đã yêu cầu chấm tự
động. Đã có điểm E5 tự động theo giao thức riêng, giữ đủ inventory và không
giả review người: [E5_AUTOMATIC_RESULTS.md](E5_AUTOMATIC_RESULTS.md).
Phần workflow review thủ công bên dưới là tùy chọn lịch sử, không phải việc
người dùng bắt buộc phải làm để có kết quả tự động. Không dùng điểm tự động
như chứng nhận coverage đầy đủ/test độc lập mới.

Cập nhật17/12/2026. Người dùng chấp nhận cụ thể gói23 phòng trong hội thoại:
“Tôi đã xem và chấp nhận23 phương án trong gói”. Đã ghi receipt theo lô,
không tạo23 thao tác GUI giả hoặc thay các review trường của META01.

## Phòng và reference

- Giữ nguyên61 task cũ và55 task mới được người dùng giữ lại:116 task.
-85 task thuộc cấp xã đều có phòng đã được xác nhận;31 ngoài phạm vi.
- Tổng85 phòng: KT32, HTDTMT28, VHXH16, VP7, NVTP2.
-23 bổ sung đúng gói đã xem: KT8, HTDTMT12, VP3. Giữ nguyên27 phòng mới
  đã chốt trước và mọi quyết định của61 task gốc.
- Tất cả task ID, document ID, fields/evidence và nhãn phạm vi giữ nguyên;
  không sửa unit labels, split, model nghiệp vụ hoặc source_actor theo phòng.

Receipt:
`data/annotations/e5_routing_packets/20261217_pending23/acceptances/20261217_023847_361441/routing_approval.json`.
Reference mới:
`data/annotations/e5_references/20261217_routes_confirmed_v1/`.

Đây là reference trường/phòng đã được review, chưa tự nâng thành chứng nhận
semantic coverage toàn110 trang. State GUI79 vẫn giữ revision80 với các
quyết định gốc;23 phòng bổ sung được lưu ở receipt/reference mới. Không đọc
counter pending của GUI cũ rồi yêu cầu người dùng chốt23 phòng lần nữa.

## Lượt suy luận thật đã hoàn tất

Run: `results/e5_pipeline/20261217_frozen_v1/`.
Lock: `evidence/e5_pipeline/20261217_frozen_v1/selection_lock.json`.

| Bước | Kết quả inventory, không phải metric chất lượng |
|---|---:|
| PDF gốc đã đọc lại | 24 |
| Trang đã đi qua parser | 110 |
| Trang ít chữ native được gọi OCR | 15 |
| Segment mới trích từ nguồn | 1.342 |
| Mảnh nguồn đưa qua detector | 2.088 |
| Prediction cấp xã được pipeline xuất | 330 |

Pipeline không đọc task/quote gold để tạo prediction. Nó tách block/semicolon
và chia tiếp theo giới hạn token, dùng PhoBERT detector cũ đã khóa để chọn
candidate cấp xã; structured epoch3 trích field từ candidate do detector
chọn; hybrid phân luồng với chức năng/hiệu lực đã xác nhận. Không gọi việc
dùng nguyên candidate làm task text là neural BIO học ranh giới đầu cuối.

Models: detector `models/task_detector/20261207_011842_target_dev_3234e5`,
structured extractor `target_field_structured_v2/20261216_141901_e47578/checkpoint`,
MiniLM embedding cục bộ. Routing as_of15/12/2026, alpha0,75, threshold0,35,
margin0,05; các tham số khóa trước lượt chạy, không đổi theo output.

Đã kiểm94 source/model/config/code hashes,6 artifact trong completion,
330 prediction có span đúng chữ nguồn và deadline không có ISO bịa. Hậu
kiểm nguồn sau inference cho thấy toàn bộ1.342 vị trí/text trích lại khớp
snapshot nguồn cũ, không thiếu/thêm/đổi text. Snapshot chỉ dùng hậu kiểm,
không được đọc làm text đầu vào cho predictor. Bản sao code theo lock đã lưu.
29 file nguồn/gold gốc theo dõi không đổi. Không chạy TRAIN.

## Matching đã tạo và tool desktop

Gói hiện hành: `results/e5_pipeline/20261217_frozen_v1/matching_final_reference/`.
Gói `matching_review/` trước đó là bản tham chiếu còn chờ23 phòng; giữ để
truy vết, không yêu cầu người dùng rà bản cũ.

Hungarian một-một trong từng tài liệu, với ngưỡng đề xuất0,25 đã định trong
mã:0,85 F1 multiset token +0,15 Jaccard tập trang. Giữ dummy cho FN/FP,
không ghép khác tài liệu hoặc dùng lại một prediction nhiều lần.

-76 cặp đề xuất.
-9 task cấp xã tham chiếu chưa ghép.
-254 output chưa ghép.
- Tổng339 hàng, bao phủ đủ85 task cấp xã và330 prediction.

**Những số trên chưa phải TP/FN/FP đã được người chốt, không phải P/R/F1.**
Ngưỡng matching dùng gợi ý, không tự biến độ giống chữ thành đúng nhiệm vụ.
Các flag đúng/sai chính thức và reviewer/rationale vẫn để chờ; machine
suggestion nằm riêng. Không xóa output để làm đẹp kết quả.

Mở `Mo_Tool_Matching_E5.cmd` hoặc:

```powershell
.\.venv\Scripts\python.exe scripts/review_e5_matching.py
```

Tool đã mở gói thật, có:

1. So sánh nội dung/actor/hạn/sản phẩm/phòng hai bên bằng nhãn tiếng Việt;
   mở PDF nguồn, chọn văn bản kể cả văn bản không có task/output.
2. Đổi/tách cặp; khi chuyển một prediction sang task khác, hủy xác nhận của
   các hàng liên quan để không giữ nhãn đúng/sai cho cặp đã đổi.
3. F5 xác nhận hàng đang xem sau khi đối chiếu. Không coi cùng trang hoặc
   giống vài từ là cùng nhiệm vụ. Prediction chỉ bao phủ một phần quan
   trọng của nhiệm vụ ghép không tự được tính là đúng đủ nhiệm vụ.
4. Các output/gold chưa ghép có thể rà danh sách theo từng văn bản và xác
   nhận theo lô; audit ghi đúng một thao tác theo lô, không giả nhiều click.
5. Có xác nhận độ phủ nguồn từng văn bản hoặc theo lô toàn24 tài liệu để
   tái dùng việc đã rà; chỉ dùng khi người dùng đã kiểm đủ trang/task.
   Không yêu cầu nhập lại61/55 task và không tự đánh dấu hộ người.
6. Lưu/resume/lock/backup/audit, xuất tiến độ. Nút chấm chỉ bật khi matching
   được đối chiếu đủ, phòng không pending và nguồn/gold đủ coverage đã được
   người xác nhận, gồm cả tài liệu âm không có task.

`desktop_review/` lưu riêng bên trong gói matching. Điểm E5 khi đủ điều
kiện sẽ nằm ở `desktop_review/scores/<timestamp>/metrics.json`; hiện chưa
có metric E5 thật. Bộ chấm tính detection và complete-record P/R/F1 với
các tiêu chí task/chủ thể/hạn/sản phẩm/phòng; không gọi đó là E3 EM7 trường.

## Tái lập và kiểm chứng

Các lệnh đã chạy, không ghi đè thư mục đang có:

```powershell
.\.venv\Scripts\python.exe scripts/e5_pipeline.py lock --output evidence/e5_pipeline/20261217_frozen_v1/selection_lock.json
.\.venv\Scripts\python.exe scripts/e5_pipeline.py run --lock evidence/e5_pipeline/20261217_frozen_v1/selection_lock.json --output results/e5_pipeline/20261217_frozen_v1
.\.venv\Scripts\python.exe scripts/e5_matching.py draft --reference data/annotations/e5_references/20261217_routes_confirmed_v1 --run results/e5_pipeline/20261217_frozen_v1 --output results/e5_pipeline/20261217_frozen_v1/matching_final_reference
```

23 test E5 qua (raw parser/OCR fixture, offset/whitelist, inventory/global
assignment, receipt đúng gói, reference chỉ đổi phòng, review/GUI/lock và
gate chấm khi đủ coverage).27 test gold/evaluation/QC hồi quy qua. Đã xem
ảnh riêng cửa sổ GUI fixture; không thực hiện xác nhận trên matching thật.
Đã sửa loader E5 của `evaluate_task_gold.py` để hỗ trợ snapshot nguồn mới
được hash/bind trong run, không bắt prediction sử dụng segment ID gold cũ.

`evidence/e5_pipeline/20261217_frozen_v1/verification.json` và
`raw_snapshot_comparison.json` ghi kiểm chứng. Kết quả vẫn là đánh giá đầu
cuối trên bộ đã được sử dụng/xem lỗi trong nghiên cứu, không test độc lập
mới. Không chọn lại model hoặc ngưỡng dựa trên lượt này.
