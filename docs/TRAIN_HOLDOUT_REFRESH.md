# Chuẩn bị TRAIN có ngữ cảnh và holdout mới

Ngày chuẩn bị: 07/12/2026. Đây là **lô đề xuất cần con người kiểm tra**, chưa
phải gold mở rộng hoặc holdout đã đủ điều kiện đánh giá. Không chạy thêm model,
không đổi nhãn/ID/split cũ và không đưa TEST đã sử dụng vào TRAIN.

Thư mục lô:

```text
data/annotations/research_refresh/20261207_074912_493f94d5/
```

**Đính chính sau đối chiếu biểu review:** Con số 353 thiếu metadata ở manifest
chính không có nghĩa người dùng chưa điền. Trong
`data/annotations/manifest_metadata_review.csv`, 371 văn bản đã có family,
nguồn/quyền dùng/mức truy cập/ẩn danh, 80 có ngày và 80 đã approved; manifest
chính hiện mới có 79 bộ metadata. Có 1 hàng approved chưa áp dụng. Trong 353
văn bản bổ sung, 292 đã có thông tin dùng chung, 135 có gợi ý ngày, 352 chưa có
ngày được chốt. Không yêu cầu nhập lại chính sách đã cung cấp.

Cả 24 ứng viên holdout đã có các trường dùng chung trong review và 13 có gợi
ý ngày. Đã tái dùng thông tin này ở `holdout_metadata_gui_recovered.csv`, giữ
nguyên file cũ, không tự điền ngày từ gợi ý hoặc approve/apply. Từ đây dùng bản
recovered để tiếp tục; provenance ở `metadata_recovery_manifest.json`.

## Những gì đã làm

| Phần | Số thực tế | Trạng thái |
|---|---:|---|
| Văn bản trong manifest | 432 | Kiểm tra nguồn trực tiếp |
| File nguồn đúng đường dẫn/hash | 371 | Khớp SHA-256 |
| File nguồn thiếu | 61 | Không chọn vào lô review/holdout |
| Metadata đầy đủ | 79 | Đều thuộc split cũ |
| Văn bản ngoài split cũ có metadata đầy đủ | 0 | Cần xác nhận nguồn/quyền dùng và các trường còn thiếu |
| TRAIN cũ có ngữ cảnh dẫn xuất | 167 unit | Giữ nguyên text và nhãn đã xác nhận |
| Unit mới dự kiến bổ sung TRAIN | 120 từ 44 văn bản TRAIN | Nhãn A/B trống |
| Holdout dự kiến | 24 văn bản/19 nhóm | Giữ riêng, metadata và nhóm chưa được duyệt |
| Cặp gần trùng mới phát hiện | 20 | Chỉ là ứng viên cần review |
| Nhóm ứng viên nối chéo split cũ | 0 | Theo thuật toán kiểm tra hiện tại |

167 unit cũ được xuất ngữ cảnh, không yêu cầu gán lại. Có 3 unit chỉ khác khoảng
trắng so với segment nguồn; giữ nguyên text/nhãn gold và ghi cờ
`whitespace_equivalent_gold_text_preserved`, không giả mạo exact span.

120 unit mới được lấy theo bốn tầng tín hiệu, mỗi tầng 30: nhắc cơ quan cấp
trên, hành động không nêu rõ chủ thể, nhắc cấp xã/hỗn hợp và không khớp từ khóa
giao việc. **Đây là heuristic lấy mẫu, không phải nhãn thật.** Tối đa 4 unit mới
mỗi văn bản, không trùng ID/member với gold/pilot cũ, chỉ chọn unit đủ điều kiện
phân đoạn hiện tại và có nguồn/metadata hợp lệ. Con số 120/24 và cách lấy mẫu là
thiết kế lô dự thảo cho lần này, không phải chính sách gán nhãn đã được phê duyệt.

## Kiểm tra gần trùng và giữ riêng holdout

