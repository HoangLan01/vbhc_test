# Tool chốt metadata cho 24 văn bản holdout

Chạy tại root dự án bằng PowerShell:

```powershell
.\.venv\Scripts\python.exe scripts\review_holdout_metadata.py
```

Không cần nhập đường dẫn dài. Tool mặc định mở đúng
`holdout_metadata_gui_recovered.csv` trong lô refresh `20261207_074912_493f94d5`,
đối chiếu danh sách với reservation và kiểm tra SHA-256 nguồn trước khi mở.

## Thao tác

1. Nhập mã người duyệt thực của mình một lần ở tab **Chốt nhanh**.
2. Xem PDF bên cạnh; dùng trang trước/sau, nút +/− hoặc **Mở bản gốc** nếu cần.
3. Nhập ngày theo `DD/MM/YYYY` hoặc `YYYY-MM-DD`. **Dùng ngày gợi ý** chỉ điền
   vào ô ngày, chưa xác nhận đó là ngày đúng. Cần đối chiếu ngày ban hành trên
   bản gốc, tránh lấy ngày của văn bản được dẫn chiếu trong nội dung.
4. Tab **Thông tin đã có** giữ family, nguồn, quyền sử dụng, truy cập, ẩn danh
   và loại văn bản; chỉ sửa khi có căn cứ. Ghi chú nếu cần.
5. Đánh dấu **Đã đối chiếu ngày và metadata với bản gốc**.
6. Chọn **Chốt và tiếp**. Tool lưu `approved` rồi chuyển tới văn bản chưa chốt
   tiếp theo. Lần mở sau tiếp tục từ hàng chưa chốt đầu tiên.

**Lưu nháp** lưu thông tin đang nhập ở trạng thái `needs_review`; không bắt
buộc đủ ngày/người duyệt như khi chốt. Khi chuyển hàng hoặc đóng cửa sổ mà có
chỉnh sửa chưa lưu, tool hỏi lưu nháp, bỏ phần chưa lưu hoặc hủy thao tác.
Không tự apply vào manifest chính, không tạo gold nhiệm vụ hoặc xác nhận cuối
cùng việc chống gần trùng/độc lập của holdout.

Phím tắt:

| Phím | Thao tác |
|---|---|
| F2 | Điền ngày gợi ý vào ô ngày |
| Ctrl+Enter | Chốt và sang hàng chưa chốt |
| Ctrl+S | Lưu nháp |
| PgUp / PgDn | Chuyển văn bản trước / sau |

## Lưu và bảo vệ dữ liệu

Chỉ file recovered đang mở được cập nhật. Manifest chính, biểu review metadata
toàn corpus, gold, split và reservation không bị sửa. Các cột không sửa và các
hàng khác được giữ nguyên. Không được sửa ID, filename hoặc hash qua tool.

Mỗi lần lưu tạo bản sao toàn bộ CSV trước thay đổi tại `metadata_tool_backups/`
trong thư mục lô, kiểm tra hash rồi ghi atomic. Nhật ký `metadata_tool_audit.jsonl`
chỉ có ID, người duyệt, hành động, mốc ghi và hash; không chép toàn văn, căn cứ
quyền dùng hoặc ghi chú vào audit. File gốc khác hash sẽ chặn chốt metadata.

Tool dùng cùng cơ chế lock với GUI metadata cũ. Nếu CSV đã được sửa bên ngoài,
tool từ chối ghi đè và yêu cầu đóng/mở lại. Không tự xóa lock còn sót; chỉ dùng
`--force-unlock` khi chắc chắn không còn cửa sổ tool đang mở.

Kiểm tra tiến độ mà không ghi file:

```powershell
.\.venv\Scripts\python.exe scripts\review_holdout_metadata.py --check
```

Có thể chỉ định `--reviewer-id` là mã thực của người duyệt hoặc `--input` là
biểu khác trong cùng lô, nhưng danh sách và hash vẫn phải khớp reservation.

## Kiểm chứng

Đã kiểm thử dữ liệu tổng hợp cho ngày lịch hợp lệ, điều kiện chốt, giữ metadata
cũ, backup mỗi lần lưu, đọc lại phiên, khóa đồng thời, sửa từ bên ngoài và nguồn
sai hash. Đã quan sát cửa sổ thật: danh sách văn bản, PDF, các tab, ô ngày, nút
gợi ý/chốt và tiến độ xuất hiện. Không dùng automation duyệt metadata thật.

Trước bàn giao, lô thật vẫn 24 hàng, 0 approved, 0 ngày xác nhận và 13 gợi ý.
Việc chốt metadata phải do người dùng thực sự đối chiếu; tool không tự suy ra
ngày hoặc nhân danh người duyệt.
