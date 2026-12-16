# Gán nhiệm vụ holdout cùng QC trong một tool

## Gold E3/E4 đã khóa sau xác nhận QC theo lô

Ngày 15/12/2026 người dùng đã chấp nhận gói QC complete_qc: sửa trường cho
15 task, giữ 2 bản trùng thành alias. Gold riêng có **61 task chuẩn**, gồm
35 task có phòng/26 ngoài phạm vi; QC=0. Đường dẫn phiên bản approved,
hash, provenance và kiểm chứng tại [TASK_GOLD_E3_E4.md](TASK_GOLD_E3_E4.md).
Không cần gán lại hoặc xác nhận lại gói; không chạy lại gói revision 63.
Đã có lượt thử E3/E4 có prediction/log/hash tại
[E3_E4_EXPERIMENTS.md](E3_E4_EXPERIMENTS.md); độ phủ E5 vẫn 0/24. Các đoạn nói chưa áp gói ở dưới
mô tả trạng thái trước lần xác nhận này.

## QC sau khi đã chốt task/phòng

Ngày 15/12/2026 đã nhận đủ 63 quyết định người, không còn task chờ thao tác.
Kiểm tra nguồn phát hiện task trùng và các ô đang ghi không nêu nhưng trong
quote có chủ thể/thời hạn/sản phẩm rõ. Chỉ số **QC** trên thanh tiến độ khác
với số task đã review: review đủ chưa tự chứng minh dữ liệu sạch để tính điểm.

- **Chỉ các mục QC cần xử lý** tập trung vào các đoạn/task bị khoanh, không
  yêu cầu rà lại toàn bộ 1.342 unit hoặc 63 task. Cửa sổ mở thẳng chế độ này
  khi đã hết pending task nhưng còn QC.
- **Điền đề xuất sửa trường QC — chưa chốt** đưa cụm nguyên văn và span vào
  form, gồm chủ thể, thời hạn, loại/ISO có căn cứ và sản phẩm. Gợi ý chưa lưu;
  người duyệt kiểm tra, tick và chốt trường + phòng. Phòng đã chọn được giữ.
  Cụm lặp được chiếu từ vị trí cú pháp trong quote, không đoán lần xuất hiện
  đầu tiên của cả tài liệu. Tháng/quý/hạn định kỳ không bị suy thành ngày ISO.
- **Gộp các bản trùng hoàn toàn** chỉ gộp khi mọi trường/span và các quyết
  định phòng cũng giống nhau. Người duyệt xác nhận; giữ ID đầu làm chuẩn,
  bản kia là duplicate_alias kèm mapping/reviewer/lý do/audit. Không xóa ID,
  nguồn hoặc gán lại phòng. Nếu phòng khác nhau phải phân xử riêng.
- Khóa gold bị chặn khi còn cờ QC. Bản draft xuất thêm quality_issues và
  duplicate_aliases; không được dùng chúng như approved gold.

Báo cáo source QC và đề xuất theo lô hiện tại:
`evidence/task_gold_review_checks/20261215_084516_434214_complete_qc/review.html`.
Gói giữ 63 quyết định đã lưu, chỉ đề xuất canonical cho 2 cặp trùng và sửa
trường có source span. Chưa tự áp dụng sửa hoặc phê duyệt task gold. Đây là
kiểm tra cơ học kèm QC nguồn có căn cứ, không thay việc người có chuyên môn
xác nhận ý nghĩa và liên kết task/trường. Độ phủ E5 vẫn cần xác nhận riêng.

## Tool chốt trường nhiệm vụ và phân phòng E3/E4 (15/12/2026)

Mở tool mới tại root dự án:

```powershell
.\.venv\Scripts\python.exe scripts\review_task_gold.py --reviewer-id META01
```

Đổi mã nếu người thực sự review là người khác. Tool nạp sẵn **62 task** từ
gói đã nghiệm thu nhãn unit, tái dùng **11 lần rà trường** có fingerprint
khớp nguồn và điền **10 gợi ý trường** còn trống có span nguyên văn. Cả 62
task vẫn cần người chốt phòng/trạng thái; không tự biến đề xuất thành gold.
1.281 unit âm được tái dùng, không bắt nhập lại toàn bộ 1.342 unit.

Phiên riêng ở `holdout_labels_v1/task_gold_review_v1/`. Snapshot nguồn,
approved unit và cấu hình 5 phòng giữ hash riêng. Nhãn A/B, gold unit,
candidate, model, split, các run E1/E2 và DB nghiệp vụ được giữ nguyên.

