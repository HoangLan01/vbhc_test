# Workbench nhiệm vụ và phân luồng cục bộ

**Cập nhật theo xác nhận người dùng ngày 04/12/2026:** Ứng dụng nghiệp vụ cho
cán bộ đã được tách riêng khỏi workbench: frontend React, backend FastAPI,
DB vận hành và luồng giao/nhận công việc. Xem
[DOCUMENT_OPERATIONS.md](DOCUMENT_OPERATIONS.md). Lệnh `scripts/govdoc_web.py`
khởi động ứng dụng nghiệp vụ. Phần dưới chỉ mô tả công cụ nghiên cứu Tkinter.

Workbench tạo đề xuất từ text đã ingest, cho người dùng sửa nhiệm vụ và xem gợi ý
phòng theo chức năng. Mỗi nhiệm vụ có ID, segment nguồn, trường trích xuất, trạng
thái review và quyết định phân luồng độc lập. Đây là prototype local hỗ trợ công
việc; chưa phải dịch vụ GovDoc triển khai hoặc kết quả đánh giá E3–E5.

## Chạy

Tại root dự án:

```powershell
.\.venv\Scripts\python.exe scripts\task_workbench.py --reviewer-id ADJ02
```

Màn hình mở cho chọn một văn bản train/dev, tạo phiên đề xuất mới hoặc tiếp tục
phiên đã lưu. TEST không xuất hiện trong danh sách phát triển. Mặc định có đánh
dấu xem thử từ cấu hình phòng dự thảo; bỏ đánh dấu sẽ đọc `config/units.json`,
vốn hiện chưa có danh mục xác nhận nên công cụ báo chưa đủ cấu hình.

Một phiên mẫu đã được tạo, chưa có quyết định người dùng:

```powershell
.\.venv\Scripts\python.exe scripts\task_workbench.py --reviewer-id ADJ02 `
  --session data/annotations/task_workbench/20261202_103319_d07becc6
