# Tiến độ xác nhận đến 16/11/2026

> **BẢNG TRẠNG THÁI, KHÔNG PHẢI KẾT QUẢ THỰC NGHIỆM.** Mọi số liệu về dữ liệu người dùng phải kiểm chứng lại trên workspace của người dùng trước khi trích dẫn.

## PhoBERT và embedding cục bộ ngày 07/12/2026

Theo yêu cầu triển khai pipeline tối giản, đã fine-tune 2 tầng encoder cuối và
classifier PhoBERT-base trên 167 unit TRAIN, đánh giá 36 DEV, 3 epoch CPU. Chọn
epoch 2 theo DEV: E1 P/R/F1=1,0000/0,7500/0,8571 (n=36); E2 oracle
0,6250/1,0000/0,7692 (n=8, cả 8 đều dự đoán cấp xã). Không chạy TEST hoặc E3–E5.
Thời gian vòng train/dev khoảng 85,6 giây, RSS khoảng 1,3 GiB. Run và giới hạn
tại `docs/PHOBERT_UNIT_DEV.md`. Không sửa gold/split/ID/baseline đã khóa.

Đã nối model vào ứng dụng nghiệp vụ qua `ai_runtime.py`, bật bằng
`config/ai_runtime.json`; embedding MiniLM gợi ý phòng theo từng nhiệm vụ với
căn cứ/hiệu lực và abstention. Ngưỡng cosine vận hành chưa được đo E4.
Trích trường vẫn dùng luật có nguồn, chưa có checkpoint trích xuất quan hệ.
Model thật đã qua HTTP smoke với DB/tài liệu/đơn vị tổng hợp; không gửi dữ liệu
ra ngoài hoặc tự nhập dữ liệu nghiên cứu vào ứng dụng. Xem `docs/AI_PIPELINE.md`.

## Ứng dụng nghiệp vụ theo xác nhận người dùng ngày 04/12/2026

Người dùng làm rõ: cần hệ thống frontend/backend cho cán bộ thao tác nghiệp vụ,
không phải công cụ gán nhãn. Đã tách ứng dụng ở `apps/govdoc/`: React/Vite,
FastAPI/SQLite, DB riêng tại `data/operational/`. Không đọc corpus, gold hoặc
split. Các luồng đã có: tiếp nhận văn bản, lập công việc, chuyển phòng, giao
chuyên viên, xử lý, báo cáo hoàn thành, nghiệm thu, thu hồi/hủy và lịch sử.
Quản trị khai báo cơ cấu/nhân sự trong ứng dụng; không tự nạp cấu hình dự thảo.
Giao việc thủ công không phụ thuộc tiến độ nghiên cứu/huấn luyện. Máy chỉ hỗ trợ
đề xuất bằng luật cục bộ, chưa PhoBERT. Chạy localhost bằng
`scripts/govdoc_web.py`. Bản web review cũ được giữ ở `task_review_web.py`/`web/`,
không còn là entrypoint nghiệp vụ. 104 unittest đạt, frontend build đạt; chưa
visual QA bằng ảnh. Xem `docs/DOCUMENT_OPERATIONS.md`.

## Workbench nhiệm vụ local ngày 02/12/2026

Đã thêm `task_workbench.py` và lõi `task_workbench_core.py`: đề xuất nhiệm vụ từ
segment có nguồn/khoảng ký tự, review trường, thêm/tách/gộp/loại giữ lineage,
routing theo task, lựa chọn người duyệt và audit/backup/lock. Chỉ chọn tài liệu
train/dev; không thay gold E1/E2 hoặc chạy TEST. Extractor hiện dùng luật cục bộ,
chưa phải PhoBERT. Chưa có kết quả đánh giá E3–E5.