### Review trong cùng một màn hình

1. Chọn task/đoạn ở cột trái; mặc định chỉ hiện phần còn chờ. Nguồn chữ/PDF
   ở cột kế bên. Bôi chọn nguồn rồi dùng **Chọn →** để điền trích dẫn, nội
   dung, chủ thể, thời hạn, sản phẩm. Có thể xem toàn văn cùng tài liệu.
2. Trường không nêu được để trống nhưng cần xác nhận đã rà nguồn. ISO phải
   khớp một ngày/tháng/năm rõ trong thời hạn gốc; không đoán từ năm hoặc chọn
   tùy tiện một ngày trong khoảng. Diễn đạt lại task không được gắn span giả.
3. Cột cuối cho chọn phòng chủ trì, các phòng phối hợp và căn cứ. Gợi ý duy
   nhất có thể điền trước để sửa; khi giao thoa/loại trừ thì không tự chọn.
   Có thể chọn **Chưa đủ căn cứ** và ghi lý do; task ngoài cấp xã chọn trạng
   thái riêng, không gán phòng nội bộ. Source actor và phòng xử lý là hai trường.
4. Tick **Đã rà nguồn, trường trống, đủ task trong đoạn và căn cứ phòng**,
   bấm **CHỐT TRƯỜNG + PHÒNG & TIẾP** (hoặc Ctrl+Enter). Một giao dịch lưu
   đồng thời trường, xác nhận vắng mặt và phòng/căn cứ. Lý do mẫu được điền
   sẵn để sửa; chọn chưa đủ căn cứ phải ghi rõ lý do riêng. Ctrl+S chỉ lưu
   trường tạm, không tự chốt phân phòng.
5. Task có thể thêm, loại, tách/gộp. **Ghép task qua các đoạn cùng văn bản**
   giữ ID cha ở trạng thái superseded, tạo ID con và mapping nguồn nhiều unit;
   bản con cần review lại. Không thay ID hoặc ghép unit trong gold E1/E2.
   Nếu rà task làm thay đổi cách suy nhãn unit, xuất `unit_label_differences.json`
   để truy vết; không tự sửa bản unit approved.

Ngày phân luồng mặc định của phiên này là **15/12/2026**, người dùng được
sửa/xác nhận theo từng task. Đây là thời điểm áp dụng cơ cấu đã được xác
nhận hiệu lực 01/12/2026, **khác ngày văn bản nguồn**. Ghi đúng việc nghiên
cứu phân luồng task theo cơ cấu ở thời điểm này; không gọi đó là phân công
đã diễn ra trong tháng 9–11 của văn bản nguồn.

### Xuất draft, khóa gold và độ phủ E5

- **Xuất nhãn/task draft** tạo bản còn pending để kiểm tra, không ghi đè.
- Khi mọi task đã rà trường/phòng và các đoạn đã chốt danh mục task, nút
  **Khóa gold E3/E4 khi đã rà xong** yêu cầu người duyệt nghiệm thu và tạo
  `exports/<mốc>_approved/tasks_gold.csv`, `task_unit_mapping.csv`,
  `review_state.json`, `units_config.json`, `approval_manifest.json` và
  snapshot lõi review. Không ghi đè `data/annotations/tasks_gold.csv` cũ.
- Gold E3/E4 không tự xác nhận đủ trang PDF. Rà từng văn bản (kể cả đoạn âm
  và nhiệm vụ thiếu trong OCR/text) rồi bấm **Đã rà đủ trang...**. Việc sửa
  task sẽ hủy xác nhận trường/phòng và độ phủ cũ; backup/audit vẫn giữ lịch sử.
- Phiên có lock một cửa sổ ghi, hash trước lưu, backup mỗi giao dịch và audit
  chỉ ID/thao tác/hash. Mở lại tiếp tục dữ liệu đã lưu. Lệnh `--check` chỉ
  xem tiến độ; `--prepare` tạo phiên mà không gán quyết định thật.

### Bộ chấm E3–E5 riêng

`scripts/evaluate_task_gold.py` nhận thư mục gold đã nghiệm thu, prediction
JSON từ lượt suy luận thật, manifest/log/hash của lượt đó và đường dẫn output
mới. Chưa có gold/prediction thì không tạo điểm. Oracle không được đưa vào E5.

