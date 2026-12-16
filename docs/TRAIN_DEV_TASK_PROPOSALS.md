# Đề xuất nhiệm vụ TRAIN/DEV đã điền sẵn

Ngày 09/12/2026 người dùng chọn **TRAIN/DEV trước, giữ holdout độc lập** và
cho phép máy tạo draft để giảm nhập tay. Đã xử lý 287 TRAIN + 36 DEV đã approved,
323 unit thuộc 67 tài liệu. Đây là các unit đã lấy mẫu, chưa phải gold đủ
toàn bộ nội dung 67 tài liệu.

Lô làm việc hiện hành:

```text
data/annotations/task_proposals_train_dev/20261209_140614_732214_7e523a/
```

Máy tạo 272 đề xuất bằng luật cục bộ có span, không gọi API hoặc dùng Qwen.
Lọc hàng đợi chính theo nhãn unit người đã approved:

- **162 đề xuất từ 116 unit dương** được đưa vào hàng đợi kiểm tra task.
- **207 unit âm** được tái dùng từ gold unit cũ, không bắt nhập lại F5.
- 110 đề xuất luật mâu thuẫn với 85 unit âm được giữ trong bảng xung đột,
  không đưa vào hàng đợi chính và không tự sửa gold. Đây là quyết định lọc
  theo nhãn người có sẵn, không phải một lượt người duyệt task mới.
- 20 unit dương mà luật không bắt được vẫn có seed nguyên văn toàn unit để
  người tách/chốt; seed không được xem là một task đúng đã xác nhận.

Trong hàng đợi chính: 162 trích dẫn/nội dung, 7 chủ thể, 12 thời hạn nguyên
văn (8 ngày ISO), 42 cụm sản phẩm được điền bằng luật. Trường trống chỉ có
nghĩa chưa trích ra, không chứng minh nguồn không nêu. Vai trò chủ thể còn
trống. Cụm sản phẩm chỉ là mention, chưa chắc là sản phẩm được yêu cầu.
Phạm vi từng task được điền từ nhãn unit như một gợi ý yếu; unit có nhiều
task thì phạm vi có thể khác nhau. Mọi ô đó cần người kiểm tra.

## Mở màn hình đã điền sẵn

```powershell
.\.venv\Scripts\python.exe scripts\propose_train_dev_tasks.py `
  --review-batch data/annotations/task_proposals_train_dev/20261209_140614_732214_7e523a `
  --reviewer-id META01
```

Màn hình tự chọn unit còn chờ và mở đề xuất đầu tiên, hiện sẵn các trường,
nguồn chữ và PDF. Nhãn unit cũ được hiển thị để tham chiếu. Tab QC holdout
được ẩn; đây là màn hình hỗ trợ gán task TRAIN/DEV, không phải holdout.

1. Kiểm tra từng đề xuất và bằng chứng nguồn; sửa hoặc loại nếu sai.
2. Điền/bổ sung trường còn thiếu bằng chọn chữ nguồn. Có thể tách/gộp task.
3. **Lưu NV** xác nhận task hiện tại và chuyển đề xuất chờ kế tiếp trong
   cùng unit. **Xong đoạn & tiếp** lưu task hiện tại nếu còn là đề xuất rồi
   chỉ chốt unit khi mọi task đã được kiểm tra. Không tự duyệt các task khác.
4. **Xuất nhãn/task draft** xuất phần người đã duyệt, mapping và unit labels
   theo một phiên bản mới; không bắt nhập lại dữ liệu đã kiểm tra.

Chưa nhập sẵn reviewer hoặc approved cho task máy. Các unit âm tái dùng có
thông tin approval của nguồn gold cũ, không mạo danh reviewer mới. Sau khi
kiểm tra mới ghi reviewer thực và status `reviewed_draft`; chưa tự tạo
`tasks_gold.csv` hoặc tính điểm E3/E4/E5.

## File và kiểm tra

- `primary_task_proposals.csv`: 162 đề xuất chính đã điền trường.
- `machine_proposals.csv`/`.json`: toàn bộ 272 đề xuất gốc, bất biến.
- `rule_gold_conflicts.csv`: 110 đề xuất bị loại khỏi hàng đợi theo nhãn âm cũ.
- `unit_coverage.csv`: độ phủ toàn bộ 323 unit và nguồn seed/xung đột.
- `batch_manifest.json`, `completion.json`: scope, phương pháp, source/output
  hashes và xác nhận chạy xong. Có bản mã `proposal_source.py` khớp hash mã
  tạo lô và `rule_source.py` để truy vết luật trích xuất.
- `review_workbench/`: snapshot nguồn, state người, backup/audit và exports.

```powershell
.\.venv\Scripts\python.exe scripts\propose_train_dev_tasks.py `
  --review-batch data/annotations/task_proposals_train_dev/20261209_140614_732214_7e523a `
  --check
```

Chạy script không tham số tạo lô máy mới có version, không ghi đè lô đã
duyệt. Chỉ `--check` phải có `--review-batch`, không tạo dữ liệu mới.

Mọi trường nguyên văn đã điền đều được kiểm tra với span nguồn; không tự
suy cơ quan xử lý nội bộ, deadline thiếu năm hoặc dữ liệu ngoài nguồn.
Đây là pre-annotation bằng luật và seed nhãn unit, không phải kết quả trích
xuất bằng PhoBERT token/span model. Không coi nhãn máy là gold hoặc dùng
hai người cùng xem đề xuất này để báo agreement độc lập như blind A/B.

27 test liên quan qua (5 đề xuất mới, 14 annotation holdout, 8 workbench
cũ). Đã kiểm tra khởi tạo GUI trên fixture tổng hợp có trường điền sẵn và
luồng xác nhận task/chốt unit; không dùng tự động hóa duyệt dữ liệu thật.
15 file mốc holdout/gold/split đã kiểm tra giữ nguyên hash; nguồn TRAIN/DEV
và bộ 287 cũng giữ nguyên. Không chạy đề xuất trên TEST hoặc holdout.
Tác vụ người đang làm trong cửa sổ holdout được giữ riêng, không đổi sang
lô máy hoặc nhập nhãn máy vào phiên đó.
