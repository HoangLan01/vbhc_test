# Hướng dẫn triển khai đề án tốt nghiệp

## 1. Mục đích của tài liệu

Tài liệu này chuyển nội dung của đề cương **Nghiên cứu phương pháp trích xuất và phân luồng nhiệm vụ từ văn bản hành chính tiếng Việt** thành kế hoạch nghiên cứu, triển khai kỹ thuật và viết đề án có thể thực hiện được trong workspace hiện tại.

Nguồn định hướng chính là `paper/(s1)B25CHKH034_Nguyễn Hoàng Lân.docx` và mã nguồn, dữ liệu, log thực tế trong repo. Tài liệu này không dựa trên bài hội thảo khoa học hoặc kết quả chưa được kiểm chứng.

Kết luận định hướng:

- Giữ nguyên tên và bài toán trong đề cương.
- Xác định **dữ liệu miền chuyên biệt và mô hình hóa chuỗi xử lý nhiệm vụ** là đóng góp chính.
- Dùng PhoBERT làm phương pháp học máy chính cho nhận diện và trích xuất.
- Dùng luật/từ khóa và embedding/hybrid làm các phương pháp chính để so sánh trong phân luồng.
- Không bắt buộc xây dựng một hệ thống phần mềm hoàn chỉnh từ đầu; pipeline và web app chỉ phục vụ kiểm chứng khả năng ứng dụng.
- Có thể bỏ cách gọi E1–E5. Nên trình bày thành hai nhóm thực nghiệm chính và một đánh giá đầu-cuối nhỏ.

## 2. Bài toán nghiên cứu cần giữ ổn định

### 2.1. Đầu vào

- Công văn, kế hoạch, thông báo kết luận và văn bản chỉ đạo, điều hành bằng tiếng Việt.
- Định dạng DOCX, PDF có lớp text, PDF scan hoặc ảnh.
- Văn bản có thể do cơ quan trung ương, cấp tỉnh hoặc cơ quan chuyên môn ban hành, miễn có nội dung giao nhiệm vụ liên quan đến UBND xã/phường.

### 2.2. Đầu ra

Với mỗi văn bản, hệ thống cần tạo được danh sách các nhiệm vụ độc lập. Mỗi nhiệm vụ có thể gồm:

- nội dung nhiệm vụ;
- chủ thể/cơ quan được nêu trong văn bản;
- vai trò chủ trì, phối hợp hoặc chưa rõ;
- thời hạn;
- sản phẩm hoặc yêu cầu báo cáo;
- vị trí nguồn và trích đoạn nguồn;
- mức độ liên quan đến UBND xã/phường;
- phòng hoặc đơn vị nội bộ được gợi ý xử lý;
- điểm tin cậy, phương pháp/model và trạng thái cần người kiểm tra.

### 2.3. Phân biệt hai khái niệm cốt lõi

Không được đồng nhất:

1. **Chủ thể được nêu trong văn bản**: cơ quan, đơn vị hoặc đối tượng xuất hiện trực tiếp trong nội dung nguồn.
2. **Đơn vị xử lý nội bộ được gợi ý**: phòng/đơn vị do hệ thống đề xuất dựa trên nội dung nhiệm vụ, chức năng, thẩm quyền và thời điểm hiệu lực.

Đây là ranh giới quan trọng nhất để bảo đảm đề tài không biến trích xuất thông tin thành suy đoán phân công nội bộ.

## 3. Câu hỏi nghiên cứu đề xuất

Các câu hỏi dưới đây diễn đạt lại mục tiêu của đề cương theo dạng có thể đánh giá:

### RQ1

Các phương pháp dựa trên luật và PhoBERT nhận diện nhiệm vụ liên quan đến UBND xã/phường trong văn bản hành chính tiếng Việt chính xác đến mức nào?

### RQ2

PhoBERT và các phương pháp trích xuất có thể tạo bản ghi nhiệm vụ gồm nội dung, chủ thể, vai trò, thời hạn, sản phẩm và nguồn với độ chính xác như thế nào?

### RQ3

Luật/từ khóa và embedding/hybrid có thể gợi ý phòng hoặc đơn vị xử lý nội bộ chính xác đến mức nào khi đầu vào là nhiệm vụ đã được xác nhận?