- E3: `prediction_scope=E3_ORACLE_GOLD_TASK_ALIGNMENT`, ghép theo task ID
  gold; EM từng trường, EM bản ghi và micro-F1 ký tự span có định nghĩa rõ.
  Báo cả số trường gold có nội dung và EM trên phần không rỗng; missing
  prediction không được tính đúng nhờ trường gold trống. Task diễn đạt lại
  không có exact span được loại khỏi mẫu số span task_text, không giả span.
- E4: `prediction_scope=E4_ORACLE_GOLD_TASK_ROUTING`, Top-1/Top-2, macro-F1
  và coverage/abstention trên task gold cấp xã có phòng được người xác nhận;
  báo riêng task gold chưa đủ căn cứ, không đoán nhãn phòng cho chúng.
- E5: `prediction_scope=E5_RAW_DOCUMENTS_END_TO_END`, `input_kind=raw_documents`,
  `gold_used_for_prediction=false`, đủ document_ids đã chọn và đủ độ phủ PDF.
  CSV ghép cặp phải bao phủ mọi gold cấp xã và mọi prediction, gồm hàng
  gold-only (FN), pred-only (FP). Không tái dùng một prediction cho hai gold.
  Chấm P/R/F1 task và bản ghi đầy đủ có phòng; cặp đúng task nhưng sai trường
  không được tính bản ghi đúng. Các cặp có cả hai ID cần reviewer/lý do và
  0/1 cho task/actor/deadline/deliverable/unit. Kiểm tra cả văn bản âm.

Manifest prediction bắt buộc có `status=complete`, `synthetic=false`,
`method`, `prediction_scope`, `predictions_sha256`, `prediction_count`,
`source_hashes`, `log_path`, `log_sha256`; source/model/config và log phải
khớp hash. E3/E4 prediction gồm `task_id`, `document_id` và trường hoặc
`pred_unit`, `candidates` (danh sách mã), `abstain`. E5 dùng ID prediction
riêng cùng document_id và output trường/phòng từ pipeline thực tế.

Giao thức annotation có trợ giúp máy và con người xác nhận; không mô tả
như một vòng gán hoàn toàn độc lập không có gợi ý. Đây mới là công cụ chuẩn
bị/review và bộ chấm: chưa tự chạy hay công bố điểm E3–E5 từ 62 candidate.

## Kết quả E1/E2 trên holdout mới ngày 15/12/2026

Đã dùng nhãn unit approved để đánh giá checkpoint
`results/phobert_detection/20261208_150506_approved_train_dev_e16259/checkpoint/`:
TRAIN 287, DEV 36, epoch 3 được chọn từ DEV trước vòng gán holdout, 2 tầng
encoder cuối, max length 128, Underthesea 6.8.4, ngưỡng task và commune 0,5.
Runtime/checkpoint được giữ nguyên; suy luận cục bộ, không tải/gọi dịch vụ
ngoài, không huấn luyện hoặc chọn lại tham số theo tập vừa đo.

Luồng riêng `scripts/evaluate_refresh_holdout.py` đã kiểm tra gold approved,
hash gói, mapping, reservation, 24 văn bản/19 nhóm không giao tài liệu/
family/nhóm gần trùng/hash file gốc với các tập cũ. Không sửa luồng TEST cũ.
Kế hoạch được khóa trước prediction tại
`evidence/refresh_holdout_evaluation/selection_lock.json`. Lượt thật đã chạy:

```powershell
.\.venv\Scripts\python.exe scripts\evaluate_refresh_holdout.py check
.\.venv\Scripts\python.exe scripts\evaluate_refresh_holdout.py prepare
.\.venv\Scripts\python.exe scripts\evaluate_refresh_holdout.py run
```

Run: `results/refresh_holdout/20261215_020705_950f57a3/`, đã complete.
Không chạy lại prepare/run cho lượt này; check chỉ xác minh nguồn đã khóa.

| Đánh giá | n | TP | FP | FN | TN | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| E1 phát hiện đoạn có nhiệm vụ | 1.342 | 51 | 199 | 10 | 1.082 | 0,2040 | 0,8361 | 0,3280 |
| E2 oracle: phạm vi cấp xã trên nhiệm vụ gold | 61 | 34 | 27 | 0 | 0 | 0,5574 | 1,0000 | 0,7158 |
| Phát hiện đoạn nhiệm vụ cấp xã sau E1/E2 | 1.342 | 29 | 221 | 5 | 1.087 | 0,1160 | 0,8529 | 0,2042 |

