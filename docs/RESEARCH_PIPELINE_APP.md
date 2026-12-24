# Thử pipeline nghiên cứu trong ứng dụng nghiệp vụ

Ngày 17/12/2026 (cập nhật 23/12/2026: detector group-CV, phân tích nền, duyệt
chuyển phòng/hủy hàng loạt, phân tích lại), nhánh `feat/research-pipeline-app`. Bản nghiên cứu trước khi
tích hợp đã commit/push tại `e018559` trên `main`. Đây là adapter hỗ trợ cán bộ
kiểm tra đề xuất, chưa phải hệ thống công vụ đã nghiệm thu.

## Mở bản thử riêng

Mở `Mo_App_Pipeline_Moi.cmd`, rồi vào `http://127.0.0.1:8766`.
Hoặc chạy PowerShell từ root:

```powershell
.\.venv\Scripts\python.exe scripts\govdoc_web.py --pipeline research --port 8766 --data-dir data\operational_research_trial
```

DB và tài liệu của bản thử ở `data/operational_research_trial/`, đã ignore
khỏi Git. Lần đầu tự tạo quản trị, khai báo phòng và nhân sự; không có seed
dữ liệu hoặc tài khoản mặc định. Lệnh cũ không có `--pipeline` vẫn dùng
runtime cũ. Để quay lại, dừng bản thử rồi chạy lệnh cũ.

Model cục bộ phải tồn tại theo `config/ai_research_runtime.json`. Adapter
không tải model qua mạng, gửi tài liệu lên API hoặc chạy huấn luyện.

## Detector đang dùng (cập nhật 23/12/2026)

**Cập nhật chiều 23/12/2026:** bản thử đã quay về detector cũ
`models/task_detector/20261207_011842_target_dev_3234e5` (ngưỡng 0,5/0,5). Lý do:
E5 lượt 2 với model group-CV (`results/e5_pipeline/20261223_groupcv_v2`) có recall
23,53% so với 48,24% ở lượt 1, F1 16,46% so với 19,76%. Việc bị lọc nhầm không
hiện lên giao diện nên cán bộ không biết để thêm, còn việc thừa có thể hủy hàng loạt.
Model group-CV ghi ở `alternative_checkpoint` (kèm `alternative_checkpoint_manifest_sha256`);
muốn dùng lại thì đặt `checkpoint` và `checkpoint_manifest_sha256` theo hai giá trị đó.

**Cập nhật 24/12/2026 – tốc độ:** `ResearchAI` gỡ mô hình khỏi RAM khi chuyển khâu, nên
mỗi văn bản phải nạp lại detector, bộ trích và encoder (kèm SHA-256 tệp trọng số).
`apps/govdoc/backend/fast_runtime.py` (`FastResearchAI`) giữ cả ba mô hình trong RAM và
nạp sẵn khi khởi động; bật bằng `keep_models_loaded` và `preload_models` trong
`config/ai_research_runtime.json`. `ai_runtime.py` và `research_runtime.py` không đổi
(bị khóa mã băm bởi E5/holdout). Đo bằng `scripts/benchmark_govdoc_ai.py` trên văn bản
tổng hợp (24/12/2026, i5-12450H, CPU): văn bản đầu tiên 41,4 s → 3,0 s, các văn bản sau
khoảng 8,5 s → 1,3–2,0 s, nạp sẵn mất 19 s khi khởi động. RAM của tiến trình khoảng
2,5 GB. Đầu ra của hai chế độ trùng khớp hoàn toàn. Khi máy thiếu RAM, đặt
`keep_models_loaded` = false để quay về `ResearchAI`.

**Cập nhật 24/12/2026 – OCR song song:** khi người tiếp nhận chọn OCR một PDF,
`FastResearchAI.read_document` OCR các trang cần OCR (dưới 30 ký tự gốc, cùng quy tắc với
`parse_pdf`) song song trước, sau đó để `e5_pipeline.parse_pdf` ghép block y như cũ. Kết
quả OCR được đưa vào qua `workflow.ocr_page`, hàm này chỉ bị thay tạm thời, có khóa, và
luôn được trả lại kể cả khi lỗi. Trang thiếu trong bộ đệm hoặc thuộc tài liệu khác thì
OCR tuần tự như cũ. Vì vậy `workflow.py` và `e5_pipeline.py` không đổi. Chỉ luồng chính
dựng ảnh trang (PyMuPDF không an toàn đa luồng); các luồng phụ chỉ gọi `tesseract.exe`.

Bộ nhớ:
- Toàn ứng dụng dùng chung một giới hạn `ocr_workers` (mặc định 4), kể cả khi nhiều
  người cùng tải văn bản.
- Mỗi luồng giữ tối đa 2 ảnh trang chờ xử lý.
- Số luồng thực dùng tự giảm để luôn chừa 1 GB RAM trống, tính 150 MB mỗi luồng. Số đo
  thật là khoảng 70 MB mỗi `tesseract.exe`; 4 tiến trình có đỉnh khoảng 271 MB.