### RQ4

Khi nối các bước từ tài liệu đầu vào đến nhiệm vụ và đơn vị xử lý, lỗi phân đoạn/OCR/trích xuất ảnh hưởng như thế nào đến kết quả cuối, và cơ chế người dùng xác nhận giúp kiểm soát các lỗi đó ra sao?

Nếu cần rút gọn để tiết kiệm thời gian, RQ1–RQ2 có thể trình bày chung trong nhóm thực nghiệm nhận diện và trích xuất; RQ4 có thể thực hiện dưới dạng case study trên một tập tài liệu kiểm thử nhỏ.

## 4. Đóng góp nên tuyên bố

Chỉ tuyên bố các đóng góp có bằng chứng thực tế.

### 4.1. Đóng góp dữ liệu

- Bộ dữ liệu văn bản hành chính tiếng Việt có nguồn, quyền sử dụng, định dạng và metadata.
- Annotation units có mapping về `document_id`, `segment_id`, trang/block và text nguồn.
- Hướng dẫn gán nhãn cho nhiệm vụ, phạm vi cấp xã và bản ghi nhiệm vụ.
- Quy trình A/B, QC, adjudication, versioning và provenance.
- Tập task gold có liên kết nội dung nhiệm vụ, chủ thể, thời hạn, sản phẩm và nguồn.
- Tập routing gold có căn cứ chức năng và người xác nhận.

### 4.2. Đóng góp mô hình hóa

- Phát biểu bài toán thành chuỗi: nhận diện nhiệm vụ → xác định phạm vi cấp xã → trích xuất bản ghi → gợi ý đơn vị xử lý → người dùng xác nhận.
- Tách rõ thông tin được trích từ văn bản với quyết định phân luồng nội bộ.
- Tách prediction ban đầu, quyết định con người và lịch sử audit.

### 4.3. Đóng góp thực nghiệm

- So sánh baseline luật với PhoBERT cho nhận diện/trích xuất.
- So sánh luật/từ khóa với embedding/hybrid cho phân luồng.
- Phân tích lỗi theo loại văn bản, phân đoạn, OCR và trường thông tin.
- Minh họa đầu-cuối có truy vết và xác nhận của người dùng.

### 4.4. Không nên tuyên bố

- Không tuyên bố xây dựng mô hình nền tảng mới.
- Không tuyên bố thay thế quyết định của người có thẩm quyền.
- Không gọi gợi ý máy là gold.
- Không dùng metric PAP_NER/OTA làm kết quả cho corpus mục tiêu.
- Không gọi đánh giá dùng `task_id` gold là đầu-cuối.
- Không báo kết quả khi chưa có prediction, ground truth, config và log tương ứng.

## 5. Trạng thái thực tế của repo ngày 20/11/2026

| Thành phần | Trạng thái đã xác nhận | Ý nghĩa |
|---|---:|---|
| Văn bản trong manifest | 79 | Chưa đạt mức dự kiến 300–500 trong đề cương |
| Metadata đầy đủ | 79/79 | Đủ điều kiện quản lý nguồn và chia family |
| Candidate segments | 27.973 | Là block trích xuất, không mặc định là đơn vị ngôn ngữ |
| Annotation-unit proposals | 27.970 | Mapping phủ đủ segment |
| Unit cần review phân đoạn | 7.675 | Không được tự động coi là dữ liệu train |
| Pilot approved | 80 | `0/0` = 55, `1/0` = 1, `1/1` = 24 |
| Batch mở rộng 01 | 240 | A/B đang 0/240, chưa phải gold |
| `segments_gold.csv` | 0 hàng | Chưa có gold chính thức toàn corpus |
| `tasks_gold.csv` | 0 hàng | Chưa có dữ liệu task-level cho trích xuất |
| `split_manifest.csv` | Chưa có | Chưa được chạy test chính thức |
| `config/units.json` | Chưa xác nhận, 0 đơn vị | Chưa thể đánh giá routing thật |
| PAP_NER/OTA | Đã tải và chuẩn hóa | Chỉ là external transfer/benchmark |
| PhoBERT checkpoint | Chưa có | Chưa được báo đã fine-tune |
| Web app | Chưa triển khai | Mới chốt yêu cầu nghiệp vụ và quyền truy cập |