E1 tìm được 51/61 nhiệm vụ nhưng báo nhầm 199 unit âm, nên precision chỉ
20,4%. E2 dự đoán mọi nhiệm vụ gold đều thuộc cấp xã, nhận nhầm cả 27 unit
ngoài phạm vi: specificity=0 và balanced accuracy=0,5. Không diễn giải F1
E2=0,7158 như bộ lọc tốt. Chỉ số sau hai bước vẫn ở cấp unit, không phải
trích xuất record, gợi ý/giao phòng hoặc đầu cuối E5 từ PDF.

Artifact trong run:

- `evaluation_plan.json`, `evaluation_source.py`, `runtime_source.py`: lựa
  chọn/cấu hình và snapshot mã; nguồn, trọng số và preprocessing khóa hash.
- `prediction_access_started.json`, `predictions.jsonl`: mốc bắt đầu và 1.342
  ID/gold/probability/prediction theo thứ tự nguồn, không có toàn văn.
- `metrics.json`, `metrics_for_paper.csv`, `errors.json`, `completion.json`:
  số đo, hợp 231 unit lỗi trong 20 văn bản, hash đầu ra và trạng thái complete.
- `evidence/refresh_holdout_evaluation/20261215_020705_950f57a3/verification.json`:
  tính lại độc lập metric từ prediction, kiểm tra ID/ngưỡng/hash và giữ nguyên
  12 file kết quả/cấu hình cũ; kèm `per_document_metrics.csv` để phân tích.

7 test mới bằng fixture và 4 test đánh giá TEST cũ qua trước lượt thật. Mọi
metric ở bảng trên lấy từ prediction thật, tách khỏi số đo fixture. Torch
2.15.0+cpu/Transformers 5.23.0/Underthesea 6.8.4 đã được ghi trong verification.

Gold có giao thức A/B độc lập rồi đối soát có trợ giúp máy và con người
nghiệm thu; báo cáo đúng quy trình này. Chưa xác nhận đầy đủ trang PDF,
task/field/routing chưa approved; kết quả không bao phủ lỗi OCR đầu cuối.
Holdout đã được sử dụng đánh giá; mọi cải tiến dựa trên lỗi này cần một tập
kiểm thử độc lập mới hoặc phải ghi là thăm dò. Không sửa các manifest lịch
sử hoặc số đo cũ để làm khớp với trạng thái mới.

## Nhãn cấp đoạn đã khóa theo xác nhận ngày 15/12/2026

Người dùng đã xác nhận dùng gói `20261211_083721_562941` để khóa nhãn cấp
đoạn. Trong thư mục gói đã có `accepted_unit_labels/units_approved.csv` và
`accepted_unit_labels/approval_manifest.json`: 1.342 unit của 24 văn bản,
1.281 nhãn 0/0, 27 nhãn 1/0 và 34 nhãn 1/1. Đã kiểm tra mọi hàng/ID/nguồn
so với candidate và hash gói, dùng META01 theo mã người duyệt đã có; không
ghi đè A/B hoặc bản draft. Phê duyệt được ghi rõ là UNIT_LABELS_ONLY.

Không cần duyệt lại gói hay bấm lại từng mục. Tiến độ GUI vẫn có thể là
11/42 vì nghiệm thu theo lô phát hành bản approved riêng, không giả thêm
31 thao tác thủ công vào state/audit. Từ đây, trạng thái nghiệm thu nhãn
unit phải đọc ở approval_manifest, không chỉ từ `adjudicate_holdout.py --check`.

Task/field/routing, 24 xác nhận độ phủ PDF và đánh giá mô hình không nằm
trong lần phê duyệt này. Quy trình phải được mô tả đúng là A/B độc lập,
đối soát có trợ giúp máy, sau đó người dùng nghiệm thu gói. Các hướng dẫn
chờ duyệt bên dưới mô tả giai đoạn trước và không yêu cầu xác nhận lần nữa.

## Duyệt gói tổng hợp thay vì bấm từng mục (11/12/2026)

Người dùng yêu cầu máy triển khai nốt vì đối soát từng mục mất thời gian.
Tại revision 19 đã có **11 quyết định META01**, giữ nguyên. Máy đã đọc nguồn
và ngữ cảnh để đề xuất **31 mục còn lại** trong gói riêng:

```text
holdout_adjudication_v1/review_packets/20261211_083721_562941/
```

Mở `review.html` để xem lý do, nguồn, nhóm quy tắc và liên kết CSV/JSON.
`review_summary.csv` gồm 11 quyết định đã lưu + 31 đề xuất. Gói chứa 1.342
unit và 62 task **candidate**, chưa phải số đo hay gold đã nghiệm thu. Có
10 gợi ý trường nguyên văn có span riêng, không tự ghi vào trường người đã
chốt. Bản trạng thái GUI và A/B không bị sửa; không cần chốt lại 11 mục.