Nhóm được suy ra từ family hiện có, SHA-256 file, nhóm split cũ, liên kết gần
trùng cũ và so sánh text chuẩn hóa mới. Thuật toán mới thay số bằng ký hiệu,
dùng shingle 5 từ; gắn cờ khi Jaccard >=0,75 hoặc containment >=0,95 với ít nhất
30 shingle chung, hoặc trùng toàn text chuẩn hóa đủ dài. So sánh không dùng nhãn.
Các nhóm này chưa thay `family_id` chính thức.

Loại khỏi holdout mọi nhóm chứa văn bản thuộc split/pilot cũ hoặc văn bản đã
được AI phân tích trong ứng dụng/phiên workbench trước. Chọn nguyên nhóm, không
chia một phần nhóm sang TRAIN. Metadata/nhãn holdout không được dùng để chọn
ngưỡng hay model. Hiện chỉ xuất danh sách metadata holdout, chưa xuất bộ nhãn
hay prediction cho các văn bản này.

Reservation tại:

```text
data/splits/research_refresh_holdout_reservation.json
```

Trạng thái là `CANDIDATES_RESERVED_PENDING_METADATA_NOT_FINAL_SPLIT`. Công cụ
chuẩn bị từ chối tự chọn lô khác khi reservation đã có. Loader TRAIN/DEV từ
chối document ID được giữ riêng. API phân tích AI của ứng dụng chặn file có
hash trong reservation; xem nguồn và xử lý thủ công vẫn hoạt động. Guard hash
không tự phát hiện mọi biến thể mới chưa được rà gần trùng; chưa thể gọi đây là
holdout độc lập hoàn chỉnh trước khi review nhóm/metadata.

## Việc người duyệt cần làm tiếp

### 1. Xác nhận metadata của 24 văn bản dự kiến holdout

Có tool riêng đơn giản cho lô này, xem [HOLDOUT_METADATA_TOOL.md](HOLDOUT_METADATA_TOOL.md):

```powershell
.\.venv\Scripts\python.exe scripts\review_holdout_metadata.py
```

Tool hiển thị PDF cạnh ô ngày và nút Chốt và tiếp. Cách mở GUI metadata tổng
quát bên dưới vẫn được giữ nếu cần; không mở hai tool để ghi cùng một biểu.

Biểu đang dùng cho GUI là `holdout_metadata_gui_recovered.csv`. Mở từ root:

```powershell
.\.venv\Scripts\python.exe scripts\review_manifest_metadata.py gui `
  --output data/annotations/research_refresh/20261207_074912_493f94d5/holdout_metadata_gui_recovered.csv
```

Đối chiếu bản gốc để điền ngày, nguồn/lưu trữ, căn cứ quyền sử dụng, mức truy
cập, ẩn danh, family và mã người duyệt. Các gợi ý ngày từ biểu metadata hiện có
chỉ được sao chép vào cột gợi ý, không tự dùng làm ngày đã xác nhận. Nhóm đề
xuất chỉ ở `family_suggestions`, không điền thay `family_id`.

`holdout_metadata_review.csv` là snapshot ban đầu, kèm trạng thái nguồn và cột
thiếu metadata. `near_duplicate_review.csv` chứa 20 cặp cần đối chiếu;
`document_partition_proposal.csv` ghi vai trò dự kiến của từng văn bản. Chưa
chạy apply vào manifest hoặc đóng băng holdout chính thức.

Ngày 08/12/2026, biểu recovered đã được người dùng chốt đủ 24/24 metadata.
Duyệt 20 cặp gần trùng bằng tool riêng:

```powershell
.\.venv\Scripts\python.exe scripts\review_near_duplicates.py
```

Xem [NEAR_DUPLICATE_REVIEW_TOOL.md](NEAR_DUPLICATE_REVIEW_TOOL.md). Tool lưu
quyết định vào `near_duplicate_decisions.csv`, giữ nguyên snapshot ban đầu,
metadata đã chốt và reservation. Cặp số 20 thiếu cả hai nguồn, nằm ngoài
holdout; có thể lưu cần xem lại và duyệt các cặp còn lại.

### 2. Duyệt lô TRAIN bổ sung bằng biểu A/B

Hai người dùng hai biểu độc lập, không xem nhãn của nhau hoặc file sampling
audit. Không cần gán lại 167 unit cũ.

```powershell
.\.venv\Scripts\python.exe scripts\annotate_units.py `
  --input data/annotations/research_refresh/20261207_074912_493f94d5/train_refresh_annotatorA.csv `
  --context data/annotations/research_refresh/20261207_074912_493f94d5/train_context_units.csv `
  --annotator-id A03
```