Commit mã nguồn hiện hành: `24fb5ea`.

## 6. Khoảng cách giữa đề cương và trạng thái hiện tại

### 6.1. Quy mô văn bản

Đề cương dự kiến 300–500 văn bản giai đoạn 2024–2026. Repo hiện có 79 văn bản. Cần chọn một trong hai hướng và ghi lại quyết định:

- tiếp tục thu thập để tiến gần quy mô dự kiến; hoặc
- xin người hướng dẫn chấp thuận điều chỉnh quy mô, tập trung vào chất lượng annotation, task records và đánh giá có truy vết.

Không được viết 79 văn bản như thể đã đạt kế hoạch 300–500.

### 6.2. Gold task-level

Pilot hiện mới tạo nhãn nhiệm vụ/phạm vi cấp xã. Đề cương yêu cầu thêm nội dung nhiệm vụ, chủ thể, vai trò, thời hạn, sản phẩm và nguồn. Vì vậy cần xây dựng `tasks_gold.csv` trước khi có thể đánh giá trích xuất.

### 6.3. Gold routing

Chưa có danh mục phòng/đơn vị và căn cứ chức năng. Cần nhận từ đơn vị khảo sát:

- `unit_id`, tên đơn vị;
- mô tả chức năng/nhiệm vụ;
- từ khóa chỉ dùng như baseline;
- văn bản căn cứ;
- `valid_from`, `valid_to`;
- người có thẩm quyền xác nhận routing.

### 6.4. Mô hình và thực nghiệm

Chưa có model run, checkpoint, split hoặc prediction. Không nên dành thêm thời gian mở rộng tooling trước khi tạo gold và bắt đầu thực nghiệm.

### 6.5. LLM trong đề cương

Đề cương nêu LLM/Qwen như một ứng viên so sánh, không phải phương pháp mặc định. Hướng tối giản:

- PhoBERT là phương pháp chính;
- LLM chỉ là baseline tùy chọn trên dữ liệu được phép sử dụng;
- nếu bỏ LLM vì thời gian/tài nguyên/bảo mật, cần ghi rõ thay đổi và thống nhất với người hướng dẫn.

## 7. Thiết kế dữ liệu cần hoàn thiện

### 7.1. Cấp văn bản

Các trường tối thiểu:

- `document_id`, filename, SHA-256;
- `family_id`, ngày, loại văn bản;
- nguồn/lưu trữ và căn cứ quyền sử dụng;
- mức truy cập và trạng thái ẩn danh;
- trạng thái OCR và cảnh báo chất lượng.

### 7.2. Cấp annotation unit

- `annotation_unit_id`;
- `document_id`;
- `member_segment_ids`;
- `source_locations`;
- `unit_text`;
- `task_present`;
- `commune_relevance`;
- người gán, trạng thái, ghi chú và provenance.

Ba tổ hợp nhãn hợp lệ:

- `0/0`: không có nhiệm vụ;
- `1/0`: có nhiệm vụ nhưng không thuộc trách nhiệm cấp xã;
- `1/1`: có nhiệm vụ và thuộc trách nhiệm cấp xã.

### 7.3. Cấp nhiệm vụ

Mỗi hàng `tasks_gold.csv` là một nhiệm vụ có thể theo dõi riêng:

- `task_id` duy nhất;
- `document_id`, `annotation_unit_id` hoặc mapping span;
- `source_location`, `source_text`;
- `task_text`;
- `source_actor`, `actor_role`;
- `deadline_raw`, `deadline_iso`, `deadline_type`;
- `deliverable`;
- `commune_relevance`;
- `gold_unit`, `routing_as_of`, `evidence_unit`;
- người xác nhận và trạng thái.

Không tự tạo task text hoặc routing khi văn bản/căn cứ không đủ.

### 7.4. Cấp routing

Tách thành ba lớp:

1. `TaskRoutingSuggestion`: các ứng viên, điểm, phương pháp/model, version, căn cứ và abstention.
2. `TaskRoutingDecision`: đơn vị cuối, người duyệt, lý do và thời điểm.
3. `AuditEvent`: prediction ban đầu và mọi thay đổi sau đó.