18 đề xuất được đánh dấu lựa chọn quy tắc/ngữ cảnh, gồm câu bị chia đoạn,
phạm vi chủ đầu tư/hội/doanh nghiệp, trách nhiệm phối hợp, câu nguyên tắc
trách nhiệm và 6 đoạn thuật lại phân công/chức năng trong báo cáo PCCC.
Đề xuất cho nhóm PCCC là không coi việc thuật lại phân công đã ban hành là
giao nhiệm vụ mới; đây là lựa chọn cần người có thẩm quyền xác nhận, không
được trình bày như nhãn người đã chốt. Câu tổng kết kết quả ban hành quyết
định cũng được đề xuất âm với lý do riêng.

`scripts/prepare_holdout_review_packet.py` nhận đặc tả có hash revision,
kiểm tra đủ/đúng các mục còn chờ, giữ task ID, kiểm tra span, không giả reviewer
cho đề xuất máy, và xuất gói không ghi đè. Giao thức nay là **A/B độc lập rồi
đối soát có trợ giúp máy**; mọi công bố phải ghi đúng quy trình, không gọi
đề xuất này là vòng gán độc lập thứ ba hay prediction đánh giá mô hình.

Sau khi người dùng duyệt **gói cụ thể**, công cụ có chế độ
`--accept-unit-labels <thư mục gói> --reviewer-id <mã thật> --approval-rationale <lý do>`
để xuất `accepted_unit_labels/units_approved.csv` và manifest riêng. Chế độ
này chỉ nghiệm thu nhãn cấp unit, giữ A/B và candidate; không phê duyệt task,
trường, routing hoặc độ phủ PDF. Chặn file bị sửa, revision mới hoặc lần
nghiệm thu đã có. Không chạy chế độ này từ yêu cầu chung “triển khai nốt”
khi người dùng chưa biết và chưa xác nhận nội dung gói đề xuất.

Chưa đánh dấu thay người 24 xác nhận đủ trang PDF; chưa tính E1–E5 hay chạy
model trên holdout. Các công việc người đã làm và phép đo A/B trước đối soát
vẫn giữ nguyên. Không yêu cầu quay lại bấm 42 mục nếu gói đã được nghiệm thu
đúng phạm vi.

## Đối soát sau khi A/B hoàn tất (10/12/2026)

Đã kiểm tra B hoàn tất 1.342/1.342 unit, 48 task; A giữ nguyên 60 task.
Có 40 unit bất đồng nhãn (37 về nhiệm vụ, 3 về phạm vi) và 2 unit có cùng
nhãn nhưng khác bản ghi nhiệm vụ. Đây là 42 mục cần phân xử. A/B có 72 unit
dương ở ít nhất một bên; 30 unit ngoài hàng đợi 42 có task giống nhau nhưng
vẫn cần người rà các trường còn trống. Không phải gán lại toàn bộ 1.342 unit.

Mở màn hình riêng, dùng mã thật của người phân xử:

```powershell
.\.venv\Scripts\python.exe scripts\adjudicate_holdout.py --adjudicator-id ADJ02
```

Đầu vào là `human_workbench_v1/` cùng lô holdout. Phiên dẫn xuất mới nằm ở
`holdout_labels_v1/holdout_adjudication_v1/`; A/B, mapping và nguồn gốc giữ
nguyên. Không dùng tool adjudication TRAIN hoặc batch 01 cho holdout này.

1. Mặc định mở **Bất đồng bắt buộc**, xuyên các văn bản. Xem nguồn chữ/PDF
   và hai tab **Nhãn và nhiệm vụ A/B**. Bản sửa ban đầu điền sẵn theo A;
   đây chưa phải quyết định phân xử. Các đoạn đồng thuận được tái dùng draft.
2. Bấm **Nạp toàn bộ A/B để sửa** nếu cần; nút này chỉ nạp task, không chốt.
   Giữ ID task gốc khi chọn một bên. Có thể sửa, thêm, loại, tách/gộp task
   bằng các nút sẵn có; task con mới có ID và lineage riêng. Mapping unit
   được giữ cố định, không sửa ranh giới nguồn trong bước này.
