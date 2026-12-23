# Nghiên cứu phương pháp trích xuất và phân luồng nhiệm vụ từ văn bản hành chính tiếng Việt

*Hồ sơ tổng hợp để viết đề án và bài báo · Đối chiếu workspace ngày 18/12/2026*

Một văn bản chỉ đạo có thể giao nhiều việc cho nhiều đối tượng, trong khi đơn vị chuyên môn tham mưu xử lý từng việc thường do chính cơ quan tiếp nhận quyết định. Nghiên cứu phát hiện và lọc nhiệm vụ thuộc UBND xã/phường, trích xuất bản ghi có dẫn chiếu nguồn, sau đó gợi ý phòng theo chức năng, thẩm quyền và thời điểm áp dụng. Dữ liệu miền chuyên biệt và mô hình hóa chuỗi xử lý theo từng nhiệm vụ là các đóng góp chính. Ứng dụng thử nghiệm kiểm chứng việc đưa chuỗi xử lý này vào nghiệp vụ có cán bộ xác nhận.

Bố cục bám bản đề cương gốc gồm Mở đầu, ba chương và Kết luận. Ký hiệu E1–E5 giúp đối chiếu artifact. Khi viết bài ngắn có thể gom thành ba nhóm **nhận diện và trích xuất**, **phân luồng trên nhiệm vụ**, **đánh giá đầu cuối và ứng dụng**. [Đề cương gốc](<../paper/(s1)B25CHKH034_Nguyễn Hoàng Lân.docx>) · [Hướng dẫn theo đề cương](HUONG_DAN_TRIEN_KHAI_DE_AN_TOT_NGHIEP.md).

## Các kết quả nên đưa vào bài

| Nội dung | Kết quả ưu tiên | Phạm vi cần ghi cùng số |
|---|---|---|
| Phát hiện nhiệm vụ | PhoBERT 2 tầng cuối **F1 52,17%**. Holdout rộng **32,80%** | Lượt TEST lịch sử 37 unit/12 tài liệu. Holdout riêng 1.342 unit/24 tài liệu dùng checkpoint TRAIN 287 |
| Lọc phạm vi cấp xã | **F1 81,82%**, TP 9, FP 3, FN 1, TN 0 | Oracle trên 13 unit đã biết có nhiệm vụ của TEST lịch sử. Holdout rộng **71,58%** và TN 0. Hai lượt đều chưa loại được mẫu ngoài phạm vi |
| Trích trường bằng mô hình học | Structured PhoBERT **9/29 bản ghi khớp** (31,03%), **F1 micro ký tự 34,74%** trên ba trường học | DEV đã cấp quote nguồn. Chọn epoch và ngưỡng trên DEV |
| Điểm trích trường cao nhất đã ghi | Cú pháp nguồn chặt **27/29** (93,10%), PhoBERT + ràng buộc cú pháp **23/29** (79,31%) | DEV có thiên lệch thuận lợi cho luật vì cùng module từng hỗ trợ tạo nhãn. Dùng ở phần phân tích phương pháp |
| Gợi ý phòng khi đã biết nhiệm vụ | Hybrid **Top-1 60,00% (21/35)**, **Top-2 82,86%**. Luật có **macro-F1 65,54%** trên bốn lớp có mẫu | Ba đối chứng cùng oracle 35 task. Hybrid hơn luật một nhiệm vụ ở Top-1. Nêu cả tỷ lệ gợi ý và chất lượng theo lớp |
| Từ PDF gốc tới nhiệm vụ và phòng | **F1 phát hiện 19,76%**, **F1 bản ghi đủ trường và phòng 2,41%** | Chấm tự động, thăm dò trên 24 PDF, 85 task cấp xã tham chiếu và 330 prediction |
| Khả năng chạy ứng dụng | Smoke mô hình thật đi từ tải lên đến nghiệm thu trong **13,375 giây** | Một lượt với tài liệu tổng hợp, DB tạm. Chưa có phân bố độ trễ hồ sơ thực |

Kết quả đứng đầu được xác định theo từng chỉ số và phạm vi. Trong bài, giữ các đối chứng cùng dữ liệu và các kết quả cho thấy giới hạn. Điểm từ nhiều cấu hình riêng không đại diện cho một pipeline duy nhất. [Bảng kết quả trước đây](EXPERIMENT_RESULTS_OVERVIEW.md).

## I. Mở đầu

### 1. Lý do chọn đề tài

Văn thư cấp xã phải đọc văn bản chỉ đạo để biết việc nào thuộc phạm vi xử lý của mình, cơ quan nào được nêu, cần hoàn thành điều gì và vào thời hạn nào. Một công văn hoặc kế hoạch có thể vừa giao việc cho sở chuyên ngành, vừa đề nghị UBND xã/phường phối hợp. Một văn bản cũng có thể dẫn đến nhiều nhiệm vụ đi tới các phòng khác nhau. Bám theo nhiệm vụ giúp theo dõi độc lập thời hạn, người xử lý và bằng chứng hoàn thành.