## 8. Chiến lược gold tiết kiệm thời gian

Không cần hai người gán toàn bộ mọi mẫu.

### 8.1. Pilot đã hoàn thành

- 80 unit hai người gán độc lập.
- Kappa `task_present` = 0,6842.
- Kappa `commune_relevance` = 0,6429.
- Đã adjudicate và khóa phiên bản.

### 8.2. Batch mở rộng 01

Đề xuất chia 240 unit thành:

- 80 unit blind overlap: A/B cùng gán độc lập để kiểm tra độ ổn định trên 79 văn bản;
- 160 unit assisted: một người duyệt gợi ý cục bộ, bắt buộc xác nhận hoặc sửa từng hàng.

Gợi ý phải được lưu riêng, có cờ non-gold và không xuất hiện trong phần blind overlap.

### 8.3. Khi nào có `gold_v1`

Gold v1 chỉ được tạo sau khi:

1. người gán hoàn tất phạm vi đã định;
2. QC phần overlap;
3. adjudicate bất đồng;
4. xử lý unit cần ghép/OCR/kiểm tra nguồn;
5. khóa mapping, nhãn, hash và người xác nhận.

Pilot approved là pilot gold, chưa phải gold đủ cho toàn đề án.

### 8.4. Gold cho trích xuất và routing

Sau gold v1 của nhận diện:

- chọn các unit `1/1` để tách nhiệm vụ và tạo `tasks_gold`;
- ưu tiên nhiệm vụ có chủ thể, thời hạn hoặc sản phẩm rõ;
- người có thẩm quyền xác nhận `gold_unit` trên một tập con dùng cho routing;
- giữ một tập tài liệu test được gán đầy đủ để đánh giá đầu-cuối.

## 9. Vai trò của PAP_NER và OTA

### 9.1. PAP_NER

Vai trò:

- external token-classification benchmark;
- checkpoint chuyển giao cho các thực thể cơ quan, văn bản pháp lý, đối tượng, thời gian và số lượng;
- khởi tạo cho trích xuất trường trên corpus mục tiêu.

Giới hạn:

- không có nhiệm vụ, vai trò, deliverable hoặc routing nội bộ;
- không thay thế target gold/test.

### 9.2. OTA

Vai trò:

- external Organization–Task relation transfer;
- kiểm tra liên kết cơ quan–nhiệm vụ và grounding nguồn;
- hỗ trợ thiết kế candidate-pair/reranking.

Giới hạn:

- không có `commune_relevance`;
- organization trong OTA không phải `gold_unit` nội bộ;
- không có routing theo cơ cấu cấp xã hiện hành.

### 9.3. Nguyên tắc sử dụng

- Tách hoàn toàn metric external và metric corpus mục tiêu.
- Pin dataset revision và lưu hash.
- Không trộn external test vào target test.
- Negative pair tổng hợp phải được ghi rõ là synthetic/weak negative.

## 10. Phương pháp nghiên cứu tối giản

## 10.1. Nhóm thực nghiệm nhận diện và trích xuất

Không cần tách thành E1, E2, E3 trong luận văn. Có thể trình bày dưới một nhóm thực nghiệm.

### Baseline

- Luật/từ khóa cho `task_present` và `commune_relevance`.
- Regex/luật cho ngày, thời hạn hoặc cụm báo cáo đơn giản.

### Phương pháp chính

- PhoBERT sequence classification cho nhận diện nhiệm vụ/phạm vi cấp xã; có thể dùng hai mô hình hoặc multi-task nếu đủ thời gian.
- PhoBERT token classification hoặc span extraction cho các trường task-level.
- PAP_NER checkpoint làm khởi tạo external transfer, sau đó fine-tune trên target gold.

### Đánh giá

- Precision, Recall, F1 cho nhiệm vụ và phạm vi cấp xã.
- Span/entity F1 hoặc Exact Match theo trường.
- Record Exact Match cho bản ghi nhiệm vụ.
- Báo cáo số mẫu và phân bố nhãn.

## 10.2. Nhóm thực nghiệm phân luồng

Đầu vào chính nên là task gold để đo riêng chất lượng routing.