Người B dùng `train_refresh_annotatorB.csv` và mã thực của người B. GUI hỗ trợ
xem ngữ cảnh/toàn văn cùng tài liệu. Mã A03/B03 chỉ là ví dụ lệnh, không tự gán
danh tính người duyệt. GUI có backup/audit và chỉ lưu draft; chưa tạo gold mới.
Sau đó mới QC, xử lý bất đồng và người có quyền xác nhận lô được dùng huấn luyện.

### 3. QC và đối soát TRAIN bổ sung ngày 08/12/2026

Hai biểu làm việc đã đủ 120/120 nhãn, mã A là `META01`, mã B là `B`.
Đối chiếu unit/text/mapping với context và snapshot lấy mẫu đạt; tất cả thuộc
TRAIN cũ, không chứa tài liệu giữ riêng cho holdout. QC trước adjudication:

| Nhãn | n | Tỷ lệ thống nhất | Cohen's Kappa |
|---|---:|---:|---:|
| task_present | 120 | 0,8250 | 0,6285 |
| commune_relevance | 120 | 0,8417 | 0,4818 |

91 unit đồng thuận cả hai nhãn; 29 unit bất đồng cần người duyệt quyết định.
Đây là QC giữa hai biểu gán nhãn, không phải kết quả E1/E2 của mô hình.
Hàng đợi chỉ bao gồm bất đồng/ghi chú cần kiểm tra, không bắt gán lại 120 unit.

```powershell
.\.venv\Scripts\python.exe scripts\adjudicate_batch.py `
  --batch data/annotations/research_refresh/20261207_074912_493f94d5 `
  --adjudicator-id META01
```

Xem nhãn và ghi chú A/B, unit/ngữ cảnh ±3 hoặc bật **Toàn văn cùng tài liệu**.
Nhập lý do có căn cứ trước khi dùng `F5` = 0/0, `F6` = 1/0, `F7` = 1/1 để
lưu và tiếp. Có thể dùng nút Trước/Tiếp để quay lại. Mã người duyệt phải là
người thực sự đối soát; lệnh trên dùng mã người đã duyệt metadata/A trong phiên.

Kết quả nằm trong chính thư mục lô:

- `train_refresh_annotation_qc.csv`: số QC trước đối soát.
- `train_refresh_adjudication.csv`: 29 hàng chờ người duyệt; vẫn là draft.
- `train_refresh_adjudication.manifest.json`: hash nguồn A/B/context, snapshot
  TRAIN, split cũ, reservation và mã thực hiện.
- `train_refresh_adjudication.audit.jsonl`: nhật ký các lần quyết định, không
  chép toàn văn/lý do. Mỗi lần lưu có backup tại `evidence/adjudication_backups/`.

`--prepare` chỉ tạo QC/hàng đợi mới hoặc nạp lại, không ghi đè quyết định cũ.
`--check` kiểm tra tiến độ và không tạo đầu ra mới. Nguồn hoặc hàng đợi bị sửa
bên ngoài sẽ chặn lưu. Không sửa biểu A/B, gold, split hoặc tự phê duyệt nhãn
đồng thuận; vẫn cần nghiệm thu riêng sau khi đối soát xong.

### 4. Bản tổng hợp chờ nghiệm thu sau đối soát

Ngày 08/12/2026 đã kiểm tra 29/29 quyết định có nhãn, người duyệt, lý do và
thời gian hợp lệ, khớp 29 sự kiện audit của `META01`; sự kiện cuối khớp hash
file hiện hành. 44/44 nguồn của lô khớp SHA-256. A/B, context, snapshot,
gold/split cũ và reservation không đổi.