`config/units_DRAFT_REVIEW.json` mới có 4 phòng theo tài liệu đã cung cấp, chưa
đủ danh mục/hiệu lực; gợi ý ở chế độ preview và quyết định chỉ provisional,
không ghi final_unit. `config/units.json` giữ nguyên chưa xác nhận.
Phiên mẫu cuối ở `data/annotations/task_workbench/20261202_103319_d07becc6/`:
19 segment DEV, 5 đề xuất chưa duyệt. Xem `docs/TASK_WORKBENCH.md`.

## Gold v2 và đo lại DEV ngày 02/12/2026

Người dùng hoàn thành và xác nhận 8 review DEV: 5 keep, 3 change. Gold v2 có
240 unit, phân bố 155 `0/0`, 25 `1/0`, 60 `1/1`; giữ nguyên ID/text/mapping/split.
File: `data/annotations/gold_batch_01_units_approved_v2.csv`, manifest/snapshot
v2 riêng, không sửa v1. Dự đoán luật DEV đã đối chiếu bất biến với run v1.
Metric trên v2: E1 P/R/F1=0,3846/0,6250/0,4762 (n=36); E2 oracle
1,0000/0,6000/0,7500 (n=8). Chênh lệch do thay gold, không phải cải tiến mô hình.
82 unittest đạt. Xem `docs/BASELINE_UNIT_E1_E2_DEV_V2.md`. Chưa chạy TEST/PhoBERT.

## Baseline E1/E2 DEV ngày 02/12/2026

Đã nối gold annotation-unit với baseline luật qua `scripts/unit_detection.py`.
Split batch 01 khóa theo tài liệu/nhóm: train 167 unit/55 văn bản, dev 36/12,
test 37/12; 17 tài liệu pilot và nhóm liên quan chỉ thuộc train.
Đã chạy DEV: E1 P/R/F1 = 0,3846/0,5000/0,4348 (n=36); E2 oracle =
1,0000/0,3750/0,5455 (n=10). Chưa chạy TEST hoặc huấn luyện PhoBERT.
Xem `docs/BASELINE_UNIT_E1_E2_DEV.md` cho phạm vi, hạn chế và đường dẫn bằng chứng.
Phần này mới hơn các ghi chú trạng thái bên dưới.

Đã phân tích 15 unit lỗi dev, tương ứng 13 lỗi E1 và 5 lỗi E2 (3 unit giao nhau).
Tám unit được đánh dấu cần rà tiêu chí/gold, bao gồm khối nơi nhận/chữ ký,
tiêu đề chủ thể, câu kết, kiến nghị và trường hợp chủ thể chuyển sang mục khác.
Xem `docs/DEV_ERROR_ANALYSIS_BATCH01.md`. Chưa sửa gold/luật và chưa chạy TEST.

Đã chuẩn bị hàng đợi riêng 8 unit tại `data/annotations/batch01_dev_label_review.csv`;
mở `scripts/review_dev_units.py --reviewer-id ADJ02` qua Python `.venv` để rà.
Tool giữ quyết định và lý do riêng với manifest hash, backup, lock và audit;
không tự áp dụng vào gold hoặc tính lại metric. Ban đầu 8/8 hàng ở trạng thái pending.

## Batch 01 approved ngày 02/12/2026

Người dùng đã xác nhận dùng các quyết định đối soát làm nhãn cuối. Đã tạo
`data/annotations/gold_batch_01_units_approved.csv`: 240 unit từ 79 văn bản,
186 unit thống nhất A/B và 54 unit được đối soát. Phân bố nhãn: 153 `0/0`,
24 `1/0`, 63 `1/1`. A/B và file đối soát draft vẫn được giữ nguyên.

Snapshot nguồn, mapping, QC và hash approved tại
`evidence/batch_freezes/gold_batch_01_20261202_014626_422048/`.
Đây là gold cấp annotation unit cho E1/E2; chưa có split hay kết quả mô hình.
Cần rà family và tài liệu đã dùng trong pilot/phát triển trước khi khóa test.


## Cập nhật đối chiếu trực tiếp ngày 25/11/2026