### Baseline

- Luật/từ khóa dựa trên mô tả chức năng đơn vị.

### Phương pháp chính

- Embedding similarity giữa `task_text` và mô tả chức năng/thẩm quyền.
- Hybrid giữa semantic score và keyword score.
- Lọc ứng viên theo thời gian hiệu lực và quy tắc có căn cứ.
- Abstain khi điểm/ngưỡng/margin không đủ.

### Đánh giá

- Top-1 accuracy;
- Top-2 accuracy;
- macro-F1 nếu dữ liệu đủ;
- coverage/abstention;
- confusion theo đơn vị;
- phân tích các trường hợp cần con người sửa.

## 10.3. Đánh giá đầu-cuối tối giản

Không bắt buộc xây một benchmark E5 lớn. Có thể chọn một tập tài liệu test nhỏ nhưng được gán đầy đủ và trình bày:

- số task gold;
- task phát hiện đúng, bỏ sót và dự đoán thừa;
- số bản ghi trích xuất hoàn chỉnh;
- số nhiệm vụ routing đúng;
- ảnh hưởng của OCR/phân đoạn;
- các chỉnh sửa của người dùng;
- thời gian xử lý và tài nguyên.

Đầu-cuối phải tính cả prediction thừa và task bị bỏ sót; không chỉ lấy gold làm mẫu số.

## 11. Chia dữ liệu và chống rò rỉ

- Chia theo `family_id`/`document_id`, không chia ngẫu nhiên theo unit.
- Các bản gần trùng, phiên bản hoặc tài liệu cùng chuỗi phải ở cùng split.
- Train dùng huấn luyện.
- Dev dùng chọn checkpoint, threshold và alpha.
- Test chỉ dùng một lần sau khi khóa phương pháp.
- Không xem test để sửa luật/prompt/ngưỡng.
- Tài liệu test đầu-cuối phải được gán đầy đủ, không chỉ lấy một số unit dương.

File cần có trước khi chạy test: `data/splits/split_manifest.csv` cùng hash của gold và config.

## 12. Kế hoạch chạy PhoBERT trên GPU

### Giai đoạn 1: external smoke

- Kiểm tra `nvidia-smi` và `torch.cuda.is_available()` trên máy thuê.
- Pin Python, PyTorch, Transformers, model revision và seed.
- Chạy PAP_NER smoke để kiểm tra tokenizer, label alignment và output.

### Giai đoạn 2: external benchmark/transfer

- Fine-tune PhoBERT trên PAP_NER train/dev.
- Chọn checkpoint bằng dev.
- Chạy test external một lần và lưu prediction từng câu.
- Lưu checkpoint dùng để khởi tạo target extraction.

### Giai đoạn 3: target fine-tune

- Fine-tune trên target train.
- Chọn hyperparameter/ngưỡng trên target dev.
- Không dùng external metric để thay target metric.

### Giai đoạn 4: routing

- Chạy rule/embedding/hybrid sau khi có `config/units.json` thật và routing gold.
- Không cần huấn luyện routing phức tạp nếu dữ liệu ít.

## 13. Phạm vi web app

Web app là phương tiện kiểm chứng hướng ứng dụng, không phải đóng góp khoa học chính. Chưa triển khai ở thời điểm lập tài liệu này.

### 13.1. Chức năng tối thiểu

1. Đăng nhập.
2. Admin/văn thư tải văn bản.
3. Hệ thống trích xuất danh sách nhiệm vụ.
4. Văn thư xác nhận hoặc đổi phòng cho từng nhiệm vụ.
5. Phòng nhận nhiệm vụ xem toàn văn gốc và text/OCR.
6. Trưởng phòng phân công cán bộ.
7. Cán bộ cập nhật trạng thái/kết quả nhiệm vụ.
8. Audit toàn bộ thao tác.

### 13.2. Vai trò

- `system_admin`: quản lý tài khoản, phòng ban và cấu hình.
- `van_thu`: tải văn bản, kiểm tra task và xác nhận routing.
- `department_lead`: xem mọi nhiệm vụ của phòng và phân công cán bộ.
- `department_staff`: xem nhiệm vụ được phân công và cập nhật trạng thái.
- `supervisor` hoặc `auditor`: xem toàn bộ và audit theo quyền.