Đo bằng `scripts/benchmark_govdoc_ai.py --mode ocr` trên PDF scan tổng hợp 12 trang
(24/12/2026, khi máy chỉ còn khoảng 1,2–1,6 GB RAM trống):
- Tuần tự: 14–15 s.
- 2 luồng: khoảng 9,3 s.
- 4 luồng: 7,1 s (2,1 lần), đo với `--ignore-ram-guard`.
- Khi bật bộ chặn RAM, app tự dùng 2 luồng: 8,7 s.

Chữ đọc ra ở mọi cấu hình trùng khớp hoàn toàn với OCR tuần tự. `/api/ai/status` có mục
`last_ocr` ghi lại số trang, số luồng thực dùng, RAM trống và thời gian. Đặt
`ocr_workers` = 1 để OCR tuần tự như cũ.

Đoạn dưới mô tả cấu hình group-CV khi được chọn.

`checkpoint` trỏ tới model group-CV
`results/phobert_detection_cv/20261222_155322_final_w4_e5_90ff69/checkpoint`
(scope `TARGET_UNIT_DETECTION_GROUPCV_NOT_E3_E4_E5`). Adapter đọc ngưỡng từ
manifest (`task` 0,5; `commune_conditional` 0,35, so sánh `>=` như lúc chọn và
chấm), kiểm hash artifact, kiểm `completion.json`, `test_used/holdout_used`
và hash `ai_manifest.json` ghim ở `checkpoint_manifest_sha256`. Model cũ ghi
ở `previous_checkpoint`; muốn quay lại thì đổi `checkpoint` về đường dẫn đó
(adapter tự chọn cách giải mã theo scope). `ai_runtime.py` không đổi vì đang
bị khóa hash bởi E5/holdout.

Trên 2 văn bản bản thử (chỉ đếm, không phải độ chính xác): model cũ nhận 28 và
7 đoạn là việc cấp xã; model group-CV nhận 9 và 5. Model cũ không lọc được việc
ngoài cấp xã (mọi đoạn là nhiệm vụ đều thành việc cấp xã).

## Luồng thao tác

1. Tiếp nhận PDF/DOCX/TXT; PDF scan cần chọn OCR. Bản thử giữ block PDF,
   trang/block và ký tự nguồn để chiếu span. Hồ sơ đã tiếp nhận từ runtime
   cũ giữ nguyên block cũ, không tự tái nhập hoặc đổi ID.
2. Giữ chọn **Tự nhận diện nhiệm vụ và gợi ý phòng xử lý**: văn bản được lưu
   ngay, phân tích chạy **nền** (một job mỗi văn bản, chạy tuần tự vì dùng
   chung RAM/CPU). Trang văn bản hiển thị thẻ tiến độ theo bước (nhận diện
   x/y đoạn → trích xuất → gợi ý phòng → lưu); có thể rời trang. Danh sách văn
   bản hiện nhãn "Đang phân tích". Lỗi thì báo rõ, cho thử lại hoặc giao thủ
   công. Với văn bản chưa phân tích, bấm **Nhận diện công việc**.
   Job nằm trong bộ nhớ: khởi động lại server khi đang chạy thì bấm lại.
   PhoBERT nhận diện/lọc cấp xã theo lô, sau đó
   structured_span_v2 trích chủ thể, thời hạn và sản phẩm. Nội dung nhiệm vụ
   vẫn là đoạn nguồn detector chọn, chưa có tách nhiệm vụ ngữ nghĩa hoàn
   chỉnh. Trường không trích được giữ trống.
3. Kiểm/sửa từng công việc. **Đề xuất ban đầu của máy → Xem đề xuất đã lưu**
   hiển thị nội dung trước sửa, nguồn và thời điểm. Analysis lưu binding task
   ID nghiệp vụ tới prediction, span, model/manifest hash, classifier, hash
   tài liệu và các pha xử lý. Không biến quyết định nghiệp vụ thành gold.
4. App tính gợi ý hybrid cho các công việc vừa nhận diện và điền trước phòng
   đủ điều kiện. Gợi ý lưu theo phiên bản công việc, danh mục và tham số.
   Thẻ công việc nháp hiện chip "Gợi ý: <phòng>" hoặc "Cần chọn phòng".
5. **Duyệt & chuyển phòng** (dải xanh phía trên danh sách việc) mở danh sách
   mọi việc chờ giao: mặc định chọn sẵn việc có đúng một phòng gợi ý. Cán bộ
   rà soát, bỏ chọn việc sai, bấm **Chuyển N việc đến phòng gợi ý**. Máy
   chủ kiểm từng dòng (đúng văn bản, còn nháp, đúng phiên bản, đúng gợi ý mới
   nhất, không abstain, phòng còn hiệu lực); sai một dòng thì không chuyển
   dòng nào. Lịch sử ghi `human_bulk_confirmation_of_suggestion` + mã lô.
   Không có chế độ tự chuyển không qua người: phòng gợi ý có thể sai (xem E4/E5).
   Việc cần chọn thủ công vẫn chuyển từng việc bằng **Chuyển phòng xử lý**.
   Nút **Tính gợi ý cho N việc chưa có** dùng cho việc chưa có gợi ý (ví dụ
   văn bản phân tích trước khi có routing).
