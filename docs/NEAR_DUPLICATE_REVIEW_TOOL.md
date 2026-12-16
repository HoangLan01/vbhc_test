# Tool chốt cặp gần trùng

Mở tại root dự án bằng PowerShell:

```powershell
.\.venv\Scripts\python.exe scripts\review_near_duplicates.py
```

Mặc định đúng lô `20261207_074912_493f94d5`, đủ 20 cặp ban đầu. Không chọn lại
lô hoặc dùng AI chốt thay người duyệt. Hai bản PDF được xem cạnh nhau, mỗi bản
có nút chuyển trang, phóng to/thu nhỏ, cuộn và mở bản gốc.

## Cách duyệt

1. Nhập mã người duyệt thực của mình một lần.
2. Đối chiếu cả hai bản gốc, đọc phần nội dung cốt lõi và thông tin số/ngày.
3. Chọn **Cùng nhóm (F5)** nếu là bản trùng, bản sửa/các đợt hoặc chung nội
   dung cốt lõi cần giữ cùng tập để tránh rò rỉ. Chọn **Khác nhóm (F6)** nếu
   chỉ giống thể thức và nội dung nghiệp vụ độc lập. Điểm giống máy tính chỉ
   là tín hiệu chọn cặp, không phải căn cứ quyết định cuối cùng.
4. Chọn lý do có sẵn trong ô thả xuống hoặc nhập lý do cụ thể. Người duyệt
   chịu trách nhiệm lựa chọn lý do phù hợp với bản gốc.
5. Đánh dấu **Đã đối chiếu cả hai bản gốc và xác nhận quyết định nhóm**.
6. Bấm **Chốt và tiếp (Ctrl+Enter)**.

**Cần xem lại (F7)** và **Lưu nháp (Ctrl+S)** giữ hàng trong danh sách chưa
chốt. Lưu nháp giữ lựa chọn đang sửa nhưng không tính là đã duyệt; nếu sửa
một cặp đã chốt rồi lưu nháp, cặp đó trở lại chờ duyệt. Có hỏi lưu nháp/bỏ
thay đổi/hủy khi chuyển cặp hoặc đóng cửa sổ với thay đổi chưa lưu.

`PgUp`/`PgDn` chuyển cặp. Nút **Tới cặp chưa chốt** và lần mở tool tiếp theo
đều tìm cặp còn chờ duyệt. Có thể quay lại sửa cặp đã chốt với backup mới.

Nhãn **GIỮ RIÊNG HOLDOUT** nhận diện 24 tài liệu dự kiến holdout. Node
`EXPOSURE_...` giữ nguyên identity riêng, nhưng xem file gốc trong manifest
qua hash duy nhất; giao diện ghi rõ đây là tài liệu từng được AI xử lý.
Tool không gọi mô hình hoặc gửi dữ liệu ra ngoài.

## File được lưu và bảo vệ

- Khi mở GUI lần đầu, tạo `near_duplicate_decisions.csv` với lựa chọn trống.
  Mỗi hàng giữ nguyên cặp, điểm và hash nguồn; bổ sung quyết định, trạng thái,
  người duyệt, lý do, xác nhận nguồn và thời gian.
- `same_group` đã chốt có `review_status=accepted`; `different_group` đã chốt
  có `review_status=different`. Hàng nháp/cần xem lại có `needs_review`.
- Khóa phiên ghi để tránh hai tool ghi đồng thời. Mỗi lần lưu có backup tại
  `near_duplicate_backups/`, kiểm tra hash và ghi atomic; nhật ký ở
  `near_duplicate_audit.jsonl` chỉ giữ identity/quyết định/hash, không sao chép
  toàn văn, lý do hoặc căn cứ quyền sử dụng.
- Nguồn PDF sai hash/thiếu file sẽ chặn chốt cặp liên quan, nhưng vẫn cho
  lưu nháp và duyệt các cặp khác. Metadata hoặc biểu bị sửa trong lúc mở sẽ
  chặn lưu và yêu cầu mở lại.
- Chặn **khác nhóm** nếu hai file trùng SHA-256 hoặc đã nối cùng nhóm qua
  chuỗi quyết định người duyệt. Chỉ các quyết định đã chốt tham gia kiểm tra
  chuỗi; nháp không được coi là quyết định cuối.

Không sửa `near_duplicate_review.csv` (snapshot khóa hash), metadata đã chốt,
manifest chính, gold, split, partition hoặc reservation. Quyết định mâu thuẫn
với family hiện có được đếm là **Family cần đối soát**; không tự thay family.
Hoàn tất các cặp vẫn cần bước đối soát nhóm, áp dụng metadata và khóa holdout
riêng, cùng gold/QC và khóa mô hình trước khi đánh giá.

## Kiểm tra không ghi file

```powershell
.\.venv\Scripts\python.exe scripts\review_near_duplicates.py --check
```

Lệnh kiểm tra danh sách và hash nguồn, quyết định đã lưu, chuỗi cùng/khác nhóm
và số còn chờ. Không tạo biểu/backup/lock. `--batch` cho phép mở lô khác trong
thư mục chuẩn nếu khớp reservation. Chỉ dùng `--force-unlock` khi chắc chắn
không còn tool cũ đang mở.

Kiểm tra trực tiếp ngày 08/12/2026: 20 cặp, 11 cặp liên quan holdout; hai node
exposure có bản gốc khớp hash. Cặp số 20 thiếu cả hai nguồn, nằm ngoài holdout;
cần khôi phục nguồn rồi mới chốt được cặp này. Không tự duyệt hoặc bỏ cặp.

## Kiểm thử

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_near_duplicate_tool.py -v
```

Fixture tổng hợp kiểm tra điều kiện chốt, lưu nháp, backup, reload, audit,
bảo toàn snapshot/metadata, khóa đồng thời, sửa bên ngoài, nguồn thiếu/sai
hash, node exposure và mâu thuẫn cùng/khác nhóm trực tiếp hoặc bắc cầu.

Ngày 08/12/2026: 14 test của tool mới và 14 test metadata/refresh liên quan
đều qua. Đã quan sát GUI bằng dữ liệu PDF tổng hợp: hai bản xem trước, chọn
lý do, chọn cùng nhóm, xác nhận nguồn, chốt và tự sang cặp tiếp theo; chuyển
trang bên A không đổi trang bên B. Đã kiểm tra lại kích thước bản xem trước
ngay lần mở đầu. Kiểm tra lô thật ở chế độ chỉ đọc không sửa metadata/gold/split.