### 13.3. Quyền truy cập đã chốt

- Phòng có ít nhất một assignment hợp lệ được xem toàn văn.
- Phòng không có nhiệm vụ không được xem văn bản.
- Trưởng phòng thấy mọi nhiệm vụ của phòng.
- Cán bộ chỉ thấy nhiệm vụ được phân công, nhưng được xem toàn văn liên quan.
- Phòng chủ trì và phòng phối hợp đều được xem toàn văn.
- Quyền được kiểm tra ở backend, không chỉ ẩn nút frontend.

### 13.4. Mô hình dữ liệu tối thiểu

- `User`, `Role`, `Department`, `UserDepartment`;
- `Document`, `DocumentFile`, `ExtractedArtifact`;
- `DocumentTask`, `TaskField`;
- `TaskRoutingSuggestion`, `TaskRoutingDecision`, `TaskAssignment`;
- `TaskStatusHistory`, `Notification`, `AuditEvent`.

### 13.5. Mức kế thừa GovDoc

Có thể kế thừa ý tưởng:

- FastAPI, SQLAlchemy/Alembic, SQLite/PostgreSQL portability;
- upload, lưu raw/artifact, workflow, review, audit và UI routing;
- provider/model adapter và prompt/model versioning.

Phải thay đổi:

- routing từ cấp văn bản sang từng `DocumentTask`;
- role switching mô phỏng thành đăng nhập và RBAC thật;
- Qwen provider thành PhoBERT extraction và routing adapter riêng;
- quyền xem tài liệu theo `TaskAssignment`;
- không dùng demo data làm gold.

Không sao chép trực tiếp mã GovDoc nếu giấy phép chưa rõ; chỉ reimplement pattern hoặc xin phép tác giả.

## 14. Cấu trúc đề án nên viết

## Phần mở đầu

Nội dung cần có:

- bối cảnh chính quyền địa phương hai cấp;
- khó khăn khi văn bản giao nhiều nhiệm vụ;
- khoảng cách giữa chủ thể trong văn bản và đơn vị xử lý nội bộ;
- mục tiêu, phạm vi và câu hỏi nghiên cứu;
- đóng góp dữ liệu, mô hình hóa, thực nghiệm và prototype.

Không đưa kết quả định lượng vào phần mở đầu nếu thí nghiệm chưa hoàn tất.

## Chương 1: Cơ sở lý luận

### 1.1. Văn bản hành chính và nghiệp vụ xử lý nhiệm vụ

- đặc điểm văn bản;
- mô hình chính quyền hai cấp;
- nhiệm vụ, chủ thể, thời hạn, sản phẩm;
- tổ chức phòng/đơn vị cấp xã;
- bảo mật và dữ liệu cá nhân.

### 1.2. Trích xuất thông tin

- IE cấp câu và cấp tài liệu;
- NER, span extraction, relation extraction;
- task detection và structured record;
- xử lý văn bản dài/ngữ cảnh xa.

### 1.3. PhoBERT và chuyển giao

- PhoBERT;
- word segmentation/tokenization;
- sequence classification và token classification;
- domain adaptation với PAP_NER/OTA;
- giới hạn chuyển miền.

### 1.4. Phân loại và phân luồng

- supervised classification;
- embedding similarity;
- hybrid/reranking;
- candidate filtering, confidence và abstention;
- human-in-the-loop.

### 1.5. Khoảng trống nghiên cứu

Nhấn mạnh bài toán nghiệp vụ và dữ liệu, không tuyên bố các thuật toán đã có là đóng góp mới.

## Chương 2: Dữ liệu và phương pháp

### 2.1. Phát biểu bài toán

- đầu vào, đầu ra và ký hiệu;
- đơn vị văn bản, annotation unit và task;
- phân biệt extraction/routing.

### 2.2. Xây dựng dữ liệu

- nguồn/quyền dùng;
- ingest, OCR và mapping;
- annotation schema;
- A/B, QC, adjudication;
- family và split;
- thống kê dataset thực tế.

### 2.3. Phương pháp nhận diện/trích xuất

- rule baseline;
- PhoBERT;
- external transfer;
- cấu hình, seed và output schema.