3. Nhập lý do theo nguồn. Sau khi chỉnh trường, bấm **Lưu NV**. Rà chủ thể,
   thời hạn, sản phẩm và tick **Đã rà nguồn và các trường, kể cả trường để
   trống**, rồi **Xong đoạn & tiếp**. F5 chốt không nhiệm vụ; cần nạp bên âm
   hoặc loại task trước nếu bản sửa vẫn có task. Tool không tự xóa task.
4. Chuyển **Rà trường các đoạn dương** để hoàn tất phần còn lại trong 72 unit.
   Các mục đã chốt ở bước 3 được tính lại, không phải nhập lần nữa. Để trống
   nếu nguồn không nêu; không tự suy chủ thể/sản phẩm hoặc gán phòng nội bộ.
5. Chọn từng văn bản ở ô trên danh sách để xem toàn bộ unit và rà PDF. Nút
   **Đã rà đủ trang...** yêu cầu các unit đã hoàn tất, các đoạn dương đã rà
   trường và không còn QC nguồn. Xác nhận độ phủ là quyết định người, không
   tự kế thừa từ nhãn âm hoặc từ thao tác mở PDF.
6. **Xuất nhãn/task draft** tạo `units_adjudicated_draft.csv`,
   `tasks_adjudicated_draft.csv`, `unit_mapping.csv`, `adjudication_review.csv`
   và `export_manifest.json` trong `exports/`. Bảng review giữ trạng thái
   pending/tái dùng/đã chốt, reviewer, lý do và xác nhận trường trống. Manifest
   ghi số mục còn chờ và độ phủ; chỉ đủ mọi gate mới sẵn sàng nghiệm thu.
   Xuất draft chưa phê duyệt gold, không ghi `tasks_gold.csv` hay tính E1–E5.

Mỗi lần lưu có backup/audit; sửa task mở lại quyết định và độ phủ văn bản.
Snapshot A/B và nguồn được khóa bằng hash; nếu A/B đổi sau khi tạo phiên,
tool dừng để đối chiếu, không tự cập nhật hay ghi đè snapshot/quyết định.
Mở lại cùng lệnh sẽ tiếp tục phiên cũ. Kiểm tra không ghi dữ liệu:

Khi mới tạo, phiên đối soát có 1.300 nhãn đoạn tái dùng và 42 mục chờ chốt,
không có quyết định adjudication nào. Con số 1.300 chỉ thuộc bản dẫn xuất;
hai bản gốc A/B vẫn đều hoàn tất 1.342 unit. Số task điền sẵn trong bản sửa
không phải số task đã được adjudicator chốt.

```powershell
.\.venv\Scripts\python.exe scripts\adjudicate_holdout.py --check
```

`--prepare` chỉ tạo phiên riêng hoặc xác minh phiên đã có; không ghi quyết
định người. Giao diện dùng lại trình chọn span/PDF của workbench; không có
model, luật trích xuất, embedding hoặc API trên holdout. Phần gán A/B ban đầu
được mô tả bên dưới và không thay thế bước đối soát này.

Mở tại root dự án:

```powershell
.\.venv\Scripts\python.exe scripts\holdout_workbench.py --role A --reviewer-id META01
```

Tool mặc định đúng holdout `20261207_074912_493f94d5/holdout_labels_v1` và mở
sẵn tab **GÁN NHIỆM VỤ**. Có thể bắt đầu các task ngay, không cần làm xong
258 cờ QC hoặc gán lại một vòng 0/1 riêng trước đó. Không chạy detector,
extractor, embedding, API hoặc gợi ý máy trên holdout.

## Luồng gán nhiệm vụ

1. Chọn văn bản và đoạn nguồn ở bên trái. Đọc chữ nguồn/ngữ cảnh hoặc tab
   PDF gốc; bật **Toàn văn cùng tài liệu** khi cần.
2. Đoạn không có nhiệm vụ: bấm **F5: giữ đoạn / KHÔNG nhiệm vụ**. Đây là
   xác nhận của người về ranh giới và nhãn âm; tool lưu rồi chuyển tiếp.
3. Đoạn có nhiệm vụ: chọn chữ trong phần **NGUỒN NGUYÊN VĂN**, bấm
   **Chọn → Trích dẫn**, **Chọn → Nội dung**, **Chủ thể**, **Thời hạn** hoặc
   **Sản phẩm** để điền trường. Chọn phạm vi cấp xã 0/1 cho từng nhiệm vụ.
   Có thể dùng nút lấy chữ đoạn hiện tại rồi sửa, nhưng phải kiểm tra xem
   đoạn chứa một hay nhiều nhiệm vụ. Trường không được nêu thì để trống.
