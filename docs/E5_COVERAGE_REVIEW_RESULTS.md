# Kiểm chứng review độ phủ E5 ngày17/12/2026

Đã kiểm state thực của tool desktop, không dùng cờ pending trong JSON đề
xuất ban đầu để suy tiến độ. Người duyệt `META01` đã lưu **79/79** ngoại lệ,
không còn đề xuất chờ rà: **giữ55, loại24**. Không yêu cầu rà lại79 mẫu.

## Quyết định đã lưu

| Nội dung | Số lượng |
|---|---:|
| Ngoại lệ đã rà | 79/79 |
| Task mới giữ lại | 55 |
| Trong đó phạm vi cấp xã | 50 |
| Ngoài phạm vi cấp xã | 5 |
| Đề xuất bị loại | 24 |
| Task cấp xã mới đã có phòng | 27 |
| Task cấp xã mới còn chờ phòng | 23 |

27 phòng đã chốt: KT7, HTDTMT10, VHXH8, NVTP2.5 task ngoài phạm vi giữ
`outside_scope`, không gán phòng nội bộ.23 task pending được giữ đúng trạng
thái chờ, không tự chuyển thành abstention hoặc lấy dự đoán máy làm gold.

Fields có nội dung trong55 task giữ: chủ thể40, thời hạn17, sản phẩm6,
vai trò0. Đây là số đếm nhãn đã lưu, không là điểm chất lượng mô hình.
Các trường vắng đã được xác nhận qua thao tác giữ của người dùng; không
điền lại từ mô hình hoặc sửa nhãn chỉ để tăng số trường có nội dung.

## Kiểm chứng

- Source/packet/config hashes khớp bindings của phiên desktop.
- Kiểm toàn bộ55 task giữ bằng validator: quote/trường/span, vai trò,
  deadline ISO, phạm vi và trạng thái phòng/căn cứ/thời điểm hợp lệ.
-80 giao dịch audit và80 backup hợp lệ, hash nối liên tục đến state hiện
  hành; có79 proposal ID và1 lần sửa quyết định đã lưu.
- Không có cặp task trùng nguyên nội dung trong cùng tài liệu, không có
  cặp quote nguồn chồng nhau trong tập61 cũ+55 mới.
-29 file nguồn/gold/state gốc từ audit đầu không đổi. Không sửa review state
  của người dùng, không tạo thêm thao tác người hoặc tự ghi vào gold.

State SHA-256:
`db14f10afaba95b676f3fb0d6c608c022fb5a59500e606aed650c3ed127aa3f0`.
Revision80; snapshot cùng working manifest và audit đã được lưu riêng.

Lệnh kiểm đã chạy:

```powershell
.\.venv\Scripts\python.exe scripts/review_e5_coverage.py --check
.\.venv\Scripts\python.exe evidence/e5_coverage_review_checks/20261217_reviewed/check_review.py
```

Bằng chứng ở `evidence/e5_coverage_review_checks/20261217_reviewed/`:

- `verification.json`: số đếm, hash/audit/backup và trùng lặp.
- `snapshot_state.json`, `snapshot_working_manifest.json`, `snapshot_audit.jsonl`.
- `kept_tasks_REVIEWED_NOT_MERGED_GOLD.json`:55 task giữ cùng reviewer/lý do.
- `routing_pending.csv`: đúng23 mục còn thiếu phòng.
- `routing_pending_MACHINE_SUGGESTIONS.json`: preview luật theo chức năng
  cho23 task đó;13 trường hợp có ứng viên được chọn,10 từ chối theo luật.
  Toàn bộ preview chưa được người xác nhận, không phải nhãn hoặc metric E4.

## Có thể tiếp tục đến đâu

Phần review79 ngoại lệ **đã hoàn tất**. Không bắt nhập lại fields, nhãn
phạm vi hoặc61 task cũ. Ghép về số đếm sẽ có116 task ứng viên, trong đó85
cấp xã,31 ngoài phạm vi; hiện chưa phát hành phiên gold ghép được nghiệm thu.

Để chấm E5 đúng đầy đủ task+field+phòng còn cần chốt23 phòng pending, hoàn
tất đối chiếu độ phủ toàn bộ tài liệu và pipeline/matching từ nguồn gốc.
79 lần review ngoại lệ không tự chứng minh đã rà semantic đủ110 trang;
audit này không đặt cờ `all_source_pages_checked` hoặc tự tạo xác nhận mới.

Tiếp tục tái dùng toàn bộ quyết định vừa lưu. Gợi ý máy chỉ hỗ trợ23 phòng
còn thiếu; không tự chọn hộ người dùng. Khi đủ, tạo phiên gold mới riêng,
giữ ID/provenance/mapping và bản61 cũ. Không cần train thêm.