```

Phiên này lấy một văn bản DEV: 19 segment, 5 đề xuất máy. Đây không phải 5 nhiệm
vụ đã được người dùng xác nhận và không phải thước đo độ chính xác.

## Review nhiệm vụ

1. Chọn đề xuất ở danh sách nhiệm vụ. Cột trái hiển thị segment nguồn và ngữ cảnh;
   có thể chọn mọi segment trong văn bản hoặc mở bản nguồn đã snapshot.
2. Sửa nội dung, chủ thể được nêu, vai trò, thời hạn nguyên văn/ngày chuẩn và sản
   phẩm. Các trường chưa rõ để trống; ngày chuẩn hóa cần có chuỗi thời hạn gốc.
3. Nhập lý do rồi chọn `Lưu sửa` hoặc `Xác nhận trường`. Chỉ trạng thái reviewed
   mới được tạo gợi ý phòng. Việc xác nhận không tự cập nhật `tasks_gold.csv`.
4. Máy bỏ sót: chọn đoạn nguồn rồi `Thêm từ nguồn`; sửa đề xuất và xác nhận sau.
5. Tách: trong ô nội dung, mỗi dòng là một nhiệm vụ, rồi bấm `Tách`. Mỗi nhiệm
   vụ con có ID mới, trường phụ để trống để xác nhận lại; task cha còn lưu ở trạng
   thái superseded và `derived_from` ghi liên kết cha.
6. Gộp: Ctrl+click chọn ít nhất hai task, bấm `Gộp các mục chọn`, kiểm tra nội dung
   ghép. Nhiệm vụ mới có ID mới và union các segment nguồn; các task cha không bị xóa.
7. `Loại đề xuất` đánh dấu deleted, vẫn giữ artifact và backup để truy vết.

Các segment nguồn có thể nhập ở ô mapping bằng dấu `;`, chỉ chấp nhận segment
trong đúng văn bản của phiên. Sửa nội dung hoặc mapping sẽ hủy gợi ý/quyết định
phân luồng cũ của bản đang làm, yêu cầu tạo lại; lịch sử vẫn còn trong backup.

## Gợi ý phòng

Sau xác nhận trường, nhập thời điểm phân luồng nếu có căn cứ rồi `Tạo gợi ý phòng`.
Công cụ chấm điểm từ khóa chức năng theo từng task, hiển thị từ khóa khớp và
căn cứ điều/mục từ cấu hình. Điểm là số cụm khớp, không phải xác suất.

Chọn mã phòng để ghi nhận, hoặc để trống để từ chối. Lý do/người duyệt bắt buộc.
Không suy phòng cuối từ source_actor. Trùng điểm hoặc không có từ khóa sẽ abstain.

`config/units_DRAFT_REVIEW.json` mô tả 4 đơn vị theo tài liệu người dùng cung cấp:
Kinh tế; Nội vụ – Tư pháp; Hạ tầng – Đô thị và Môi trường; Văn phòng HĐND và UBND.
Giữ hash file chức năng và căn cứ điều/mục. Hiện còn thiếu Văn hóa – Xã hội,
chưa xác nhận số/ngày/hiệu lực văn bản. Vì vậy:

- Mọi đề xuất từ cấu hình này mang `preview_only=true` và `abstain=true` ở bước
  đề xuất chính thức, dù vẫn hiển thị ứng viên để xem xét.
- Người dùng chọn phòng chỉ lưu `provisional_unit`, `final_unit` để trống.
- Không dùng lựa chọn tạm để tính metric phân luồng hoặc coi là quyết định công vụ.
- Không thay `config/units.json`. Muốn dùng chính thức cần cấu hình xác nhận đầy
  đủ, confirmed_by, khoảng valid_from/valid_to và file căn cứ đúng hash; tạo phiên
  mới với cấu hình đã xác nhận. Thiếu thời điểm áp dụng vẫn chỉ là xem thử.

## Lưu và provenance

Mỗi phiên ở `data/annotations/task_workbench/<session>/` có:

- `source_segments.csv`, bản sao PDF/DOCX gốc: giữ source location/ID.
- `predictions.json`: đề xuất ban đầu, không sửa theo review.
- `units_snapshot.json`, `session_manifest.json`: cấu hình, phiên bản extractor,
  hash nguồn, hash mã, split và thời gian.
- `review.json`: task hiện hành, tombstone, liên kết tách/gộp, lý do review và
  journal. Mỗi thay đổi ghi atomic, backup bản trước và audit ID/trạng thái/hash.
- `export_*.json`: xuất phiên làm việc gồm các task hoạt động và trạng thái của
  chúng, có thể còn mục chưa duyệt; luôn mang WORKBENCH_EXPORT_NOT_GOLD.

Field evidence của trường lấy tự động lưu segment ID và khoảng ký tự trong text
segment. Sửa thành diễn giải không khớp nguyên văn không được ngụy tạo exact span;
mapping nguồn và lý do người duyệt vẫn được giữ. Deadline ISO chỉ chuẩn hóa ngày
có đủ ngày/tháng/năm, không suy năm từ tên file hoặc đổi ngày thành thời hạn khác.

## Giới hạn và adapter

Extractor hiện là luật cục bộ mới, không gọi API và không dùng trọng số PhoBERT.
Có thể bỏ sót nhiệm vụ, nhận nhầm viện dẫn hoặc sai ngày/chủ thể/sản phẩm. Trường
deliverable ban đầu chỉ là cụm được nhắc đến, cần xác nhận đó là sản phẩm yêu cầu.
Không tự ghép chủ thể/thời hạn từ unit ở xa; xem ngữ cảnh để review. Bộ phận tách
câu hiện theo dấu chấm phẩy/xuống dòng, nên người dùng có thể phải tách/gộp lại.

Interface `propose(segments)` và cấu trúc fields/evidence tách khỏi Session và GUI;
sau này có thể thay bằng PhoBERT adapter, giữ nguyên workflow review/routing.
Không sao chép code GovDoc; áp dụng pattern prediction–decision–audit theo task.
Đề xuất/thao tác thực tế chưa phải gold nghiên cứu. Chưa có metric trích xuất hoặc
phân luồng. Không đọc nhãn TEST hoặc thay baseline E1/E2 đã khóa.