4. Bấm **Lưu NV** hoặc `Ctrl+S`; thêm nhiệm vụ khác nếu một đoạn có nhiều
   việc. Task có ID riêng, giữ vị trí bằng chứng và mọi phiên bản sửa.
5. **Xong đoạn & tiếp** xác nhận đã rà hết nhiệm vụ trong đoạn. Hai nhãn
   unit được suy ra từ các task do người vừa lưu: có task => task_present=1;
   có ít nhất một task cấp xã => commune_relevance=1. Không phải nhập lại.
6. Rà đủ PDF rồi xác nhận độ phủ theo từng tài liệu bằng nút ở cuối cột trái.
   Tool yêu cầu mọi đoạn đã chốt và không còn vấn đề nguồn/QC chưa xử lý.

`Thêm nhiệm vụ`, `Tách NV`, `Gộp NV chọn`, `Loại NV chọn` dùng cho cùng đoạn
nguồn. Tách/gộp giữ task cha ở trạng thái superseded và tạo ID con mới; các
trường nguồn phải được chốt lại. Loại task giữ tombstone và backup. Sửa task
sẽ mở lại trạng thái hoàn tất đoạn/tài liệu, không giữ xác nhận độ phủ cũ.
Nút **Mở lại nhãn đoạn để sửa** giữ các task, chỉ bỏ xác nhận hoàn tất hiện
hành của vai trò đó; nhãn và quyết định trước vẫn có trong backup/audit.

Nguồn trích dẫn phải thuộc đoạn đang gán. Căn cứ chủ thể/thời hạn/sản phẩm
có thể ở ngữ cảnh cùng văn bản. Trường có chữ phải khớp nguồn; cụm lặp cần
bôi chọn đúng vị trí, tool lưu offset thật thay vì đoán vị trí đầu tiên.
Nội dung nhiệm vụ có thể được người diễn đạt rõ lại, nhưng không được gắn
exact span giả. Ngày ISO cần thời hạn nguyên văn có năm rõ; thiếu căn cứ thì
để trống. Chưa có danh mục đơn vị xác nhận nên không gán `gold_unit` hoặc tự
suy phòng từ chủ thể được nêu.

## QC theo nhóm để giảm thao tác lặp

Tab QC gom 258 cờ hiện có thành 155 nhóm giống chữ. Giống chữ không chứng
minh giống ý nghĩa hoặc vai trò; danh sách liệt kê mọi vị trí và ngữ cảnh.

- Chọn những vị trí thực sự đã xem, tick **Đã xem nguồn/ngữ cảnh các vị trí
  đang chọn**. Có nút chọn cả nhóm, nhưng cần kiểm tra mọi ngữ cảnh đã chọn.
- **Giữ các mục chọn** chỉ chốt ranh giới, không tự gán nhãn nhiệm vụ.
- **Giữ + không có nhiệm vụ** là quyết định nhãn âm do người đang gán xác
  nhận cho đúng những vị trí chọn, chỉ lưu vào A hoặc B hiện hành. Không
  sao chép nhãn sang người còn lại. Hết nhóm sẽ chuyển nhóm chờ tiếp theo.
- Ghép với trước/sau chỉ cho hai unit liền nhau, cùng tài liệu, có preview
  và lý do. Tách đoạn giữ nguyên toàn bộ chữ/thứ tự; không cho mất chữ hoặc
  chồng lấn. Unit gốc vẫn còn, unit dẫn xuất có ID mới và mapping ranges.
- Nguồn/OCR chưa rõ: chọn **Cần kiểm tra nguồn**, tiếp tục phần khác. Không
  bỏ unit/đoạn ngắn hoặc tự xem nó là âm tính chỉ dựa vào cờ.

Nếu unit đã có task/nhãn người ở A hoặc B, tool chặn sửa ranh giới để tránh
làm mất căn cứ. Đánh dấu cần kiểm tra riêng để đối soát thay vì âm thầm đổi
mapping. Nhiều phần quan trọng có thể làm ngay trong tab nhiệm vụ trong khi
các ngoại lệ nguồn vẫn được giữ chờ.

## A/B và dữ liệu được lưu

Vai trò B mở bằng `--role B --reviewer-id B` với mã thực của người B. Giao
diện chỉ hiển thị nhãn/task của vai trò hiện hành, không hiển thị prediction
hoặc nhãn người kia; từ chối dùng trùng mã người gán giữa A/B. Cấu trúc nguồn
và QC ranh giới là chung. Chỉ một cửa sổ ghi được mở cùng lúc để bảo toàn
mapping. Không dùng file state chung để xem trước nhãn của người còn lại.