6. Trong cùng hộp duyệt, **Hủy việc thừa** hủy các việc nháp đã chọn (bắt buộc
   lý do, xác nhận 2 bước). Không xóa bản ghi; lịch sử giữ đủ.
7. **Phân tích lại** (bắt buộc lý do) chạy lại pipeline bằng model hiện tại:
   chỉ thay việc nháp máy tạo mà chưa ai sửa/giao (version 1). Việc đã sửa,
   đã chuyển, tạo thủ công hoặc do người hủy được giữ, và không tạo lại việc
   trùng nguồn với chúng. Kết quả lưu ở bảng `reanalyses`; bản `analyses`
   gốc không bị ghi đè, "Đề xuất ban đầu của máy" vẫn tra được cho mọi việc.
8. Trưởng phòng phân công chuyên viên. Chuyên viên bắt đầu, báo hoàn thành;
   người có quyền nghiệm thu/trả bổ sung. Lịch sử và dashboard theo dõi tiếp.

Suy luận không giữ transaction ghi SQLite. Kiểm trùng kết quả lần nữa trước
khi ghi; task/analysis lưu cùng transaction. Model thiếu/hỏng/hash khác thì
báo lỗi, vẫn cho tạo công việc thủ công. Guard holdout vẫn có hiệu lực và
được kiểm trước khi xếp job. Lần đầu mở bằng bản mới, DB tự thêm bảng trống
`reanalyses` (`CREATE TABLE IF NOT EXISTS`); bảng cũ và dữ liệu không đổi.

## Ánh xạ phòng nghiệp vụ

Danh mục nghiên cứu `config/units.json` có căn cứ đã xác nhận, khác các hàng
phòng trong DB. `department_codes` ánh xạ `unit_id` nghiên cứu sang **mã
phòng** quản trị khai báo trong app. Mặc định mã hai bên trùng nhau:
`KT`, `NVTP`, `HTDTMT`, `VP`, `VHXH`.

Không suy phòng từ tên gần giống hoặc chủ thể trong văn bản. Nếu cơ quan
dùng mã khác, sửa ánh xạ tương ứng trong cấu hình adapter. Phòng nghiệp vụ
cần hoạt động, có căn cứ và hiệu lực hợp lệ tại ngày gợi ý. Thiếu phòng trong
ánh xạ thì adapter từ chối đề xuất duy nhất, hiển thị mã còn thiếu; vẫn giao
thủ công được. Giữ nguyên ngưỡng/alpha hiện có, không tune theo E5.

## Kiểm chứng và giới hạn

```powershell
.\.venv\Scripts\python.exe tests\test_app_bulk_and_jobs.py
.\.venv\Scripts\python.exe tests\test_research_app.py
.\.venv\Scripts\python.exe tests\test_document_operations.py
.\.venv\Scripts\python.exe scripts\smoke_research_app.py
npm.cmd --prefix apps/govdoc/frontend run build
```

Ngày 23/12/2026: 16 test mới (job nền, xác nhận/hủy hàng loạt, tính gợi ý
hàng loạt, phân tích lại, manifest/ngưỡng group-CV), 9 test adapter, 13 test
nghiệp vụ đạt; mọi file test trong `tests/` đạt. Smoke HTTP dùng detector
group-CV, extractor và embedding thật với tài liệu tổng hợp, DB tạm; đi qua
tiếp nhận → job nền (đủ các pha) → gợi ý → xác nhận hàng loạt → phân công →
xử lý → trả bổ sung → gửi lại → nghiệm thu. 94 hash nguồn và artifact của lượt
E5 đã khóa còn khớp. Báo cáo ở `evidence/research_app_smoke/`.

Giao diện đã được chụp và bấm thử bằng Edge headless trên server tạm với dữ
liệu demo tổng hợp (desktop 1440×900, mobile 390×844): đăng nhập, tổng quan,
danh sách văn bản (nhãn đang phân tích), chi tiết, thẻ tiến độ, hộp duyệt
chuyển phòng, hủy 2 bước, phân tích lại, lịch sử.

Đây là kiểm kết nối phần mềm, không là kết quả nghiên cứu mới. Chất lượng E5
và giới hạn reference vẫn như `E5_AUTOMATIC_RESULTS.md`; số holdout của
detector group-CV xem `results/refresh_holdout_v2/`. Không tạo log reviewer/gold
hoặc mở holdout để kiểm app.