### 2.4. Phương pháp phân luồng

- đơn vị và căn cứ chức năng;
- rule/embedding/hybrid;
- filtering, threshold, margin và abstention;
- human confirmation.

### 2.5. Pipeline và prototype

- raw document → artifact → task → suggestion → decision → audit;
- kiến trúc web app ở mức đủ để kiểm chứng.

## Chương 3: Thực nghiệm và đánh giá

### 3.1. Dữ liệu, split và môi trường

- số văn bản/unit/task;
- phân bố nhãn;
- train/dev/test theo family;
- phần cứng/phần mềm/model revision.

### 3.2. Chỉ số và nguyên tắc

- metric từng tác vụ;
- quy tắc chọn model trên dev;
- test độc lập;
- cách tính abstention và prediction thừa.

### 3.3. Nhận diện và trích xuất

- rule so với PhoBERT;
- kết quả tổng và theo trường;
- error analysis.

### 3.4. Phân luồng

- rule so với embedding/hybrid;
- top-k, coverage và confusion;
- phân tích sửa routing của người dùng.

### 3.5. Case study đầu-cuối

- một số tài liệu đại diện;
- output, grounding, lỗi và chỉnh sửa;
- ảnh hưởng OCR/phân đoạn;
- thời gian/tài nguyên.

## Kết luận

- trả lời từng câu hỏi nghiên cứu;
- chỉ nêu đóng góp đã chứng minh;
- giới hạn dữ liệu và khả năng khái quát;
- hướng mở rộng và tích hợp.

## 15. Danh sách bảng và hình nên chuẩn bị

### Bảng

1. Thống kê corpus theo loại văn bản/năm/định dạng.
2. Phân bố annotation units và nhãn.
3. Schema bản ghi nhiệm vụ.
4. QC/Kappa và adjudication.
5. Cấu hình train/dev/test và model.
6. Kết quả nhận diện/trích xuất.
7. Kết quả phân luồng.
8. Phân tích lỗi.
9. Chi phí/thời gian/tài nguyên.

### Hình

1. Kiến trúc chuỗi xử lý tổng thể.
2. Quy trình xây dựng dữ liệu và gold.
3. Data model document–task–routing–audit.
4. Giao diện review task/routing.
5. Confusion matrix hoặc luồng lỗi đầu-cuối sau khi có kết quả thật.

Hình hiệu năng chỉ được sinh từ file metric thật.

## 16. Chứng cứ tái lập bắt buộc

Mỗi thí nghiệm cần lưu:

- commit Git;
- dataset/split/config/model hash;
- seed và tham số;
- phiên bản Python/PyTorch/Transformers;
- checkpoint và model revision;
- prediction từng mẫu;
- metric machine-readable;
- error log;
- thời gian chạy và phần cứng;
- người xác nhận/adjudicator khi có.

Không chỉ lưu ảnh bảng kết quả hoặc log tổng cuối.

## 17. Kế hoạch triển khai theo mức ưu tiên

## P0: Khóa phạm vi với người hướng dẫn

- Xác nhận xử lý chênh lệch 79 so với 300–500 văn bản.
- Xác nhận LLM là baseline tùy chọn hay bắt buộc.
- Xác nhận bộ phòng/đơn vị khảo sát và người duyệt routing.

## P1: Tạo gold v1 cho nhận diện

- Chuyển batch 01 thành 80 blind overlap và 160 assisted.
- Hoàn thành human confirmation, QC và adjudication.
- Khóa version/hash.

## P2: Tạo `tasks_gold`

- Tách task từ các unit dương.
- Gán task text, actor, role, deadline, deliverable và source.
- QC task/span và adjudication.

## P3: Tạo routing gold

- Điền `config/units.json` bằng dữ liệu thật.
- Chọn tập task dùng cho routing.
- Chuyên gia xác nhận `gold_unit`, căn cứ và thời điểm hiệu lực.

## P4: Huấn luyện external và target

- Thuê GPU, kiểm tra CUDA.
- PAP_NER smoke → full external run.
- Thiết kế OTA transfer có negative được đánh dấu rõ.
- Fine-tune target PhoBERT sau khi có split/gold.