Đã tổng hợp 91 unit đồng thuận và 29 quyết định thành
`train_refresh_reviewed_candidate.csv` (120 unit/44 văn bản), kèm
`train_refresh_reviewed_candidate.manifest.json`. Phân bố sau đối soát:
76 nhãn 0/0, 15 nhãn 1/0, 29 nhãn 1/1. File giữ nguyên ID/text/mapping,
ghi nguồn nhãn và người gán/đối soát, trạng thái `reviewed_draft`;
manifest ghi `approved=false`, `training_permitted=false`.

Lệnh tái lập/kiểm tra bản đã xuất, không ghi đè khi nguồn hoặc output thay đổi:

```powershell
.\.venv\Scripts\python.exe scripts\adjudicate_batch.py `
  --batch data/annotations/research_refresh/20261207_074912_493f94d5 `
  --export-review
```

8 kiểm thử adjudication đã qua, gồm tổng hợp đúng quyết định người, giữ
nhãn đồng thuận, từ chối hàng đợi chưa xong, trạng thái chưa approved,
không ghi đè bản nghiệm thu và bảo toàn nguồn. Đây là bản cụ thể để người
dùng nghiệm thu trước khi đóng băng gold TRAIN mới. Sau khi được xác nhận,
có thể dùng lại 167 nhãn TRAIN cũ và bổ sung 120 nhãn này thành 287 unit;
chưa chạy huấn luyện hoặc mở nhãn holdout.

### 5. Đã khóa approved TRAIN v1 ngày 08/12/2026

Người dùng đã xác nhận rõ trong hội thoại: khóa 120 unit thành gold TRAIN,
ghép với 167 nhãn cũ thành 287 unit và approved toàn bộ phạm vi này.
Đã thực hiện bằng `scripts/freeze_refresh_train.py`, người xác nhận `META01`,
với căn cứ phê duyệt được ghi trong manifest. Không cần nghiệm thu lại lô này.

Thư mục đầu ra mới trong lô:

```text
approved_train_v1/
  train_refresh_units_approved.csv                 # 120 unit mới approved
  train_combined_units_approved.csv                # 167 cũ + 120 mới = 287 approved
  train_combined_mapping.csv                       # 287 member nguồn, ID không đổi
  train_combined_split.csv                         # 55 tài liệu, đều là TRAIN cũ
  train_combined_approved_with_context.jsonl        # 287 nhãn approved cùng ngữ cảnh
  approval_manifest.json                          # phê duyệt, hash và snapshot
```

120 nhãn mới: 0/0=76, 1/0=15, 1/1=29. Bộ ghép 287: 0/0=179, 1/0=34,
1/1=74. 167 hàng cũ giữ nguyên mọi giá trị cột gốc, nhãn và thông tin phê
duyệt cũ; các cột mới trong CSV ghép chỉ bổ sung schema. Bản nghiệm thu draft,
A/B và quyết định đối soát được bảo toàn để truy vết.

Snapshot tại:

```text
evidence/batch_freezes/train_refresh_20261207_074912_493f94d5_v1_20261208_145659_898666/
```

Có bản sao nhãn, ngữ cảnh, quyết định, mapping đã chọn và các khóa nguồn,
cùng mã thực hiện. Nguồn raw và các bảng corpus lớn được ghi hash; không
nhân bản toàn bộ raw/corpus trong snapshot. Manifest chỉ rõ nguồn nào đã sao
chép. Các bản gold/split cũ và reservation giữ nguyên; không tạo gold cho
holdout hoặc nhãn E3/E4/E5. `approved=true`, `training_permitted=true`,
`training_executed=false` trong manifest là trạng thái lô TRAIN này.

Kiểm tra lại mà không ghi file:

```powershell
.\.venv\Scripts\python.exe scripts\freeze_refresh_train.py --check
```