Đề cương đặt bài toán trong bối cảnh công tác văn thư, tổ chức chính quyền địa phương và cơ cấu cơ quan chuyên môn. Khi gợi ý phòng của địa phương khảo sát, thuật toán dùng danh mục chức năng và hiệu lực đã xác nhận tại mốc thực nghiệm. [Nghị định 30/2020/NĐ-CP](https://vanban.chinhphu.vn/default.aspx?docid=199378&pageid=27160) · [Luật 72/2025/QH15](https://vanban.chinhphu.vn/?docid=214553&pageid=27160) · [Nghị định 150/2025/NĐ-CP](https://vanban.chinhphu.vn/?classid=1&docid=213923&orggroupid=2&pageid=27160) · [Nghị định 370/2025/NĐ-CP](https://vanban.chinhphu.vn/?classid=1&docid=216396&orggroupid=2&pageid=27160).

### 2. Tổng quan và khoảng trống

- **Trích xuất có cấu trúc.** UIE minh họa cách biểu diễn các tác vụ trích xuất bằng lược đồ đầu ra. IterX minh họa việc gắn các trường phân tán trong cả tài liệu vào một bản ghi. Trong văn bản hành chính, chủ thể có thể nằm ở tiêu đề mục, nội dung ở tiểu mục và hạn ở đoạn tổng hợp. [Lu và cộng sự, 2022](https://aclanthology.org/2022.acl-long.395/) · [Chen và cộng sự, 2023](https://aclanthology.org/2023.eacl-main.136/).
- **Xử lý tiếng Việt.** PhoBERT cung cấp mô hình nền cho phát hiện và trích trường. PAP_NER là nghiên cứu liên quan về thực thể trong thủ tục hành chính. Lược đồ nhiệm vụ, phạm vi cấp xã và phòng xử lý của đề án cần nhãn đích riêng. [Nguyen và Nguyen, 2020](https://aclanthology.org/2020.findings-emnlp.92/) · [La và cộng sự, 2026](https://journals.plos.org/plosone/article?id=10.1371%2Fjournal.pone.0353166).
- **Xếp hạng theo biểu diễn ngữ nghĩa.** Biểu diễn câu giúp tìm phòng có mô tả chức năng gần nội dung việc. Quy tắc hiệu lực, phạm vi và loại trừ giúp xử lý những trường hợp từ khóa gần nhau nhưng chức năng khác nhau. [Reimers và Gurevych, 2019](https://aclanthology.org/D19-1410/).
- **LLM theo schema.** Đề cương dự kiến đối chứng với một phiên bản LLM, prompt và lược đồ đầu ra cố định. Bộ thực nghiệm đã chạy dùng luật, PhoBERT, embedding và hybrid. Đối chứng LLM trên cùng tập dữ liệu vẫn là phần mở.

Khoảng trống trọng tâm là **liên kết đúng các trường với từng nhiệm vụ** và **suy ra ứng viên xử lý nội bộ theo chức năng có căn cứ**. Tìm đúng một tên cơ quan và một ngày chưa đủ, vì chúng có thể thuộc hai nhiệm vụ khác nhau. Nêu rõ ranh giới giữa chủ thể trong văn bản, phòng được gợi ý và phòng được cán bộ xác nhận.

### 3. Mục tiêu và câu hỏi nghiên cứu

| Câu hỏi | Mục tiêu | Bằng chứng hiện có |
|---|---|---|
| RQ1 | Nhận diện nhiệm vụ và lọc phạm vi UBND cấp xã/phường | E1/E2 theo unit, DEV và hai tập đánh giá sau khi khóa |
| RQ2 | Trích nội dung, chủ thể, vai trò, thời hạn, sản phẩm và nguồn theo nhiệm vụ | E3 oracle 61 task, DEV trường 29 task, chỉ số từng trường trong E5 |
| RQ3 | Gợi ý phòng nội bộ khi nội dung chưa chỉ rõ đơn vị xử lý | Ba cách tiếp cận trên cùng 35 nhiệm vụ có phòng xác nhận |
| RQ4 | Đo lỗi tích lũy và kiểm chứng cơ chế xác nhận của cán bộ | E5 từ PDF gốc, phân tích lỗi và nguyên mẫu nghiệp vụ có lịch sử |

### 4. Đối tượng, phạm vi và phương pháp nghiên cứu

Đề cương tập trung vào công văn, kế hoạch, thông báo kết luận và văn bản chỉ đạo, điều hành, dự kiến **300–500 văn bản phù hợp giai đoạn 2024–2026**. Nguồn có thể do trung ương, tỉnh/thành hoặc cơ quan chuyên môn ban hành. Nhiệm vụ ngoài cấp xã được giữ làm đối chứng. Định dạng theo đề cương gồm DOCX, PDF có text, PDF scan và ảnh. Phạm vi phân luồng là công việc **nội bộ cấp xã/phường** theo cơ cấu thực tế tại địa phương khảo sát.

Phương pháp nghiên cứu kết hợp khảo sát tài liệu và nghiệp vụ, chuẩn hóa nguồn, gán nhãn và đối soát, thiết kế các phương pháp đối chứng, chọn cấu hình bằng DEV, đánh giá sau khóa và phân tích lỗi. Chỉ số dùng theo cấp unit, span, bản ghi và phòng. Quy mô kiểm kê, quy mô có nguồn, quy mô đã gán nhãn và quy mô thực nghiệm được báo theo mẫu số riêng.

## II. Nội dung

## Chương 1. Cơ sở lý luận về trích xuất và phân luồng nhiệm vụ

### 1.1. Văn bản hành chính và cách biểu đạt nhiệm vụ

Đoạn giao việc thường có động từ chỉ đạo, đối tượng và nội dung cần thực hiện. Các chỉ báo này cũng xuất hiện trong căn cứ, trích dẫn và phần ghi nhận kết quả đã làm. Thứ tự đọc và tiêu đề mục ảnh hưởng đến nghĩa của đoạn. Một block PDF có thể chỉ chứa một từ, còn một câu có thể chứa nhiều đầu việc. Cần giữ ba tầng văn bản, đoạn nguồn và nhiệm vụ có thể theo dõi.

### 1.2. Trích xuất theo bản ghi

Nhận dạng thực thể tìm cơ quan hoặc thời điểm. Trích xuất theo nhiệm vụ còn gắn đúng chủ thể, vai trò, hạn và sản phẩm với đầu việc tương ứng. Với nhiều việc cùng đoạn, một hạn chung phải được liên kết có căn cứ. Một cụm thời hạn định kỳ hay hạn tương đối cần giữ nguyên văn và loại hạn. ISO chỉ điền khi có ngày cụ thể theo nguồn.

### 1.3. Phân luồng theo chức năng và thẩm quyền

Đầu vào của phân luồng là nội dung một nhiệm vụ, danh mục mô tả chức năng và mốc hiệu lực. Đầu ra gồm các ứng viên, phòng được gợi ý nếu đủ căn cứ, điểm xếp hạng và lý do cần duyệt nếu có. E4 hiện chấm một phòng chủ trì. Trường hợp phối hợp nhiều phòng cần quy ước đánh giá riêng nếu mở rộng sang phân luồng đa nhãn.

### 1.4. Các nhóm phương pháp

| Phương pháp | Đã sử dụng | Vấn đề cần phân tích |
|---|---|---|
| Luật và regex | Dấu hiệu giao việc, phạm vi, cấu trúc hạn/sản phẩm, khớp nhóm chức năng | Độ nhạy với cách diễn đạt, từ khóa rộng, ngữ cảnh ngoài đoạn |
| PhoBERT | Phân loại unit, trích span có giám sát, chuyển giao OTA | Thiếu dữ liệu dương của trường hiếm, sai biên, cắt token, lệch miền |
| Embedding | So cosine nội dung nhiệm vụ với mô tả phòng | Có thể bỏ mất chi tiết phần đuôi hoặc xếp cao mô tả chung |
| Hybrid | Điểm ngữ nghĩa và từ khóa, hiệu lực, loại trừ, cơ chế từ chối | Đo đồng thời chất lượng và tỷ lệ hệ thống dám chọn phòng |
| LLM | Phương án nghiên cứu dự kiến trong đề cương | Cần khóa phiên bản và prompt, kiểm giá trị nguồn, thực hiện trong môi trường có quyền |

### 1.5. Tiền xử lý, kiểm soát dữ liệu và truy vết

Lưu nguồn, hash, ID, vị trí, quyền sử dụng và điều kiện truy cập. Khi đưa ví dụ lên bài, chọn hồ sơ được phép công bố và ẩn thông tin định danh khi cần. Giữ văn bản, nhãn và dự đoán thật trong kho có kiểm soát, còn mã và số tổng hợp có thể quản lý bằng Git. Các căn cứ dữ liệu được đề cương dẫn gồm [Luật Dữ liệu](https://vanban.chinhphu.vn/?docid=212488&pageid=27160) và [Luật Bảo vệ dữ liệu cá nhân](https://vanban.chinhphu.vn/?classid=1&docid=214590&pageid=27160&typegroup=).

## Chương 2. Mô hình trích xuất thông tin và phân luồng nhiệm vụ

### 2.1. Phát biểu bài toán và kiến trúc

| Tác vụ | Đầu vào | Đầu ra |
|---|---|---|
| A. Phát hiện | Unit hoặc mảnh nguồn | Nhãn có nhiệm vụ, điểm, vị trí |
| B. Phạm vi | Unit có nhiệm vụ theo gold hoặc theo A | Trong/ngoài phạm vi UBND cấp xã/phường |
| C. Trích trường | Quote đã xác định ở oracle hoặc ứng viên A/B ở đầu cuối | Bản ghi nội dung, chủ thể, vai trò, hạn, sản phẩm và nguồn |
| D. Phân luồng | Nội dung một nhiệm vụ, danh mục và ngày áp dụng | Ứng viên phòng, căn cứ, gợi ý hoặc trạng thái cần duyệt |

~~~mermaid
flowchart LR
    A["Tài liệu gốc"] --> B["Đọc text hoặc OCR"]
    B --> C["Đoạn nguồn và vị trí"]
    C --> D["Nhận diện nhiệm vụ và phạm vi"]
    D --> E["Trích trường và gắn nguồn"]
    E --> F["Xếp hạng phòng theo chức năng"]
    F --> G["Cán bộ kiểm tra và xác nhận"]
    G --> H["Văn thư phòng nhận nhiệm vụ"]
    H --> I["Phân công, xử lý, nghiệm thu"]
~~~

E5 đi từ PDF gốc đến kết quả máy. Ứng dụng thử bao gồm bước xác nhận và các trạng thái nghiệp vụ sau gợi ý, nhận PDF/DOCX/TXT và có tùy chọn OCR PDF scan. Script ingest nghiên cứu hỗ trợ thêm ảnh.

### 2.2. Dữ liệu và lược đồ gán nhãn

| Lớp dữ liệu | Quy mô kiểm tra được | Diễn giải |
|---|---:|---|
| Manifest corpus | 432 mục, 425 PDF và 7 DOCX theo đuôi file | Kho nguồn ứng viên. Cột loại văn bản còn lẫn giá trị định dạng với loại nghiệp vụ |
| Đoạn ứng viên | 55.586 dòng từ 432 tài liệu | Đầu ra tiền xử lý gồm cả đoạn âm, tiêu đề, căn cứ, bảng và đoạn có nhiều việc |
| Nguồn gốc theo SHA-256 | 371 khớp, 61 thiếu, 0 khác hash trong số tìm thấy | Kiểm lại theo manifest. Giữ riêng bản không còn nguồn gốc khi báo chất lượng dữ liệu |
| Metadata trên manifest | 103/432 có ngày, family, nguồn, quyền, truy cập và trạng thái ẩn danh đã điền | 103 bản ghi có ngày đều thuộc 2026. 329 còn thiếu trường trọng yếu, chưa suy được phân bố toàn giai đoạn |
| Pilot v1 | 80 unit từ 17 văn bản | 55 nhãn 0/0, 1 nhãn 1/0, 24 nhãn 1/1, phục vụ kiểm thử hướng dẫn |
| Unit gold batch 01 v2 | 240 unit, 79 tài liệu | 155 nhãn 0/0, 25 nhãn 1/0, 60 nhãn 1/1. TRAIN/DEV/TEST 167/36/37 unit, 55/12/12 tài liệu |
| TRAIN bổ sung cho nhận diện | 120 unit mới, ghép với 167 cũ thành 287 TRAIN | 179 nhãn 0/0, 34 nhãn 1/0, 74 nhãn 1/1. 55 tài liệu TRAIN, DEV giữ 36 unit |
| Holdout mở rộng | 1.342 unit, 24 tài liệu, 19 nhóm | 1.281 nhãn 0/0, 27 nhãn 1/0, 34 nhãn 1/1 |
| Gold nhiệm vụ E3/E4 | 61 task chuẩn và 2 alias | 35 task cấp xã có phòng, 26 ngoài phạm vi. Giữ riêng ba khác biệt phạm vi giữa bản task và unit |
| Field TRAIN/DEV | 252 TRAIN, 29 DEV, thêm 207 unit âm phụ trợ | Unit âm giám sát có/vắng nhiệm vụ. TRAIN có 83 chủ thể, 25 hạn, 48 sản phẩm có giá trị. DEV tương ứng 14, 9, 11 |
| Reference đầu cuối | 116 task đã rà | 61 task gốc và 55 task mới giữ lại. Có 85 cấp xã đủ phòng và 31 ngoài phạm vi |

Các tầng có quan hệ kế thừa và dùng lại tài liệu. Số 432 nằm trong khoảng kế hoạch nhưng chưa đủ để tuyên bố đã có 300–500 hồ sơ thực nghiệm có đủ nguồn, metadata và nhãn. [Manifest](../data/processed/documents_manifest.csv) · [Danh sách đoạn](../data/processed/candidate_segments.csv) · [Trạng thái nguồn](../results/quality/raw_source_status.csv) · [Holdout và TRAIN bổ sung](TRAIN_HOLDOUT_REFRESH.md) · [Gold nhiệm vụ](TASK_GOLD_E3_E4.md).

#### Quy tắc gán, QC và chống rò rỉ

- 0/0 là đoạn không giao nhiệm vụ. 1/0 là nhiệm vụ ngoài phạm vi cấp xã. 1/1 là nhiệm vụ cấp xã. Nhãn 0/1 không hợp lệ. Giữ mẫu âm, dẫn chiếu pháp lý và đoạn nêu kết quả để chấm báo nhầm.
- A/B gán độc lập ở giai đoạn đầu. Pilot có agreement **88,75%** và Kappa **0,6842** cho phát hiện, agreement **87,50%** và Kappa **0,6429** cho phạm vi. Lô 120 unit bổ sung có agreement **82,50% / 84,17%**, Kappa **0,6285 / 0,4818** cho hai trường tương ứng. 91 unit đồng thuận cả hai nhãn và 29 cần phân xử. Đây là chỉ số nhất quán gán nhãn.
- Gold v2 sửa ba nhãn DEV theo quyết định đã lưu. Giữ nguyên split và prediction luật để tách hiệu ứng chỉnh đáp án. Holdout rộng có vòng A/B rồi đối soát có hỗ trợ và nghiệm thu. Gold trường/phòng có quy trình đề xuất và xác nhận, nên cần ghi loại hỗ trợ đã dùng.
- Gom theo tài liệu, family, hash và cặp gần trùng. Nhóm đã dùng pilot vào TRAIN của split lịch sử. Holdout rộng được kiểm không giao tài liệu, nhóm và hash với TRAIN/DEV/TEST cũ. Sau khi đã phân tích lỗi, tập đó là dữ liệu đã được xem đối với các lượt phát triển tiếp theo.
- Gói field tái dùng 181 bản đã chấp nhận và bổ sung 100 đề xuất TRAIN từ 41 văn bản. Có một lượt review GUI lưu và 99 đề xuất được chấp nhận theo lô. Cùng module từng hỗ trợ điền nhãn DEV, đây là nguồn thiên lệch khi chấm luật.

[Hướng dẫn gán nhãn](ANNOTATION_GUIDE.md) · [Pilot](PILOT_V1_REPORT.md) · [Gold v2](BASELINE_UNIT_E1_E2_DEV_V2.md) · [Gói nhãn trường](TRAIN_FIELD_SUPPLEMENT.md).

#### Lược đồ bản ghi

| Nhóm | Trường hoặc thông tin | Quy tắc |
|---|---|---|
| Định danh | document_id, segment_id, annotation_unit_id, task_id | Giữ ID qua các bước. Dùng mapping và alias có lý do cho tách/gộp |
| Việc và nguồn | task_text, source_text, source_location, span ký tự | Phân biệt nội dung việc với trích đoạn nguyên văn. Kiểm tọa độ bằng ký tự nguồn |
| Chủ thể và vai trò | source_actor, actor_role | Gắn với việc đang xét. Giữ rỗng khi nguồn thiếu căn cứ |
| Thời hạn | deadline_raw, deadline_type, deadline_iso | Bảo toàn cách diễn đạt hạn. Giữ khác biệt trước ngày và chậm nhất |
| Sản phẩm | deliverable | Đầu ra được nêu, ví dụ báo cáo, danh sách, kế hoạch |
| Nhận diện và phạm vi | task_present, commune_relevance | Tách yêu cầu thực hiện khỏi việc chỉ nhắc tới địa danh hoặc cơ quan |
| Phân luồng | gold_unit, phòng dự đoán, routing_as_of, căn cứ | Gold là phòng đã được xác nhận. Phòng dự đoán và quyết định vận hành có lịch sử riêng |
| Provenance | model/checkpoint, hash, phiên bản, người duyệt, thời điểm | Dùng để tái lập, kiểm lý do và khảo sát khác biệt trước/sau xác nhận |

#### Dữ liệu ngoài và chuyển giao

OTA revision **42196fc627aa0c3070d843a6868970ad0d72a2cc** có 1.409 cặp PDF/JSON, 18.730 entry và 18.614 cặp Organization–Task duy nhất theo khớp chính xác, theo kiểm kê revision trên máy. Pilot học trích nguồn dùng **126 TRAIN/38 tài liệu** và **32 DEV/7 tài liệu** sau căn chỉnh. Việc chọn ví dụ native có span duy nhất làm hạn chế tính đại diện. [Kho OTA](https://huggingface.co/datasets/tedbelford/OTA-dataset) · [Lượt train OTA](E3_E4_EXPERIMENTS.md).

PAP_NER công bố **162.801 câu, 205.807 thực thể** thuộc năm loại. Bộ này đã được pin, kiểm kê và chuẩn hóa ở workspace. Hồ sơ đang dùng chưa xác nhận một lượt train PAP_NER đầy đủ cho chuỗi kết quả E1–E5. Nguồn ngoài phục vụ chuyển giao hoặc đối chứng. Phạm vi cấp xã và phòng nội bộ vẫn cần nhãn đích. [PAP_NER](https://journals.plos.org/plosone/article?id=10.1371%2Fjournal.pone.0353166) · [Kiểm kê dữ liệu ngoài](EXTERNAL_DATASETS.md).

### 2.3. Xử lý tài liệu đầu vào

Lưu bản gốc và hash. Đọc DOCX theo thứ tự đoạn và bảng, PDF theo trang/block. Ưu tiên text native, PDF ít chữ mới xét OCR. E5 gọi Tesseract vie+eng ở trang có dưới 30 ký tự native. Text được chuẩn hóa khoảng trắng, lưu vị trí, ánh xạ ký tự và phương pháp đọc. Đoạn được chia tiếp theo dấu chấm phẩy, xuống dòng và giới hạn tokenizer. OCR là bước đọc đầu vào của phương pháp nhận diện. [Mã ingest/OCR](../scripts/workflow.py) · [Pipeline E5](../scripts/e5_pipeline.py).

### 2.4. Nhận diện và trích xuất

**Nhận diện và phạm vi.** Luật dùng cue giao việc/phạm vi. PhoBERT dùng ba lớp 0/0, 1/0, 1/1. Xác suất có nhiệm vụ lấy tổng hai lớp có nhiệm vụ. Xác suất cấp xã có điều kiện lấy tỷ phần của lớp 1/1 trong tổng đó. Lượt khóa dùng ngưỡng 0,5. Các đối chứng DEV gồm cập nhật hai tầng cuối, cập nhật toàn bộ và đầu E2 riêng đọc heading, block gần trước. Phiên app thử dùng detector hai tầng đã chọn.

**Trích trường.** Lượt OTA học BIO cho nội dung/chủ thể và dùng luật cho hạn/sản phẩm. Các bản target sau đó học trường từ dữ liệu có xác nhận. BIO/presence học nhãn token và sự có mặt của trường. Boundary thêm điểm biên. Structured so span ứng viên với phương án rỗng, bổ sung kiểm soát đoán thừa. E5 dùng nội dung mảnh do detector chọn làm nội dung task, nên tách nhiều việc và liên kết liên mục còn là nút thắt.

**Cấu hình structured.** PhoBERT-base khởi tạo từ OTA, 252 TRAIN/29 DEV, 459 cửa sổ TRAIN, seed 43, CPU, 5 epoch, warm-up 2, cập nhật hai tầng cuối, batch 4, tối đa 192 token và overlap 24 từ. Chọn epoch 3 theo trung bình điểm trường. Điểm từng trường cộng 50% F1 span, 25% Exact Match trên mẫu có nội dung và 25% độ đúng khi trường vắng. Cutoff chọn trên DEV là 0,10 cho chủ thể, 0,50 cho hạn, 0,20 cho sản phẩm. [Lượt structured](TARGET_FIELD_STRUCTURED_RESULTS.md) · [Manifest huấn luyện](../results/target_field_structured_v2/20261216_141901_e47578/run_manifest.json).

### 2.5. Phân luồng

Luật khớp từ khóa và nhóm chức năng. MiniLM đa ngôn ngữ xếp hạng theo cosine giữa nội dung task và mô tả phòng. Hybrid cộng **0,75 × tương đồng ngữ nghĩa + 0,25 × điểm từ khóa chuẩn hóa**, cùng các điều kiện hiệu lực, loại trừ và giao thoa cần duyệt. Ngưỡng 0,35 và chênh tối thiểu 0,05 được khai báo trước. Embedding trong E4 có giới hạn 128 token. [Mã phân luồng](../scripts/task_routing_model.py) · [Cấu hình E4](../config/task_experiments.json).

| Mã | Phòng theo danh mục khảo sát | Gold E4 | Reference E5 cấp xã |
|---|---|---:|---:|
| KT | Phòng Kinh tế | 17 | 32 |
| NVTP | Phòng Nội vụ – Tư pháp | 0 | 2 |
| HTDTMT | Phòng Hạ tầng – Đô thị và Môi trường | 6 | 28 |
| VP | Văn phòng HĐND và UBND | 4 | 7 |
| VHXH | Phòng Văn hóa – Xã hội | 8 | 16 |
| **Tổng** |  | **35** | **85** |

Danh mục lưu nhóm chức năng, căn cứ, hash tài liệu, hiệu lực và điều kiện loại trừ. Mốc hiệu lực chung trong cấu hình được xác nhận cho nghiên cứu là 01/12/2026. Mốc áp dụng E4/E5 là 15/12/2026. Đó là căn cứ gợi ý tại thời điểm thực nghiệm. [Danh mục phòng](../config/units.json) · [Chốt phòng E5](E5_PIPELINE_MATCHING.md).

### 2.6. Độ tin cậy, xác nhận và truy vết

Điểm tương đồng và điểm hybrid phục vụ xếp hạng. Xác suất mô hình chưa có phép hiệu chuẩn thành xác suất giao đúng. Trường hợp điểm thấp, hai phòng sát nhau, hiệu lực không phù hợp hoặc có giao thoa cần được đưa về bước kiểm tra. Lưu dự đoán gốc, vị trí, hash mô hình, lý do và quyết định người dùng. Gợi ý liên kết với phiên bản công việc để thay đổi nội dung không kéo theo quyết định cũ.

### 2.7. Hệ thống thử nghiệm

React/Vite làm giao diện. FastAPI thực thi xác thực và nghiệp vụ. SQLite lưu tài liệu, công việc, gợi ý, tài khoản và lịch sử. File nguồn được lưu cục bộ và kiểm hash. Adapter có thể đọc văn bản, chạy PhoBERT structured, tính gợi ý hybrid theo lô và điền trước phòng phù hợp. DB riêng trên cổng 8766 ở thư mục data/operational_research_trial, nhánh feat/research-pipeline-app. Commit mốc nghiên cứu đã push là e018559. [Launcher](../Mo_App_Pipeline_Moi.cmd) · [Tích hợp thử](RESEARCH_PIPELINE_APP.md).

Luồng thao tác gồm **tiếp nhận → phân tích/gợi ý → cán bộ xác nhận chuyển phòng → văn thư phòng nhận → trưởng phòng phân công → chuyên viên xử lý → nghiệm thu hoặc trả bổ sung**. Văn thư phòng chỉ thấy nhiệm vụ liên quan đến phòng mình. Với phòng đã có tài khoản văn thư hoạt động, nhiệm vụ mới chờ xác nhận nhận trước khi phân công. DB thử hiện có đủ năm phòng và mới có quản trị hoạt động. Smoke xác minh phần mềm, chưa thay thế thử nghiệm với người dùng thực. [Nghiệp vụ và phân quyền](DOCUMENT_OPERATIONS.md) · [Mã API hiện tại](../apps/govdoc/backend/govdoc_api.py).

## Chương 3. Thực nghiệm, so sánh và đánh giá

### 3.1. Môi trường, tập dữ liệu và cấu hình đã khóa

Môi trường chính Windows, Python 3.11, suy luận CPU. Lock E5 ghi PyTorch 2.15.0+cpu, Transformers 5.23.0, Underthesea 6.8.4, PyMuPDF 1.28.2, pytesseract 0.3.13 và Tesseract 5.4.0.20240606. Ứng dụng dùng React/Vite và FastAPI. Khi viết phương pháp, ghi thời gian và cấu hình theo run, vì một số phiên bản app đã thay đổi sau lượt nghiên cứu. [Lock E5](../results/e5_pipeline/20261217_frozen_v1/selection_lock.json).

| Lượt | Đầu vào | Phương án | Mục đích |
|---|---|---|---|
| DEV batch 01 v2 | 36 unit đã gán, 8 unit có task cho E2 | Regex, PhoBERT 2 tầng, PhoBERT full, E2 riêng ngữ cảnh | So sánh phát triển và chọn cấu hình |
| TEST lịch sử | 37 unit / 12 tài liệu, 13 unit có task | PhoBERT 2 tầng, epoch 2, max length 128, ngưỡng 0,5 | Đánh giá unit với lựa chọn khóa trước |
| Holdout mở rộng | 1.342 unit / 24 tài liệu / 19 nhóm, 61 unit có task | PhoBERT 2 tầng, TRAIN 287, epoch 3, max length 128, ngưỡng 0,5 | Đo ngoài nhóm TRAIN/DEV/TEST cũ tại mốc khóa |
| Oracle task E3/E4 | 61 task, 35 task cấp xã có phòng | Luật và OTA cho field. Luật, embedding, hybrid cho phòng | Đo từng khâu với phần đầu vào đã xác định |
| Field DEV | 29 task được cấp quote, bộ TRAIN tối đa 252 | Luật, OTA, PhoBERT target, boundary, structured, cú pháp nguồn | Chẩn đoán từng trường, ablation và chọn checkpoint |
| E5 | 24 PDF gốc, 85 task cấp xã tham chiếu, 330 prediction | PhoBERT detector epoch 2, structured epoch 3, hybrid | Đo đầu cuối thăm dò, dùng nguồn thô làm đầu vào |

### 3.2. Chỉ số và nguyên tắc đánh giá

- **P, R và F1.** Precision = TP/(TP+FP). Recall = TP/(TP+FN). F1 = 2TP/(2TP+FP+FN). Báo N và số đếm trước khi diễn giải chênh lệch.
- **Phạm vi cấp xã.** E2 oracle chỉ chấm các unit mà gold xác nhận có nhiệm vụ. Specificity = TN/(TN+FP), balanced accuracy là trung bình của specificity và recall. Đo thêm đầu ra sau A/B trên toàn bộ unit để thấy tác động của báo nhầm E1.
- **Trích trường.** Exact Match (EM) xét giá trị chuẩn hóa theo giao thức. Báo riêng EM trên mẫu có nội dung, vì tỷ lệ ô trống có thể nâng EM chung. F1 ký tự span đếm giao và sai khác theo ký tự trên tọa độ nguồn. Micro F1 cộng TP/FP/FN trước khi tính. Bản ghi đúng khi tất cả trường yêu cầu khớp. Với đầu vào oracle, phải ghi rõ quote đã cấp.
- **Phân luồng.** Top-1 tính trên toàn bộ nhiệm vụ có phòng, tính từ chối là sai. Top-2 theo danh sách xếp hạng có thể dùng cả danh sách khi hệ thống từ chối chọn một phòng. Coverage là tỷ lệ có phòng dự đoán. Macro-F1 cho mỗi phòng trọng số bằng nhau, cần phân biệt trung bình bốn lớp có gold với toàn danh mục năm lớp.
- **Đầu cuối.** Ghép trong cùng tài liệu, một-một, giữ task bỏ sót và prediction thừa. Đo ba mức tùy mục tiêu, gồm phát hiện nhiệm vụ, giá trị từng trường và bản ghi nghiêm ngặt có phòng. Một điểm đúng về phòng sau ghép chưa đồng nghĩa toàn bộ bản ghi đúng.
- **Nguyên tắc so sánh.** Cùng split, dạng đầu vào, mẫu số, tiêu chí khớp và phiên bản nhãn trong một bảng đối chứng. So sánh chéo các tập chỉ để mô tả độ nhạy và khả năng tổng quát, không dùng làm phép kiểm định hơn kém giữa mô hình.

### 3.3. Nhận diện và trích xuất nhiệm vụ

#### E1/E2 trên DEV gold v2

| Phương án | E1 F1 trên 36 unit | E2 P / R / F1 trên 8 gold task | TN E2 | Balanced accuracy E2 |
|---|---:|---:|---:|---:|
| Regex | 47,62% | 100,00% / 60,00% / 75,00% | 3 | 80,00% |
| PhoBERT hai tầng, epoch 2 | 85,71% | 62,50% / 100,00% / 76,92% | 0 | 50,00% |
| PhoBERT full, epoch 3 | **94,12%** | 57,14% / 80,00% / 66,67% | 0 | 40,00% |
| E2 riêng có ngữ cảnh, epoch 4 | 94,12% từ E1 full giữ cố định | 75,00% / 60,00% / 66,67% | 2 | 63,33% |
| PhoBERT hai tầng, TRAIN 287, epoch 3 | 87,50% | 62,50% / 100,00% / 76,92% | 0 | 50,00% |

Full tốt nhất về F1 E1 trên DEV. Trong các phương án dùng TRAIN 167, bản hai tầng được chọn cho TEST lịch sử theo trung bình F1 E1/E2 đã định, đạt 0,8132 so với 0,8039 của full. Lượt bổ sung TRAIN 287 sau đó giữ DEV 36, tăng nhẹ F1 E1 và giữ nguyên kết quả E2 oracle trên DEV. Luật loại được ba mẫu ngoài phạm vi trên DEV rất nhỏ. E2 riêng giảm FP từ 3 xuống 1 so với joint full, đồng thời bỏ sót thêm một mẫu cấp xã. Các kết quả cho thấy giá trị của báo cáo specificity và balanced accuracy bên cạnh F1 lớp dương. [Regex v2](BASELINE_UNIT_E1_E2_DEV_V2.md) · [PhoBERT hai tầng](PHOBERT_UNIT_DEV.md) · [Full](PHOBERT_FULL_DEV.md) · [E2 ngữ cảnh](E2_CONTEXT_DEV.md) · [DEV của TRAIN 287](../results/phobert_detection/20261208_150506_approved_train_dev_e16259/best_dev_metrics.json).

#### E1/E2 trên hai tập đánh giá đã khóa riêng

| Tập và cấp đánh giá | n | TP | FP | FN | TN | P | R | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| TEST lịch sử, phát hiện E1 | 37 | 6 | 4 | 7 | 20 | 60,00% | 46,15% | **52,17%** |
| TEST lịch sử, phạm vi E2 oracle | 13 | 9 | 3 | 1 | 0 | 75,00% | 90,00% | **81,82%** |
| TEST lịch sử, unit cấp xã sau hai bước | 37 | 6 | 4 | 4 | 23 | 60,00% | 60,00% | 60,00% |
| Holdout rộng, phát hiện E1 | 1.342 | 51 | 199 | 10 | 1.082 | 20,40% | 83,61% | **32,80%** |
| Holdout rộng, phạm vi E2 oracle | 61 | 34 | 27 | 0 | 0 | 55,74% | 100,00% | **71,58%** |
| Holdout rộng, unit cấp xã sau hai bước | 1.342 | 29 | 221 | 5 | 1.087 | 11,60% | 85,29% | 20,42% |

E1 ở holdout rộng bỏ sót 10/61 unit có nhiệm vụ nhưng báo nhầm 199 unit. E2 oracle rộng gọi cả 61 unit nhiệm vụ là thuộc cấp xã. Specificity bằng 0 ở cả hai tập, balanced accuracy lần lượt 45% và 50%. Điểm F1 dương vì tập oracle chứa nhiều nhiệm vụ cấp xã. Hệ thống cần cải thiện khả năng nhận biết phủ định, tiêu đề điều phối và các đoạn mô tả việc của cơ quan khác. Hiện chưa có đối chứng regex trên cùng TEST 37 unit trong bảng chính. [TEST lịch sử](../results/heldout_test/20261207_073422_237666a0/metrics.json) · [Holdout rộng](../results/refresh_holdout/20261215_020705_950f57a3/metrics.json).

#### E3 oracle trên 61 task

| Chỉ số | Luật | PhoBERT OTA + luật |
|---|---:|---:|
| Task text EM chung | 100,00% | 0,00% |
| Task text F1 ký tự | 100,00% | 36,61% |
| Chủ thể EM chung | 52,46% | 32,79% |
| Chủ thể EM trên 31 mẫu có giá trị | 6,45% | **48,39%** |
| Chủ thể F1 ký tự | 22,19% | **41,80%** |
| Hạn nguyên văn EM trên 7 mẫu có giá trị | 28,57% | 28,57% |
| Sản phẩm EM trên 6 mẫu có giá trị | 0,00% | 0,00% |
| Bản ghi đủ 7 trường EM | **18/61 (29,51%)** | 0/61 |

Đối chứng luật trả chính quote đã cấp. Cả 61 quote bằng task text gold, nên EM 100% là tính chất của đầu vào oracle. Điểm mạnh có thể nêu của OTA là chủ thể ở các mẫu thực sự có giá trị. Đổi lại, dự đoán chủ thể thừa làm giảm EM chung và hạn/sản phẩm vẫn là luật dùng chung. [Artifacts của hai đối chứng](../results/task_experiments/20261215_133505_locked_v1/) · [Giải thích oracle](E3_E4_EXPERIMENTS.md).

#### Trích trường trên 29 DEV với quote oracle

| Phương pháp | Bản ghi đủ 7 trường | F1 span chủ thể | F1 span hạn | F1 span sản phẩm |
|---|---:|---:|---:|---:|
| Luật cũ | 7/29 (24,14%) |  |  |  |
| PhoBERT OTA + luật | 1/29 (3,45%) |  |  |  |
| PhoBERT target, TRAIN 152 | 6/29 (20,69%) | 11,91% | 80,37% | 6,95% |
| PhoBERT BIO/presence, TRAIN 252 | 7/29 (24,14%) | 18,56% | 71,76% | 4,67% |
| PhoBERT boundary v1, TRAIN 252 | 5/29 (17,24%) | **39,22%** | **85,71%** | 19,79% |
| PhoBERT structured v2, TRAIN 252 | **9/29 (31,03%)** | 21,63% | 77,57% | **32,79%** |
| PhoBERT target + ràng buộc cú pháp nguồn | 23/29 (79,31%) |  |  |  |
| Chỉ cú pháp nguồn chặt | **27/29 (93,10%)** |  |  |  |

Ô trống là chỉ số không đưa vào bảng rút gọn. Structured đạt điểm chọn checkpoint **0,5339**. Gộp ba trường học có **398 TP, 107 FP, 1.388 FN theo ký tự**, tương ứng P 78,81%, R 22,28%, F1 34,74%. EM trên trường thực sự có giá trị của structured là **2/14 chủ thể, 6/9 hạn, 1/11 sản phẩm**. So với boundary, báo thừa chủ thể trên mẫu gold trống giảm 6 xuống 2 và sản phẩm giảm 3 xuống 0. F1 chủ thể và hạn giảm, nên cải thiện nằm ở cân bằng bản ghi và giảm đoán thừa hơn là tăng đồng đều.

Hai hàng điểm cao 79,31% và 93,10% được tính trên DEV có nhãn được hỗ trợ bằng cue từ chính module cú pháp, sau đó người dùng xác nhận. Đây là bằng chứng chẩn đoán xem cú pháp có thể tận dụng tốt cue đã biết. Lượt chỉ cú pháp vượt lượt kết hợp tại đây, nên chưa có bằng chứng neural fallback giúp ích trong thiết lập đó. Nếu chọn một kết quả mô hình học làm chính cho phần phát triển, dùng **9/29 và F1 span 34,74%**, báo riêng 27/29 ở đây với đầy đủ nguồn gốc nhãn. [Metric structured](../results/target_field_structured_v2/20261216_141901_e47578/dev_comparison/target_finetuned_metrics.json) · [Boundary](TARGET_FIELD_BOUNDARY_RESULTS.md) · [Cú pháp nguồn và ablation](TARGET_FIELD_RESULTS.md).

### 3.4. Phân luồng phòng trên nhiệm vụ đã xác nhận

Đo trên **35 task có phòng** từ bộ 61 task chuẩn. Predictor nhận nội dung nhiệm vụ gold. Đáp án phòng và nhãn phạm vi không truyền vào predictor. Đánh giá đủ ba phương pháp, cùng danh mục và ngày áp dụng.

| Phương pháp | Top-1 | Top-2 | Coverage | Từ chối | Macro-F1 bốn lớp có gold | Macro-F1 cả năm phòng |
|---|---:|---:|---:|---:|---:|---:|
| Luật/từ khóa | 20/35 (57,14%) | 77,14% | 60,00% | 14 | **65,54%** | **52,43%** |
| Embedding | 8/35 (22,86%) | 54,29% | 62,86% | 13 | 25,76% | 20,61% |
| Hybrid | **21/35 (60,00%)** | **82,86%** | **82,86%** | 6 | 59,11% | 47,29% |

| Phòng | Gold | F1 luật | F1 embedding | F1 hybrid |
|---|---:|---:|---:|---:|
| KT | 17 | 78,57% | 38,10% | 80,00% |
| HTDTMT | 6 | 66,67% | 0,00% | 60,00% |
| VHXH | 8 | 76,92% | 36,36% | 71,43% |
| VP | 4 | 40,00% | 28,57% | 25,00% |
| NVTP | 0 | 0,00% | 0,00% | 0,00% |

Hybrid mở rộng số task được gợi ý từ 21 lên 29, nhưng tăng số gợi ý sai trong các ca đã chọn. Tính từ số đếm, luật đúng 20/21 ca có gợi ý (95,24%), hybrid đúng 21/29 (72,41%), embedding đúng 8/22 (36,36%). Đây là độ đúng có điều kiện trong **35 task oracle nhỏ**, chưa đủ hiệu chuẩn để tự giao việc. Hybrid phù hợp khi mục tiêu là cung cấp danh sách ứng viên rộng hơn để cán bộ duyệt. Luật có tín hiệu thận trọng và macro-F1 cao hơn trong lượt này. Không suy ra chất lượng phòng NVTP từ tập không có mẫu gold NVTP. [Luật](../results/task_experiments/20261215_133505_locked_v1/E4_rule/metrics.json) · [Embedding](../results/task_experiments/20261215_133505_locked_v1/E4_embedding/metrics.json) · [Hybrid](../results/task_experiments/20261215_133505_locked_v1/E4_hybrid/metrics.json).

### 3.5. Phân tích lỗi và độ bền

| Điểm lỗi | Bằng chứng | Hệ quả và cách khảo sát |
|---|---|---|
| OCR và độ phủ nguồn | Lượt E5 đi qua 110 trang, gọi OCR 15 trang. Audit đã kiểm các trang ít chữ và phát hiện phần nhiệm vụ chưa có trong bộ 61 task đầu tiên | So PDF text với PDF scan trên các nhóm tương đồng. Đo lỗi văn bản hoặc mức đọc đúng theo trang nếu có bản phiên âm chuẩn |
| Tách đoạn và nhiệm vụ | 1.342 segment nguồn cho 2.088 mảnh detector và 330 đầu ra. Một mảnh có thể chứa phần nội dung phụ hoặc nhiều việc | Tách sai làm lệch ranh giới và tạo nhiều prediction cho một việc. Thống kê gộp, tách, thừa và bỏ sót theo loại tài liệu |
| Nhầm phạm vi | E2 oracle TN 0 ở cả hai tập khóa | Phân tích cụm chỉ đạo, chủ thể ở heading và nhiệm vụ giao cơ quan khác. Ưu tiên đặc hiệu cùng với recall |
| Trích trường không trọn | Structured DEV chủ thể 2/14, sản phẩm 1/11 khớp trọn trên mẫu có giá trị | Đo bỏ trống, thiếu cụm, thừa cụm và sai liên kết riêng. Trường vai trò quá ít mẫu để suy rộng |
| Phòng sai hoặc từ chối | Hybrid E4 nhiều ca dám chọn hơn luật nhưng giảm macro-F1 | So theo phòng, ràng buộc và tỷ lệ phải duyệt. Ghi riêng độ chính xác trong các ca cho phép tự gợi ý |
| Chất lượng tham chiếu | 79 ngoại lệ đã rà, giữ 55, loại 24. Sau đó chốt 23 phòng còn thiếu | 85 task cấp xã có trường/phòng được rà. Tính đầy đủ nhiệm vụ trên cả 24 PDF chưa được xác nhận độc lập |

Ba ca có thể kể lại dưới dạng ẩn danh, lấy trực tiếp từ danh sách cặp E5 tự động. Số thứ tự dưới đây đếm từ 1 trong file JSON lưu cặp. Khi trình bày trong bài, có thể nêu loại sai khác mà không chép nguyên văn.

| Cặp | IoU span / F1 token | Kết quả tự động | Ý nghĩa |
|---|---:|---|---|
| 13 | 1,00 / 1,00 | Khớp cả bảy trường và phòng | Minh họa truy vết nguồn và bản ghi đủ điều kiện strict |
| 1 | 1,00 / 1,00 | Đúng nội dung, sai chủ thể, hạn nguyên văn, loại hạn và phòng | Nhận đúng ranh giới vẫn có thể sai các quyết định quan trọng |
| 2 | 0,64 / 0,77 | Đủ để ghép, đúng phòng, bản ghi chưa khớp | Điểm phát hiện có ngưỡng dung sai. Strict cần giá trị trường chính xác |

[Cặp tự động đã lưu](../results/e5_pipeline/20261217_frozen_v1/automatic_evaluation_v1/automatic_pairs.json) · [Audit độ phủ](E5_COVERAGE_AUDIT.md) · [Review ngoại lệ](E5_COVERAGE_REVIEW_RESULTS.md).

### 3.6. Đánh giá toàn bộ quy trình và khả năng ứng dụng

**Thiết lập.** 24 PDF thật, 110 trang, 15 trang gọi OCR, 1.342 segment được trích lại, 2.088 mảnh đưa qua detector, 330 dự đoán đầu ra. Bộ tham chiếu có 116 task đã rà, gồm 85 task cấp xã có phòng và 31 ngoài phạm vi. Không dùng quote hoặc đáp án gold làm đầu vào suy luận. Kiểm tọa độ sau suy luận cho thấy 1.342 đoạn khớp snapshot theo ID tài liệu, vị trí và toàn bộ text. [Manifest prediction](../results/e5_pipeline/20261217_frozen_v1/prediction_manifest.json) · [Cấu hình E5](../config/e5_pipeline.json).

**Ghép và chấm.** Ghép Hungarian một-một trong cùng tài liệu. Cặp phải đạt IoU ký tự span ≥ 0,5 và F1 token ≥ 0,5. Trọng số xếp cặp là 0,8 IoU và 0,2 F1 token. Có phần tử giả để giữ các trường hợp thừa và bỏ sót. Phòng và độ đúng trường không được dùng để chọn cặp. Kiểm trường bằng NFC và chuẩn hóa khoảng trắng. Bản ghi nghiêm ngặt khớp đủ nội dung, chủ thể, vai trò, ba trường hạn, sản phẩm và phòng.

| Mức chấm | TP | FP | FN | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|
| Phát hiện nhiệm vụ | 41 | 289 | 44 | 12,42% | 48,24% | **19,76%** |
| Bản ghi nghiêm ngặt và phòng | 5 | 325 | 80 | 1,52% | 5,88% | **2,41%** |

| Giá trị đầu cuối | Gold có giá trị | Prediction có giá trị | TP | FP | FN | F1 |
|---|---:|---:|---:|---:|---:|---:|
| Nội dung | 85 | 330 | 21 | 309 | 64 | 10,12% |
| Chủ thể | 58 | 15 | 3 | 12 | 55 | 8,22% |
| Vai trò | 1 | 0 | 0 | 0 | 1 | 0,00% |
| Hạn nguyên văn | 24 | 4 | 1 | 3 | 23 | 7,14% |
| ISO | 3 | 4 | 0 | 4 | 3 | 0,00% |
| Loại hạn | 23 | 4 | 0 | 4 | 23 | 0,00% |
| Sản phẩm | 11 | 15 | 0 | 15 | 11 | 0,00% |
| Phòng | 85 | 186 | 20 | 166 | 65 | 14,76% |

Trong 41 cặp đã ghép, 20 cặp đúng phòng và 15 cặp đồng thời đúng phòng và khớp nội dung nguyên văn sau chuẩn hóa. Chỉ năm cặp đạt yêu cầu nghiêm ngặt. Đầu cuối làm lộ lỗi tích lũy ở cả phạm vi, ranh giới, trích trường và phòng. Báo 19,76% với tên **F1 phát hiện**, báo 2,41% với tên **F1 bản ghi nghiêm ngặt và phòng**.

**Giới hạn giao thức.** Đây là đánh giá thăm dò, có điều kiện theo bộ tham chiếu đã rà. Tài liệu đã được xem trước trong tiến trình dự án. Tiêu chí chấm tự động được khóa trước khi tính điểm nhưng xây dựng sau khi đã có prediction. Tính đầy đủ về ngữ nghĩa của 85 nhiệm vụ cấp xã trong 24 tài liệu chưa được xác nhận độc lập. Nếu tham chiếu còn thiếu đầu việc thì một số prediction hợp lý vẫn có thể bị tính FP. 76 cặp ứng viên theo gói matching thủ công cũ dùng tiêu chí khác. Luồng chấm tự động ghi rõ nguồn quyết định của máy, giữ đủ inventory và có 41 cặp đạt tiêu chí của giao thức dùng trong bảng.

[Giao thức](../config/e5_auto_evaluation_v1.json) · [Metric tự động](../results/e5_pipeline/20261217_frozen_v1/automatic_evaluation_v1/metrics.json) · [Báo cáo giới hạn](E5_AUTOMATIC_RESULTS.md).

**Khả năng chạy và thời gian.** 37 unit TEST lịch sử mất khoảng 5,17 giây, holdout rộng 1.342 unit mất 97,625 giây, đều loại thời gian nạp model. Bản thử dùng suy luận theo lô và tái dùng khâu xếp hạng phòng trong một lần phân tích. Smoke 13,375 giây gồm nhận diện, gợi ý và các thao tác nghiệp vụ mô phỏng trên tài liệu tổng hợp. Có thể dùng các con số để mô tả điều kiện quan sát. Chưa có đo p50/p95 theo nhóm định dạng, độ dài, OCR và trạng thái nạp mô hình, cũng chưa có khảo sát cán bộ. [Smoke model thật](../evidence/research_app_smoke/20261217_081512_957643.json).

## III. Kết luận và hướng hoàn thiện

Nghiên cứu đã xây dựng các lớp dữ liệu có truy vết từ văn bản đến đoạn, nhiệm vụ, trường và phòng chủ trì. Đã triển khai ba nhóm phương pháp và đánh giá ở cấp unit, bản ghi oracle, phân luồng oracle và đầu cuối từ PDF. Kết quả mạnh nhất theo mục tiêu hiện tại gồm PhoBERT 52,17% F1 phát hiện trên TEST lịch sử, structured 9/29 bản ghi trên field DEV và hybrid 21/35 Top-1 phòng khi biết nhiệm vụ. Luật cung cấp độ đúng trên các ca có gợi ý và macro-F1 tốt hơn trong E4. E5 cho thấy cần cải thiện nhiều ở phát hiện/lọc và liên kết trường trước khi mở rộng thẩm quyền tự giao việc. Nguyên mẫu hiện minh họa giá trị của nguồn bằng chứng và bước xác nhận theo từng nhiệm vụ.

| Hạng mục so với đề cương | Trạng thái hiện tại | Phần còn lại để củng cố bài |
|---|---|---|
| Dữ liệu miền đích và quy trình gán nhãn | Có corpus, pilot, unit gold, task gold, reference và lịch sử QC | Hoàn thiện metadata và quyền trên tập dùng công bố. Chốt chính xác tập tài liệu đủ điều kiện theo giai đoạn 2024–2026 |
| Phương pháp nhận diện và trích xuất | Đã chạy luật, PhoBERT cơ bản, chuyển giao OTA và biến thể structured | Đo trích trường và tách nhiệm vụ với đầu vào context được khóa, trên tập chưa tham gia thiết kế nhãn/cấu hình |
| So sánh phân luồng | Luật, embedding và hybrid đã đo cùng 35 task oracle | Bổ sung mẫu lớp ít như NVTP, đánh giá theo phòng và đường cong độ chính xác–coverage |
| Đối chứng LLM | Có trong đề cương | Quyết định chạy một đối chứng có cùng input và scorer, hoặc trình bày rõ thay đổi phạm vi |
| Đánh giá đầu cuối và độ bền | Có E5 thăm dò từ PDF thật và phân tích lỗi theo khâu | Khóa scorer trước inference trên tập mới, xác nhận độ phủ trang/task. Đo PDF text, scan, độ dài, nguồn ban hành, độ trễ |
| Nguyên mẫu có người dùng xác nhận | App chạy cục bộ, có nhật ký, vai trò văn thư phòng và vòng đời nhiệm vụ | Nghiệm thu trải nghiệm giao diện và đo thời gian thao tác, tỷ lệ sửa gợi ý, tỷ lệ bỏ sót và giao nhầm trong phiên dùng thật |

Thứ tự có ích nhất là chốt bảng và mẫu số để viết, chọn một nhóm tài liệu mới có nguồn tốt để đo chính xác lỗi phát hiện/phạm vi, rồi mới xét hiệu chuẩn độ tin cậy để giảm xác nhận thủ công. Nếu bổ sung học máy, ưu tiên mẫu ngoài phạm vi và các trường chủ thể/sản phẩm có giá trị, kèm đo tác động trên cùng quy trình đã khóa.

## IV. Gợi ý triển khai thành bài viết

### Bản tóm tắt có thể dùng làm khung

> Văn bản chỉ đạo trong mô hình chính quyền địa phương hai cấp thường giao nhiều nhiệm vụ cho nhiều đối tượng, trong khi cơ quan tiếp nhận cần xác định phòng chuyên môn phù hợp cho từng việc. Nghiên cứu xây dựng quy trình phát hiện nhiệm vụ, xác định phạm vi cấp xã, trích xuất bản ghi có liên kết nguồn và gợi ý phòng theo mô tả chức năng. Quy trình được đánh giá bằng các đối chứng luật, PhoBERT và biểu diễn ngữ nghĩa trên các tập có nhãn phù hợp với từng tác vụ. PhoBERT đạt F1 phát hiện 52,17% trên tập kiểm thử lịch sử gồm 37 đơn vị và 32,80% trên holdout rộng gồm 1.342 đơn vị. Với nhiệm vụ đã cho trước, phân luồng hybrid đạt Top-1 60,00% trên 35 nhiệm vụ có phòng xác nhận, còn luật đạt macro-F1 cao hơn. Đánh giá thăm dò từ 24 PDF gốc cho F1 phát hiện 19,76% và F1 2,41% ở mức bản ghi đầy đủ có phòng. Kết quả chỉ ra các lỗi tích lũy ở phát hiện, phạm vi và trích trường, đồng thời làm cơ sở thiết kế ứng dụng thử nghiệm có bước xác nhận và truy vết.

Từ khóa đề xuất gồm văn bản hành chính tiếng Việt, trích xuất thông tin, nhận diện nhiệm vụ, phân luồng nhiệm vụ, PhoBERT và truy vết nguồn.

### Mạch trình bày theo dung lượng

1. **Mở đầu.** Dẫn từ văn bản nhiều đối tượng đến nhu cầu xác định từng việc và từng phòng. Nêu đóng góp về dữ liệu có truy vết, chuỗi xử lý và đánh giá. Ghi phạm vi địa phương khảo sát.
2. **Nghiên cứu liên quan.** Trình bày trích xuất có cấu trúc và xuyên tài liệu, mô hình tiếng Việt, embedding, luật nghiệp vụ và giới hạn khi chỉ có dữ liệu NER. Có thể bổ sung các nguồn LLM của đề cương ở phần đối chứng dự kiến.
3. **Dữ liệu và phương pháp.** Chèn một bảng phân tầng dữ liệu và sơ đồ A→D. Mô tả annotation unit, A/B, QC, nhóm near-duplicate, trường/phòng xác nhận và nhãn nguồn. Cho một ca văn bản chứa nhiều việc với mapping, sau khi kiểm quyền trích dẫn.
4. **Kết quả.** Chọn bảng TEST/holdout của E1–E2, một bảng trích trường có cột DEV/oracle, một bảng ba đối chứng E4 và một bảng E5. Nếu bài ngắn, giữ E4 và E5 đầy đủ rồi rút phần DEV thành một đoạn và chuyển chẩn đoán chi tiết sang phụ lục.
5. **Thảo luận.** Dùng specificity bằng 0, E3 có trường hay bị bỏ trống và phạm vi E5 để giải thích chất lượng thấp. Đưa ba case đối chiếu hoặc một case đúng và một case sai. Nêu vai trò xác nhận của cán bộ và tách chỉ số phần mềm khỏi chất lượng mô hình.
6. **Kết luận.** Nêu phương pháp thực hiện được, điều đã đo và ba hạn chế chính. Các hướng ưu tiên gồm nâng chất lượng lọc phạm vi, tách ranh giới và kiểm tra đầu cuối trên tập độc lập.

### Hình và bảng nên dựng từ bằng chứng

| Hình/bảng | Nội dung | Nguồn lập |
|---|---|---|
| Hình 1 | Chuỗi văn bản → nguồn → task → phòng → xác nhận | Sơ đồ Chương 2 và pipeline E5 |
| Hình 2 | Lược đồ một văn bản nhiều nhiệm vụ và mapping span | Schema/mapping của gold, chọn ví dụ được phép đưa ra ngoài |
| Bảng dữ liệu | Manifest, nguồn đủ hash, gold unit, field DEV và reference | Các manifest và số ở mục 2.2 |
| Bảng nhận diện/trích trường | N, P/R/F1, ô trống có ý nghĩa và EM có nội dung | Metric các lượt khóa hoặc DEV oracle tương ứng |
| Bảng phân luồng | Top-1, Top-2, coverage, macro-F1 và số theo phòng | Cùng 35 gold task E4 |
| Bảng đầu cuối | 41 TP phát hiện và 5 TP strict, đủ FP/FN | Metric tự động v1 |
| Hình ứng dụng | Bước cán bộ xác nhận gợi ý trước khi chuyển phòng | Ảnh app với hồ sơ tổng hợp và chú thích nguyên mẫu |

### Đối chiếu bản thảo và các điểm cần ghi rõ

Bản thảo SF2026 gốc, bản ver1 và bản biên tập kịch bản 200 văn bản có trong thư mục paper. Bản kịch bản 200 tự ghi đây là quy mô dự kiến. Bảng P/R/F1 trong bản đó có các số mẫu như 72,9% và 82,8% cho E1, không đi kèm lượt chạy hiện hành. Thay bảng bằng số và phạm vi trong Chương 3 trước khi trích. Đề cương vẫn dùng mục tiêu 300–500, còn báo cáo thực nghiệm phải nêu đúng số văn bản, unit và task ở từng lượt. [Bản kịch bản 200 văn bản](../paper/SF2026_Ban_bien_tap_du_lieu_kich_ban_200_van_ban.docx) · [Bản ver1](../paper/HTKHQG_Nguyễn%20Hoàng%20Lân_ver1.docx).

Nếu dùng kết quả cho bài SF2026, bốn việc có thể đối chiếu trực tiếp với hồ sơ là thay bảng minh họa bằng artifact, ghi đúng thiết kế gán nhãn, trình bày đối chứng và nêu giới hạn đầu cuối/OCR. Chưa có xác nhận ở đây về trạng thái chấp nhận bài, template cuối hay một thử nghiệm đối chứng trên toàn bộ 432 văn bản. Đề án giữ bố cục và mục tiêu của bản đề cương gốc.

## V. Hồ sơ tái lập và tra cứu nhanh

| Cần kiểm | Tệp/thư mục chính | Cách dùng |
|---|---|---|
| E1/E2 lịch sử | [Run TEST](../results/heldout_test/20261207_073422_237666a0/) | Mở evaluation_plan, predictions, metrics, errors và completion. Có hash model/gold/split và mốc mở TEST |
| E1/E2 rộng | [Run holdout](../results/refresh_holdout/20261215_020705_950f57a3/) | Mở predictions.jsonl và metrics để đối chiếu đơn vị, số đếm và lỗi |
| E3/E4 oracle | [Run so sánh khóa](../results/task_experiments/20261215_133505_locked_v1/) | Bên trong mỗi đối chứng có oracle inputs, predictions, metrics và log, cùng selection lock đã lưu |
| Gold E3/E4 | [Hồ sơ nghiệm thu](TASK_GOLD_E3_E4.md) | Đường dẫn export, 61 task, alias, mapping, quyết định người và hash |
| Field DEV | [BIO bổ sung](TARGET_FIELD_SUPPLEMENT_RESULTS.md) · [Boundary](TARGET_FIELD_BOUNDARY_RESULTS.md) · [Structured](TARGET_FIELD_STRUCTURED_RESULTS.md) | Đối chiếu split, log, epoch chọn và metric cùng 29 DEV. Các bảng cao có cue annotation ở [hồ sơ cú pháp](TARGET_FIELD_RESULTS.md) |
| E5 reference | [Snapshot chốt phòng](../data/annotations/e5_references/20261217_routes_confirmed_v1/) | 116 task đã rà và manifest. Tra theo task ID của automatic pairs |
| E5 inference | [Run PDF gốc](../results/e5_pipeline/20261217_frozen_v1/) | Nguồn trích lại, dự đoán, log, lock và hash. Lượt nghiên cứu khác với runtime app sau tối ưu |
| E5 scoring | [Run chấm tự động](../results/e5_pipeline/20261217_frozen_v1/automatic_evaluation_v1/) | Protocol lock, pairs, inventory, metrics, completion |
| Ứng dụng | [Runtime thử](../apps/govdoc/backend/research_runtime.py) · [Smoke](../scripts/smoke_research_app.py) | Chạy kiểm chứng bằng tài liệu tổng hợp và DB tạm. Dùng hồ sơ được phép khi demo có công bố |

Khi tái lập, đối chiếu hash, khóa model và chế độ đầu vào trước. Tạo output mới cho một lần chấm lại, giữ nguyên artifact đã công bố. Các tài liệu hướng dẫn từng lượt có câu lệnh đầy đủ. Với E5 đã có prediction, có thể chạy scorer trên bộ được khóa mà không cần train hoặc suy luận lại. [Scorer E5](../scripts/evaluate_e5_automatic.py) · [Quy trình nghiệm thu](QUY_TRINH_8_MUC.md).
