# Gói ngoại lệ độ phủ E5 ngày16/12/2026

Cập nhật17/12: người dùng đã rà79/79, giữ55/loại24; không rà lại gói.
Còn23 task cấp xã chờ phòng. Kết quả kiểm chứng và bước tiếp tại
[E5_COVERAGE_REVIEW_RESULTS.md](E5_COVERAGE_REVIEW_RESULTS.md).

Đã tạo gói cục bộ:
`data/annotations/e5_coverage_packets/20261216_source_review_v1/`.
Mở nhanh bằng `Mo_Goi_Ra_DoPhu_E5.cmd` ở root hoặc mở `review.html` trong gói.
Launcher hiện mở **tool desktop**, không mở HTML nữa. HTML giữ làm bản xem
tĩnh, không thay cho việc sửa/lưu quyết định.

## Tool desktop có lưu quyết định

`scripts/review_e5_coverage.py` có nguồn chữ toàn văn/PDF đúng trang, trường
điền sẵn, chọn span, sửa nội dung, chọn phạm vi0/1, giữ/loại và tùy chọn
phòng/căn cứ. Có thể để phòng chờ khi mới chốt trường; không suy phòng từ
actor. Thời điểm phân phòng được ghi rõ15/12/2026 như cấu hình nghiên cứu.

- Nhập mã người duyệt một lần; được nhớ cho phiên sau khi lưu.
- F5: đã rà nguồn, giữ và chuyển mẫu còn chờ. F8: loại và chuyển tiếp.
- Ctrl+S: lưu tại chỗ; Ctrl+Enter: lưu và tiếp khi đã xác nhận rà nguồn.
- Bôi chọn chữ ở NGUỒN CHỮ, chọn tên trường rồi Chọn nguồn → Điền nếu muốn
  sửa span hoặc cụm bị lặp. Không tự lấy lần xuất hiện đầu tiên.
- Chọn phạm vi0/1 trước khi giữ; đề xuất chưa rõ không bị tự gán mặc định.
- Có bộ lọc nhóm/còn chờ, nhắc phần sửa chưa lưu, lock/backup/audit.

Quyết định lưu tại `desktop_review/state.json` trong gói. Mở lại tiếp tục
phiên, không phải sửa HTML/JSON. Nút xuất chỉ xuất quyết định đã rà ở
`desktop_review/exports/`; không tự ghép hoặc ghi đè gold61 task hay xác nhận
đã đủ độ phủ110 trang. Quyết định loại không được ghi như đã xác nhận vắng
mọi field. Nguồn/gói khác hash hoặc phiên khác đang ghi sẽ bị từ chối.

Kiểm tiến độ không thao tác UI:

```powershell
.\.venv\Scripts\python.exe scripts/review_e5_coverage.py --check
```

9 test packet/review qua, gồm save/resume/export, lock, nguồn bị đổi, span
trùng/không có, phạm vi chưa chốt và GUI/PDF trên fixture tổng hợp. Đã xem
ảnh GUI fixture và sửa hiển thị theo DPI Windows. Gói thật mở thành công,
ban đầu0/79 review; Codex không bấm giữ/loại trên các mẫu thật.

## Nội dung đã chuẩn bị

| Nhóm | Số đề xuất | Việc cần chốt |
|---|---:|---|
| A: nhiệm vụ cấp xã được đề xuất bổ sung | 40 | Ranh giới nhiệm vụ, trường nguồn và phạm vi |
| B: cần chốt phạm vi/kiến nghị/chỉ đạo chung | 14 | Có phải nhiệm vụ không; thuộc cấp xã hay cấp trên |
| C: đề xuất nhiệm vụ ngoài phạm vi cấp xã | 19 | Xác nhận phạm vi; không tự phân phòng xã |
| D: ủy quyền/thành phần giấy mời | 6 | Tiêu chí nhiệm vụ hay chỉ quy định thẩm quyền/tham dự |
| Tổng | 79 | Toàn bộ vẫn pending, chưa thành gold |

Gói giữ nguyên61 task approved; không yêu cầu duyệt lại chúng.79 là số
**đề xuất đối soát**, không phải số nhiệm vụ gold mới hoặc kết quả model.
Có44 gợi ý phạm vi1,19 gợi ý phạm vi0,16 trường hợp chưa gợi ý nhãn phạm vi.
Các ô field trống chưa được xác nhận là nguồn không nêu; cần xem trước khi
chốt nhãn. Chưa có phòng gold cho các đề xuất mới.