- `documents_manifest.csv`: 432 văn bản với 432 `document_id` duy nhất.
- `candidate_segments.csv`: 55.586 segment với 55.586 `segment_id` duy nhất.
- Biểu review metadata đã sync đủ 432 hàng: giữ nguyên 79 hàng `approved`, thêm 353 hàng `needs_review`; backup và audit đã được tạo.
- 353 văn bản vẫn thiếu các trường metadata bắt buộc; chưa được coi là metadata-ready.
- Đối chiếu file nguồn theo đường dẫn và SHA-256: 371 tài liệu `ok`, 61 tài liệu thiếu file tại đường dẫn manifest; không có trường hợp file đúng đường dẫn nhưng sai hash.
- Danh sách khôi phục nguồn được xuất tại `results/quality/raw_source_status.csv`; không chứa nội dung văn bản.
- 26 file trong `data/raw/` là đường dẫn/bản tên khác có hash đã xuất hiện trong manifest; chúng không khôi phục được 61 nguồn đang thiếu.
- G0 đã refresh có backup: 55.583 unit proposals và mapping 55.586 hàng, phủ mỗi segment đúng một lần.
- Trạng thái G0: 80 `pilot_approved`, 38.191 `identity_proposed`, 17.312 `needs_segmentation_review`; 20.215 unit mới đủ điều kiện theo các gate hiện tại.
- Có 34 cặp family heuristic; 41 hàng metadata review đã được cập nhật cột gợi ý dẫn xuất, không đổi metadata/trạng thái do người duyệt nhập.
- Batch 01 vẫn có 240 unit từ khung 79 văn bản cũ; A/B chưa gán nhãn. `tasks_gold.csv` vẫn rỗng, chưa có split và `config/units.json` chưa được xác nhận.
- Chưa chạy huấn luyện, chưa có checkpoint/metric PhoBERT và chưa có kết quả E1–E5.
- Kiến trúc kế thừa GovDoc ở mức pattern/task-level được chốt tại `docs/ADR_GOVDOC_TASK_LEVEL.md`; không sao chép mã GovDoc và không dùng Qwen cho extraction/routing.

**Bước tiếp theo:** khôi phục/xác minh 61 file nguồn, review metadata 353 văn bản, xử lý family và các quality gate G0 trước khi lấy batch mới. Không dùng routing review khi chưa có `tasks_gold`, split và cấu hình đơn vị thật.

Trong khi chờ khôi phục 61 nguồn, có thể review 292 văn bản mới có nguồn `ok` bằng
`scripts/review_manifest_metadata.py gui --only-source-ready`; 61 hàng `missing`
vẫn được giữ nguyên và tự động bỏ qua trong chế độ này.

Người dùng đã xác nhận 292 PDF mới có cùng nguồn/chính sách sử dụng với 79 văn bản
đã duyệt. Có thể prefill nguồn lưu trữ, `family_id` tạm, quyền sử dụng, mức truy cập
và ẩn danh bằng `autofill --only-source-ready`; kết quả vẫn là `needs_review`, không
tự điền người duyệt và không tự approve.

Prefill đã chạy có backup: 292/292 hàng nguồn hợp lệ chưa duyệt đã có nguồn lưu
trữ, `family_id` tạm, quyền sử dụng, mức truy cập và ẩn danh; 61 hàng thiếu nguồn
và 79 hàng approved không thay đổi. `reviewer_id` chưa được tự điền.

OCR/text cục bộ đã tạo gợi ý ngày cho 292 PDF tại
`results/quality/source_ready_date_ocr.csv`: 125 `high`, 6 `medium`, 4
`filename_only`, 123 `ambiguous`, 34 `none`, không có lỗi xử lý. 135 ngày ứng viên
đã được nhập vào cột `date_suggestion` của biểu metadata; `doc_date` và
`review_status` không bị tự động thay đổi.

## Cập nhật đối chiếu trực tiếp ngày 19/11/2026