## P5: Thực nghiệm

- Nhận diện/trích xuất: rule vs PhoBERT.
- Routing: rule vs embedding/hybrid.
- Chọn trên dev, khóa trước test.
- Lưu prediction, metric và lỗi.

## P6: Pipeline/prototype

- CLI đầu-cuối trước.
- Web app tối thiểu sau khi JSON contract ổn định.
- Đăng nhập/RBAC/task assignment/full-document access/audit.

## P7: Viết và hoàn thiện đề án

- Viết Chương 1 song song P1–P3.
- Viết Chương 2 sau khi schema/phương pháp khóa.
- Chỉ viết số liệu Chương 3 từ output thực nghiệm thật.
- Kết luận sau khi trả lời được các câu hỏi nghiên cứu.

## 18. Lịch triển khai lại đề xuất

Lịch dưới đây là phương án rút gọn từ ngày 20/11/2026 và cần được người hướng dẫn chấp thuận:

| Giai đoạn | Kết quả cần đạt |
|---|---|
| 20–30/11/2026 | Chốt phạm vi, gold v1 nhận diện, quyết định quy mô corpus |
| 01–10/12/2026 | `tasks_gold`, unit config và routing subset |
| 11–20/12/2026 | External transfer và target PhoBERT trên GPU |
| 21/12/2026–10/01/2027 | Routing, split, thực nghiệm và error analysis |
| 11–25/01/2027 | Pipeline/prototype và viết Chương 2–3 |
| 26/01–10/02/2027 | Hoàn thiện, kiểm tra trích dẫn, hình/bảng và hồ sơ bảo vệ |

Không nên tiếp tục giữ lịch cũ như thể các mốc mô hình trước 10/11/2026 đã đạt.

## 19. Điều kiện hoàn thành tối thiểu

Đề án có thể hoàn thành ở mức tối thiểu khi có đủ:

1. Một corpus mục tiêu có nguồn/quyền sử dụng và thống kê rõ.
2. Gold v1 cho nhiệm vụ/phạm vi cấp xã.
3. Một tập `tasks_gold` có đủ trường cốt lõi.
4. Một tập routing gold có căn cứ và người xác nhận.
5. Rule baseline và PhoBERT cho nhận diện/trích xuất.
6. Rule và embedding/hybrid cho routing.
7. Split độc lập theo family/document.
8. Prediction và metric trên test.
9. Một case study đầu-cuối có truy vết và human confirmation.
10. Pipeline CLI hoặc prototype đủ để minh họa khả năng ứng dụng.

Không bắt buộc phải có web app production, nhiều mô hình phức tạp, RAG hoặc LLM nếu phạm vi được người hướng dẫn chấp thuận điều chỉnh.

## 20. Checklist trước khi viết kết quả

- [ ] Quy mô corpus và phạm vi đã được người hướng dẫn chấp thuận.
- [ ] Hướng dẫn gán nhãn đã khóa version.
- [ ] Gold và mapping đã approved.
- [ ] Family/split đã khóa.
- [ ] Unit config có căn cứ và hiệu lực.
- [ ] Model/config/seed/revision được lưu.
- [ ] Prediction từng mẫu tồn tại.
- [ ] Metric sinh từ prediction + gold.
- [ ] Error analysis có ví dụ truy vết.
- [ ] Không trộn external và target test.
- [ ] Không gọi gợi ý máy là gold.
- [ ] Không mô tả prototype là hệ thống production.
- [ ] Mọi số liệu trong Chương 3 có evidence tương ứng.

## 21. Việc cần làm ngay

1. Trình người hướng dẫn quyết định về quy mô 79 so với 300–500 văn bản và LLM baseline.
2. Không gán tay cả 240 unit theo hai người; chốt phương án 80 blind + 160 assisted.
3. Thiết kế biểu task-level để tạo `tasks_gold` ngay khi có unit dương mới.
4. Thu thập danh sách phòng/đơn vị, chức năng, căn cứ và người xác nhận routing.
5. Chuẩn bị máy GPU nhưng chưa chạy target test trước khi có gold/split.
6. Bắt đầu khung Chương 1 bằng các nội dung đã ổn định; chưa điền số liệu kết quả.