Đã chạy 25 kiểm thử liên quan (8 freeze, 8 adjudication, 9 refresh), đều qua.
Kiểm tra đầu ra thật: 120/120 nhãn mới, 287/287 nhãn ghép và ngữ cảnh có trạng
thái approved; mapping/nguồn/snapshot khớp hash, nguồn hiện hành không đổi.

### 6. Lệnh train PhoBERT bằng bộ 287 approved

Trainer đã có `--approved-train` để nạp bản ghép đã khóa, giữ nguyên 36 DEV
cũ; bỏ tùy chọn này vẫn dùng 167 TRAIN cũ để bảo toàn hành vi trước đây.
Loader kiểm tra phê duyệt, hash output/snapshot/nguồn, bảo toàn 167 unit cũ,
nhãn hợp lệ và ranh giới TRAIN/DEV/TEST/holdout. Tùy chọn `--check-data`
không nạp model, không tạo run hoặc huấn luyện.

Kiểm tra dữ liệu:

```powershell
.\.venv\Scripts\python.exe scripts\train_task_phobert.py `
  --approved-train data/annotations/research_refresh/20261207_074912_493f94d5/approved_train_v1 `
  --check-data
```

Đã chạy trên dữ liệu thật: TRAIN=287, DEV=36, không tạo dataset TEST.
Lệnh train với cấu hình 2 tầng cuối và classifier, 3 epoch CPU như đối chứng
trước đó; đây là cấu hình khởi đầu, không bảo đảm điểm sẽ tăng:

```powershell
.\.venv\Scripts\python.exe scripts\train_task_phobert.py `
  --approved-train data/annotations/research_refresh/20261207_074912_493f94d5/approved_train_v1 `
  --train-layers 2 --epochs 3 --batch-size 2 --threads 4
```

Độ dài tối đa 128, learning rate 2e-5, seed 42 và tiêu chí chọn checkpoint
theo DEV giữ mặc định hiện tại. Đầu vào là `unit_text` và hai nhãn; trainer
này chưa dùng context JSONL cho đặc trưng ngữ cảnh E2. Run mới có tiền tố
`approved_train_dev` trong `results/phobert_detection/`, kèm hash nguồn,
thống kê TRAIN/DEV, log, prediction DEV và checkpoint. Chỉ chạy lệnh train
khi người dùng chủ động thực hiện hoặc yêu cầu agent chạy; lượt bổ sung
loader mới kiểm tra dữ liệu, chưa huấn luyện, chưa tự đổi checkpoint ứng
dụng hoặc đánh giá TEST.

Kiểm chứng loader: 3 test mới cho bộ TRAIN approved và 10 test local AI liên
quan đều qua; kiểm tra dữ liệu thật đã xác nhận 287 TRAIN/36 DEV. Không chạy
vòng huấn luyện trong lượt bổ sung tham số này.

Các file `train_review_A.csv`/`train_review_B.csv` là snapshot nhãn trống ban
đầu. Hai file có chữ `annotator` là bản làm việc tương thích GUI, được sao chép
nguyên byte và ghi hash ở `annotation_gui_forms_manifest.json`. Chưa có nhãn
mới nào được tự điền. Context cho GUI chỉ có các tài liệu TRAIN liên quan, không
chứa holdout hoặc cột heuristic/nhãn cũ.

## Artifact và tái lập

### Bộ holdout đã chuẩn bị ngày 09/12/2026

**Luồng duyệt mới:** dùng [HOLDOUT_WORKBENCH.md](HOLDOUT_WORKBENCH.md) để
gán nhiệm vụ/source fields ngay cùng QC. Không cần hoàn tất các vòng QC và
unit 0/1 riêng trước khi nhập task. Các CSV bên dưới giữ làm mốc ban đầu;
phiên người dùng và export nằm ở `human_workbench_v1/`.

Đã chạy `scripts/prepare_holdout_labels.py --prepare` theo yêu cầu người dùng.
24 metadata đã approved được đồng bộ vào manifest chính và biểu review tổng;
408 hàng còn lại trong mỗi bảng giữ nguyên giá trị. Có backup trước/sau và
receipt xác nhận thay đổi chỉ ở metadata của holdout. Không áp dụng hàng
approved ngoài 24 văn bản này, không tự điền hoặc duyệt nhãn mới.