Phần cập nhật này mới hơn các con số bàn giao 17 văn bản/1.315 đoạn ở bên dưới:

- `documents_manifest.csv`: 79 văn bản.
- `candidate_segments.csv`: 27.973 block, 27.973 `segment_id` duy nhất, không có text trống.
- Manifest còn thiếu 62 `family_id`, 21 `doc_date`, 79 `source_url_or_archive` và 62 hàng ở các trường quyền truy cập/ẩn danh.
- Pilot v1: A/B hoàn thành 80/80; raw agreement 0,8875 và Kappa 0,6842 cho `task_present`; raw agreement 0,8750 và Kappa 0,6429 cho `commune_relevance`.
- Adjudication đã xử lý 16 trường hợp bắt buộc; một đơn vị được ghép từ bốn block có mapping.
- Pilot approved có 80 annotation units: `0/0` = 55, `1/0` = 1, `1/1` = 24.
- Bản khóa: `data/annotations/pilot_units_approved.csv` và `evidence/pilot_freezes/pilot_v1_20261119_074050_542202/`.
- Đây là pilot approved, chưa phải gold toàn corpus và chưa phải kết quả E1–E5.
- Hai bộ dữ liệu ngoài PAP_NER và OTA đã được pin/chuẩn hóa; PhoBERT PAP_NER có script huấn luyện nhưng chưa có full GPU run được xác nhận.
- Bước tiếp theo: hoàn thiện metadata/family, tạo annotation units ổn định toàn corpus rồi mới chọn lô mở rộng; xem `docs/GOLD_EXPANSION_PLAN.md`.
- G0 đã tạo 27.970 unit proposals và mapping phủ đủ 27.973 segment; 7.675 unit cần review phân đoạn, 20.215 identity proposal, 80 pilot approved.
- Có 3 cặp family gợi ý; chưa tự cập nhật `family_id`.
- `manifest_metadata_review.csv` đã hoàn tất 79/79 và áp dụng có backup; manifest không còn ô metadata bắt buộc trống, ID/filename/SHA-256 không đổi.
- G0 đã refresh: 79/79 tài liệu metadata-ready và 20.215 unit identity mới đủ điều kiện lấy mẫu; 7.675 unit vẫn cần review phân đoạn.
- Batch 01 đã tạo 240 unit từ đủ 79 tài liệu, không trùng pilot; A/B đang 0/240 và chưa có nhãn.
- `annotate_units.py` hỗ trợ ngữ cảnh ±3/toàn văn, F5/F6/F7, backup/lock/audit và không hiển thị heuristic.

## 1. Môi trường đã xác nhận

- Windows 11 + VS Code; người dùng làm việc tại `D:\2025\src\SF2026_Research_Kit`.
- Python 3.11 đã dùng để tạo `.venv`; lệnh `python scripts/workflow.py init` đã chạy thành công.
- Tesseract OCR đã được Windows nhận diện qua PATH; `tesseract --list-langs` trả về `eng`, `osd`, `vie`. Không cần Ubuntu/WSL/Docker.

## 2. Ingest đã chạy

Lệnh:

```powershell
.\.venv\Scripts\python.exe scripts\workflow.py ingest
```

Đầu ra người dùng đã báo:
- **17 file PDF**, **1.315 đoạn** được đọc.
- Một cảnh báo: file `5. Nhân lực phụ trách CNTTCĐS.pdf`, **trang 3** cần OCR/kiểm tra.
- Khi chạy `ingest` đầu tiên, terminal có cảnh báo `fitz API is deprecated`; không làm dừng xử lý.

