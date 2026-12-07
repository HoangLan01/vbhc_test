# ADR: Kế thừa GovDoc theo kiến trúc nhiệm vụ độc lập

- Trạng thái: đã có web/API cục bộ ngày 04/12/2026; chưa triển khai cơ quan
- Ngày: 26/11/2026
- Phạm vi: kiến trúc hệ thống hỗ trợ nghiên cứu SF2026

Ngày 04/12/2026 người dùng làm rõ cần ứng dụng nghiệp vụ, không phải web gán
nhãn. Entry `scripts/govdoc_web.py` hiện mở `apps/govdoc/`: frontend React/Vite,
backend FastAPI và DB SQLite độc lập `data/operational/`. Document/Task/Department/
User/Analysis/Event là thực thể vận hành; không dùng Session nghiên cứu hoặc
đọc CSV/split/gold. Đơn vị do quản trị khai báo; giao việc thủ công theo quyết
định người dùng, không chờ dataset hoặc mô hình. Các gate nghiên cứu bên dưới
vẫn áp dụng cho công bố. Xem `docs/DOCUMENT_OPERATIONS.md`.

Ngày 02/12/2026 đã có prototype workbench local theo task tại
`scripts/task_workbench_core.py` và `scripts/task_workbench.py`; chưa triển khai
hệ thống web/API sản xuất. Extraction dùng luật cục bộ trong khi chưa có
checkpoint PhoBERT, giữ interface để thay adapter sau. Cấu hình phòng hiện là
preview từ tài liệu dự thảo; không có quyết định phân luồng chính thức.

## 1. Bối cảnh

Một văn bản hành chính có thể chứa nhiều nhiệm vụ. Trích xuất chủ thể được nêu
trong văn bản không đồng nghĩa với quyết định phòng xử lý nội bộ. Mỗi nhiệm vụ
phải được trích xuất, phân luồng, xác nhận và audit độc lập.

GovDoc được dùng làm nguồn tham khảo kiến trúc cho intake, workflow, human review
và audit. Không sao chép mã nguồn GovDoc khi chưa có giấy phép hoặc sự cho phép
rõ ràng. Không dùng Qwen cho trích xuất hoặc phân luồng trong kiến trúc mục tiêu.

## 2. Quyết định

Hệ thống tự triển khai lại các pattern phù hợp của GovDoc, nhưng chuyển đơn vị xử
lý từ cấp văn bản sang cấp nhiệm vụ:

```text
Document
  ├─ RawArtifact / NormalizedArtifact / SourceSpan
  └─ DocumentTask (0..n)
       ├─ TaskField / TaskEntity
       ├─ TaskRoutingSuggestion (0..n)
       ├─ TaskRoutingDecision (0..1 quyết định hiện hành)
       └─ TaskAuditEvent (append-only)
```

### `DocumentTask`

Giữ `task_id`, `document_id`, nội dung nhiệm vụ, vị trí nguồn, trạng thái review và
liên kết tới các `segment_id`/annotation unit gốc. Thao tác tách/gộp không xóa
prediction hoặc mapping trước đó.

### `TaskField` / `TaskEntity`

Lưu riêng `source_actor`, `actor_role`, thời hạn, sản phẩm và các span bằng chứng.
Mỗi trường có model/config version, confidence và trạng thái cần kiểm tra.

### `TaskRoutingSuggestion`

Chứa danh sách ứng viên, điểm, phương pháp, phiên bản cấu hình đơn vị, căn cứ,
ngưỡng và quyết định abstain. Suggestion không được tự ghi `gold_unit`.

### `TaskRoutingDecision`

Chứa đơn vị cuối cùng, hành động `accept`, `reroute`, `abstain`, `needs_review`
hoặc `out_of_scope`, người duyệt, căn cứ và thời gian. Mọi lần thay đổi được lưu
trong audit, không ghi đè prediction ban đầu.

## 3. Adapter và ranh giới mô hình

- Extraction/OCR: PyMuPDF, python-docx và Tesseract cục bộ; giữ raw hash và span.
- PhoBERT extraction adapter: phát hiện nhiệm vụ và trích xuất trường; có thể thay
  checkpoint mà không đổi workflow.
- Routing strategy: luật, embedding, hybrid hoặc thuật toán nghiên cứu mới cùng
  một hợp đồng đầu ra; chạy riêng trên từng nhiệm vụ.
- Human review: bắt buộc trước khi tạo quyết định phân luồng cuối hoặc gold.
- RAG/tóm tắt: mô-đun tùy chọn về sau, không thuộc lõi E1–E5 hiện tại.

## 4. Những phần không kế thừa trực tiếp

- `assigned_department_id` duy nhất ở mức văn bản.
- Một `RoutingDecision` chung cho toàn văn bản.
- Qwen provider cho extraction/routing.
- Role switching dạng demo như cơ chế xác thực sản xuất.
- Fallback retrieval im lặng, không có log lỗi và provenance chunk.

## 5. Quan hệ với pipeline nghiên cứu

- `candidate_segments.csv` và annotation-unit mapping là provenance đầu vào.
- `tasks_gold.csv` chỉ nhận nhiệm vụ đã được con người xác nhận.
- E3 với `task_id` gold là oracle extraction, không phải E5.
- E4 chạy routing trên nhiệm vụ gold; E5 mới đo toàn chuỗi từ tài liệu thực.
- External PAP_NER/OTA chỉ dùng transfer; không cung cấp `gold_unit` nội bộ.

## 6. Quality gates cho nghiên cứu và mô hình

Các gate này áp dụng khi sử dụng dữ liệu/mô hình để đánh giá/công bố; không
chặn việc xây ứng dụng nghiệp vụ hoặc giao việc thủ công theo cơ cấu được quản
trị và người dùng khai báo/xác nhận.

1. File nguồn phải tồn tại và khớp SHA-256 hoặc được đánh dấu loại khỏi gold.
2. Metadata, quyền sử dụng và `family_id` phải được xác nhận.
3. Annotation units và mapping phải ổn định.
4. Có target gold được con người xác nhận và split theo document/family.
5. Có cấu hình đơn vị thật với chức năng, căn cứ và thời gian hiệu lực.
6. Chỉ triển khai/copy mã GovDoc sau khi quyền sử dụng mã được xác minh; nếu không,
   chỉ tái triển khai pattern bằng mã của dự án.

## 7. Hệ quả

Thiết kế phức tạp hơn routing cấp văn bản nhưng đáp ứng đúng bài toán nghiên cứu,
cho phép một văn bản có nhiều nhiệm vụ/đơn vị, giữ truy vết và tách prediction khỏi
quyết định của con người. Chưa có nội dung nào trong ADR này là kết quả thực nghiệm.