Thư mục làm việc:

```text
data/annotations/research_refresh/20261207_074912_493f94d5/holdout_labels_v1/
```

| File | Nội dung |
|---|---|
| `holdout_annotatorA.csv`, `holdout_annotatorB.csv` | Hai biểu cùng 1.342 unit, toàn bộ nhãn/người gán/ghi chú trống |
| `holdout_context_units.csv` | Ngữ cảnh của đúng 24 văn bản, không có nhãn/gợi ý máy |
| `holdout_unit_mapping.csv` | 1.342 mapping, phủ đúng 1.342 segment, giữ nguyên ID và text unit |
| `holdout_split.csv` | 24 văn bản/19 nhóm đã giữ riêng, family lấy từ metadata người duyệt |
| `holdout_segmentation_review.csv` | 258 unit đã có cờ cần kiểm tra phân đoạn từ proposal gốc |
| `holdout_document_review.csv` | Checklist rà trang nguồn và độ phủ unit theo từng tài liệu, chưa được đánh dấu hoàn tất |
| `metadata_sync_manifest.json` | Receipt trước/sau đồng bộ, hash nguồn approved và bản sao kiểm chứng |
| `preparation_manifest.json` | Số lượng, hash nguồn/đầu ra, phạm vi, file mutable/immutable và giới hạn |

Lấy toàn bộ unit có sẵn trong 24 văn bản, không lấy mẫu theo dự đoán hoặc
loại các đoạn ngắn/âm tính. 1.084 unit có trạng thái proposal identity;
258 unit cần rà phân đoạn. Cờ ngắn không đồng nghĩa lỗi: quốc hiệu, footer,
số trang có thể là mẫu âm hợp lệ. Chỉ tách/gộp sau quyết định người, giữ ID
gốc và mapping/lý do cho mọi đơn vị dẫn xuất. Chưa được khóa gold trước QC.

Đây là biểu nhãn unit-level `task_present`/`commune_relevance` cho E1/E2.
Chưa phải `tasks_gold` có span/trường hoặc `gold_unit` cho E3/E4/E5. Checklist
trang gốc còn trống; độ phủ 1.342 segment không chứng minh text đã bao phủ
mọi nhiệm vụ trong PDF. Cần đối chiếu bản nguồn, ghi lỗi OCR/phân đoạn và
bổ sung gold task-level khi triển khai E3/E4/E5.

Nguồn cần rà: chỉ xem văn bản/unit, không xem nhãn A/B của nhau hoặc dự đoán
model đang được đánh giá. Biểu A/B chỉ có cột source và nhãn trống; các cờ
QC nằm riêng, không được chuyển thành nhãn máy hoặc tự approved.

Mở biểu A sau khi thống nhất cách xử lý các unit cần QC:

```powershell
$holdoutDir = 'data/annotations/research_refresh/20261207_074912_493f94d5/holdout_labels_v1'
.\.venv\Scripts\python.exe scripts\annotate_units.py `
  --input "$holdoutDir/holdout_annotatorA.csv" `
  --context "$holdoutDir/holdout_context_units.csv" `
  --annotator-id META01