Phiên tại:

```text
data/annotations/research_refresh/20261207_074912_493f94d5/holdout_labels_v1/human_workbench_v1/
```

- `source_units.csv`, `source_segments.csv`, `source_documents.csv`: snapshot
  nguồn/ID/hash, không có nhãn mô hình.
- `manifest.json`: khóa nguồn, phạm vi, trạng thái khởi tạo và hash snapshot.
- `state.json`: QC/cấu trúc dẫn xuất, task và nhãn người A/B, trạng thái độ phủ.
- `backups/`, `audit.jsonl`: backup mỗi lần lưu, nhật ký ID/thao tác/hash, không
  chép toàn văn, lý do hoặc các giá trị trường vào audit.
- `exports/<mốc thời gian>_A/` hoặc `_B/`: nút **Xuất nhãn/task draft** tạo
  bản unit labels, task fields/evidence, mapping và manifest chỉ của vai trò
  hiện hành; không ghi đè lần xuất trước.

Tập CSV A/B cũ trong `holdout_labels_v1` được giữ nguyên làm mốc ban đầu.
Nhãn đã có sẵn trong các CSV đó được nhập theo vai trò khi tạo phiên, nhưng
phần task/độ phủ vẫn phải rà. Từ khi dùng workbench, theo dõi tiến độ bằng
lệnh dưới đây, không suy tiến độ phiên mới từ CSV cũ.

```powershell
.\.venv\Scripts\python.exe scripts\holdout_workbench.py --role A --check
```

Lệnh `--check` không tạo phiên nếu chưa có. Mở GUI lần đầu mới tạo thư mục
dẫn xuất. Mọi nguồn và bản gốc được đối chiếu hash; sửa file ngoài tool sẽ
chặn ghi thay vì ghi đè. State được đối chiếu audit trước khi mở lại. Các
file holdout gốc, TRAIN 287, metadata, gold/split và model hiện có không đổi.

## Phạm vi nghiên cứu

Task đã lưu bắt đầu cung cấp dữ liệu con người cho E3 ngay trong quá trình
duyệt nguồn; không cần gán nhiệm vụ lại sau vòng unit labels. Mọi task/export
vẫn là reviewed draft, chưa tự approved hoặc ghi `tasks_gold.csv`. Cần đối
soát A/B và nghiệm thu cuối; các quyết định đã lưu được tái dùng.

Chưa tạo nhãn routing E4 hoặc số đo E3/E4/E5. Mapping tách/gộp unit dùng
tọa độ `original_unit_text`; field evidence dùng offset `raw_segment_text`.
Không được coi hai hệ tọa độ này là span PDF giống nhau hoặc gọi export một
phần là gold đầy đủ toàn văn. Vấn đề OCR/thiếu text chưa khép lại vẫn chặn
xác nhận độ phủ tài liệu. Giao diện nghiệp vụ GovDoc được giữ độc lập.

Kiểm thử bằng fixture tổng hợp: gán task và span, batch QC/nhãn âm do người,
không lộ nhãn B/A trong giao diện, tách/gộp bảo toàn nguồn/cha, guard file và
backup/audit. Đã quan sát GUI PDF tổng hợp: bôi chọn nguồn → điền trường →
lưu task/chốt đoạn, QC nhóm và xuất cùng unit labels/tasks/mapping. Không
dùng automation gán nhãn dữ liệu thật.

Ngày 09/12/2026 người A đã báo hoàn tất: 1.342 unit và 60 task được kiểm tra
khớp source/audit; export `20261209_145037_557230_A` khớp state. Đã snapshot
riêng trước vòng B. Các trường chủ thể/thời hạn/sản phẩm A hiện đều trống;
đưa vào đối chiếu nguồn khi B và adjudication, không tự lấp trường bằng AI.
Checklist độ phủ 24 PDF chưa được xác nhận, nên chưa coi là gold đầy đủ E5.
Không cần nhập lại A hoặc chuyển nhãn A sang B.

Ngày bàn giao 09/12/2026: 14 test workbench mới, 7 test chuẩn bị holdout và
8 test workbench cũ đều qua. Đã mở phiên thật role A/mã META01: 1.342 unit,
258 cờ/155 nhóm QC, 0 task lúc tạo phiên; kiểm tra 20 file gốc liên quan
không đổi. Không gán task thật thay người dùng. Phiên mặc định mở tab nhiệm vụ.