Nguồn bổ sung gồm phần nhiệm vụ tương lai của báo cáo tuần, kế hoạch kiểm kê,
nhiệm vụ dự án, phụ lục thoát nước và một số chỉ đạo chưa có source-span task
trong bản gold hiện hành. Không lấy phần báo cáo kết quả đã làm để tự tạo
nhiệm vụ; các trường hợp ranh giới nằm nhóm cần review riêng. Không sửa unit
labels cũ hoặc âm thầm hợp thức hóa khác biệt giữa nhãn unit và task mới.

## Truy vết và giới hạn

Mỗi đề xuất có proposal ID riêng, document ID hiện hữu, mapping về annotation
unit/segment, quote/span nguyên văn, căn cứ lý do, PDF đúng trang và các trường
máy gợi ý. Actor được nêu trong nguồn không được coi là phòng chủ trì nội bộ.
OCR giữ nguyên cả lỗi chữ; không tự sửa text rồi tạo offset không có thật.

`prepare_e5_coverage_packet.py` từ chối nguồn khác hash, span sai, đề xuất trùng
hoặc chồng span task gold cũ, và không ghi đè output. Toàn bộ giá trị mới ghi
`human_confirmed=false`, `field_absences_confirmed=false`, `gold_unit` trống.
Gói này **chưa xác nhận semantic coverage đầy đủ trên toàn110 trang/24 docs**;
không được dùng nó như receipt đã hoàn tất E5. Screening theo cue/mục nội dung
không thay thế việc kiểm hết các nhiệm vụ trong nguồn.

Các file chính:

- `review.html`: xem theo đề xuất, mở PDF đúng trang.
- `proposals_PENDING.json`: trường và evidence, giữ pending.
- `summary.csv`: chỉ mục proposal/group/source.
- `document_screening.json`: inventory24 văn bản và phạm vi screening.
- `packet_manifest.json`: fingerprint inputs/spec/code ở thời điểm tạo.

Fingerprint manifest gói và từng artifact lưu ở
`evidence/e5_coverage_audits/20261216_visual_findings/packet_verification.json`.
29 file nguồn/gold/state theo dõi từ audit đầu không đổi hash; mọi proposal
có unit mapping, không trùng ID, không có xác nhận người được tạo.
Sau tạo gói, code bổ sung hai guard scope và mapping; audit gói thật đã kiểm
cả hai điều kiện và ghi rõ code hash trước/sau, không sửa receipt cũ.

4 test tổng hợp qua: literal/offset/mapping, nguồn bị sửa, duplicate, chồng
task gold, giữ hash và escape HTML. Không gọi fixture là bằng chứng nghiên cứu.

## Chốt nhãn và bước tiếp

Người dùng xem gói rồi chốt các ngoại lệ theo mã/nhóm, kèm quyết định rõ cho
các trường hợp chưa có nhãn phạm vi. Không diễn giải lệnh “làm gói” thành
phê duyệt giá trị nhãn; AGENTS.md yêu cầu gold cần con người xác nhận.
Khi chốt, phải tạo version gold mới riêng và giữ snapshot/provenance bản cũ;
chưa có acceptance script áp gói79 này, không import thẳng vào gold/state.

Sau nhãn cần hoàn tất kiểm độ phủ, chuẩn bị runner từ văn bản gốc và ghép
prediction-gold. Chưa phát hành metric E5. Người dùng chỉ tự chạy TRAIN;
Codex làm các bước máy còn lại khi đủ đầu vào.

## Giao diện phân luồng hiện có

Đã kiểm mã `apps/govdoc/frontend/src/main.jsx`: component `RoutingAdvice`
gọi API POST `/tasks/{id}/routing-suggestions`, hiển thị ứng viên/căn cứ và
cho cán bộ chọn đơn vị riêng từng công việc. Có bước trưởng phòng phân công
chuyên viên. Backend nghiệp vụ FastAPI/SQLite riêng với dữ liệu nghiên cứu.

Runtime hiện dùng classifier nhận diện cũ và routing embedding theo
`config/ai_runtime.json`; không tự coi structured field checkpoint mới đã
được nối vào ứng dụng. Phần tiếp cần kiểm luồng thật và quyết định adapter,
không xây lại toàn bộ màn hình hoặc sửa model nghiệp vụ chỉ vì điểm DEV.
Đây là kiểm mã/cấu hình, chưa có browser visual QA mới trong bước này.