```

Người B dùng `holdout_annotatorB.csv` và mã riêng của mình. GUI có ngữ cảnh,
toàn văn cùng tài liệu và ghi chú; `F5/F6/F7` chỉ lưu nhãn draft. Nếu cần
ghép, OCR hoặc xem nguồn thêm, ghi chú rõ để không bị bỏ qua khi QC; không
coi một fragment là task hoàn chỉnh hoặc tự kéo chủ thể từ văn bản khác.

Kiểm tra tiến độ không ghi file:

```powershell
.\.venv\Scripts\python.exe scripts\prepare_holdout_labels.py --check
```

Lệnh không tham số chỉ lập kế hoạch trước khi có output, hoặc kiểm tra bộ
đã tạo. `--prepare` từ chối ghi đè bộ đang làm. A/B/checklist/QC là mutable;
context/mapping/split/receipt là immutable, có snapshot kiểm chứng.

Backup và nhật ký tại:

```text
evidence/holdout_preparation/20261209_091831_889930_75c246/
```

Nguồn A/B TRAIN, bộ 287 approved, các gold/split cũ, reservation và mọi
artifact của run `20261208_150506_approved_train_dev_e16259` không đổi. Chỉ
hash manifest chính đổi do metadata 24 tài liệu; receipt kiểm chứng toàn bộ
408 hàng khác giữ nguyên và mọi thay đổi khớp biểu approved đã snapshot.
Kiểm tra TRAIN báo 1 thay đổi nguồn lịch sử đã xác minh, 0 thay đổi không
được phép; loader vẫn nạp đúng 287 TRAIN/36 DEV. Trường hợp thay nhãn hoặc
metadata TRAIN/DEV/TEST, file identity/hash hay hàng ngoài holdout vẫn bị chặn.

Holdout liên quan 11 cặp gần trùng đã duyệt, không nối sang split/pilot/AI
exposure cũ. Cặp số 20 thiếu nguồn nằm ngoài holdout, giữ chờ nguồn. Không
chạy model hoặc prediction trên holdout. Chưa có gold holdout, chưa đánh giá.
41 kiểm thử liên quan đều qua (7 chuẩn bị holdout, 8 freeze TRAIN, 3 loader,
9 metadata review, 5 tool metadata holdout, 9 refresh). Cả hai biểu thật đã
qua kiểm tra 0/1.342, không thiếu context.

- `train_existing_with_context.jsonl`: 167 nhãn cũ + ngữ cảnh, giữ nguyên gold.
- `train_new_context.jsonl`, `train_unit_mapping.csv`: ngữ cảnh/mapping cho 120
  unit mới, chưa có nhãn xác nhận.
- `train_sampling_audit.csv`: chỉ dành audit chọn mẫu, không đưa cho người gán.
- `holdout_metadata_gui.csv`, `holdout_metadata_review.csv`: metadata cần duyệt.
- `document_partition_proposal.csv`, `near_duplicate_review.csv`,
  `group_conflict_review.csv`: đề xuất nhóm và ràng buộc chống rò rỉ.
- `preparation_manifest.json`, `review_handoff_manifest.json`, `summary.json`:
  source/output hashes, số đếm, trạng thái và giới hạn.
- Snapshot mã chuẩn bị/bàn giao tại
  `evidence/research_refresh/20261207_074912_493f94d5/`.

Lệnh đã chạy để tạo lô:

```powershell
.\.venv\Scripts\python.exe scripts\prepare_research_refresh.py
.\.venv\Scripts\python.exe scripts\check_research_refresh.py `
  --batch data/annotations/research_refresh/20261207_074912_493f94d5 --prepare-review
```

Không chạy lại để chọn lô đẹp hơn. Sau khi người dùng bắt đầu sửa biểu làm việc,
hash của biểu được sửa sẽ thay đổi có chủ đích; không ghi đè bằng snapshot cũ.
Lượt chuẩn bị này không train model hoặc mở holdout để đánh giá. CSV/data và
reservation đều nằm trong thư mục đã ignore, không đẩy dữ liệu lên Git/cloud.

## Giới hạn

Đây mới là chuẩn bị có kiểm soát. 120 unit bổ sung chưa trở thành nhãn huấn
luyện; 24 văn bản holdout chưa có metadata/group review/gold nên **chưa sẵn sàng
đánh giá**. Không tự tuyên bố thêm dữ liệu sẽ làm điểm tăng. Nhóm gần trùng có
thể có cả false positive và false negative; cần người hiểu văn bản xác nhận
trước khi nghiệm thu split mới. TRAIN mới vẫn lấy từ các văn bản TRAIN cũ, nên
chưa mở rộng miền sang 353 văn bản chưa có metadata. TEST cũ giữ nguyên trạng
thái đã đánh giá và không được gọi lại là holdout mới.