Đối chiếu trên **bản `candidate_segments.csv` đã gửi trong cuộc trò chuyện**:
- 1.315 dòng; 17 `document_id`; 1.315 `segment_id` duy nhất.
- Trường hiện có: `document_id`, `segment_id`, `source_location`, `segment_text`.
- 365 đoạn có dưới 20 ký tự.
- 393 dòng thuộc nhóm `segment_text` lặp ít nhất một lần (nhiều thể thức/tiêu ngữ/số trang); không đồng nghĩa 393 lỗi hoặc văn bản trùng.
- Không có dòng nguồn `page:3` đối với `document_id` bắt đầu bằng `5_` trong **bản CSV đã cung cấp**. Chưa xác nhận trang đó trắng hay đã OCR lại; không kết luận rằng OCR thất bại nếu chưa mở PDF gốc.
- Một số bảng bị phân mảnh thành nhiều đoạn; đoạn ngắn không được xóa hàng loạt vì có thể chứa thời hạn/chủ thể.
- Dataset hiện tập trung chủ yếu vào văn bản của một phường, cần thận trọng khi khái quát hóa.

**Chưa có xác nhận người dùng đã chạy lại `ingest --ocr --force`**, chưa có bản CSV mới sau OCR. Không được chạy ghi đè tự động.

## 3. Mã nguồn hiện tại

- `scripts/workflow.py` có các lệnh: `init`, `ingest`, `prepare-annotations`, `validate`, `qc-labels`, `split`, `predict-detection`, `evaluate-detection`, `predict-routing`, `evaluate-routing`, `evaluate-extraction`, `evaluate-e5`, `audit`.
- Đã có baseline sơ bộ rule/embedding/hybrid; **không có** script huấn luyện PhoBERT/LLM.
- E3 hiện đánh giá Exact Match ở điều kiện `task_id` gold (oracle); **không** phải đo E5.
- E5 hiện là chỉ số theo mẫu số gold, **chưa tính FP dự đoán thừa** để công bố Precision/F1 cuối chuỗi.
- `config/units.json` cần bổ sung chức năng và căn cứ đúng của các phòng; ví dụ giả không dùng cho nghiên cứu.
- Các lệnh `ingest`, `prepare-annotations`, `split` có cơ chế hạn chế ghi đè; `--force` vẫn có nguy cơ mất dữ liệu hoặc đổi ID.

## 4. Chưa thực hiện/chưa có bằng chứng

- Chưa hoàn tất metadata của 17 văn bản trong `documents_manifest.csv` (cần kiểm tra file thật).
- Chưa có bộ nhãn `segments_gold`/`tasks_gold` được con người duyệt và xác nhận (theo thông tin cuộc trò chuyện).
- Chưa thực hiện kiểm tra thống nhất giữa hai người gán nhãn.
- Chưa có tập train/dev/test chính thức và chưa chốt phiên bản danh mục phòng, nhãn.
- Chưa có thí nghiệm E1–E5 dùng nhãn/dữ liệu thật được đánh giá đầy đủ.
- Chưa có kết quả khoa học để điền lại Bảng 3/Hình 3.
- Chưa hoàn tất ví dụ truy vết, hình vector, template hội thảo, literature matrix.

## 5. Công việc gần nhất

1. Audit workspace **chỉ đọc**: kiểm tra CSV, mã, `git status` (nếu có repo), tập file, hàng trống/trùng, trang OCR và tên cột.
2. Xác nhận trạng thái trang 3 của PDF số 5 từ file gốc; nếu là ảnh có nội dung, hướng dẫn OCR an toàn có bản sao lưu trước; KHÔNG tự chạy `--force`.
3. Hỗ trợ chỉnh/sinh **báo cáo chất lượng dataset ở chế độ không phá hủy**; chuẩn bị tập pilot 50–100 đoạn đa dạng có mẫu âm tính, vẫn giữ `segment_id` gốc.
4. Xây dựng/đối chiếu quy tắc gán nhãn với `docs/ANNOTATION_GUIDE.md`; quyết định khi nào đoạn được tách thành nhiều `task_id`.
5. Sau khi người dùng đồng ý: tạo biểu pilot, làm QC, rồi mở rộng gold. Chỉ khi gold đủ tốt mới triển khai mô hình/metric.
