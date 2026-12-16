# AI cục bộ trong hệ thống vận hành

Triển khai ngày 07/12/2026 theo yêu cầu ưu tiên có kết quả thực nghiệm nhanh.
AI chạy trên CPU, không gọi Qwen hoặc dịch vụ suy luận bên ngoài. File nguồn,
CSV nhãn, split và dữ liệu vận hành cũ không bị thay thế.

**Cập nhật đánh giá cuối trên holdout:** TEST của bản 2 tầng epoch 2 đã được
đánh giá sau khi khóa cấu hình. Xem [PHOBERT_HELDOUT_TEST.md](PHOBERT_HELDOUT_TEST.md).
E1 TEST F1=0,5217; E2 oracle=0,8182 nhưng chưa loại được mẫu ngoài phạm vi.
Từ nay không dùng TEST này để chỉnh model rồi báo lại như kết quả độc lập.

## Các thành phần đang dùng

- Nhận diện: PhoBERT-base, fine-tune 2 tầng encoder cuối và classifier 3 lớp:
  không có nhiệm vụ (`0/0`), nhiệm vụ ngoài phạm vi cấp xã (`1/0`), nhiệm vụ
  thuộc cấp xã (`1/1`). Đây là nhận diện/phạm vi, chưa phải mô hình trích xuất
  đầy đủ trường và quan hệ nhiệm vụ.
- Tiền xử lý: `underthesea==6.8.4`, cùng cách tách từ khi train và suy luận.
  Đây là lựa chọn triển khai hiện tại; không khẳng định giống hoàn toàn bộ tách
  từ dùng tiền huấn luyện PhoBERT.
- Trường thông tin: trích đoạn nguyên nguồn, vị trí/khoảng ký tự, luật lấy chuỗi
  thời hạn/ngày và chủ thể được nêu. Sản phẩm chưa tự suy diễn. Người dùng kiểm
  tra, sửa hoặc bổ sung trước khi giao việc. Ngày giao việc cuối cùng có thể do
  người dùng quyết định, phải phân biệt với thời hạn nguyên văn.
- Phân luồng: `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`,
  cosine giữa nội dung từng công việc với tên/chức năng phòng. Chỉ dùng phòng có
  căn cứ và thời gian hiệu lực phù hợp. Không dùng chủ thể được nhắc trong nguồn
  làm đáp án phòng. Ngưỡng 0,35 và chênh lệch 0,05 là mặc định vận hành, chưa
  tối ưu/đánh giá trên routing gold; không phải xác suất hoặc kết quả E4.
- Người dùng xác nhận phòng, trưởng phòng giao chuyên viên, giữ lịch sử như cũ.

## Khởi động và sử dụng

Model và checkpoint đã có trên máy này. Chạy:

```powershell
.\.venv\Scripts\python.exe scripts\govdoc_web.py
```

Mở http://127.0.0.1:8765. Tiếp nhận văn bản mới rồi chọn **Đề xuất công việc**;
backend dùng PhoBERT để chọn các đoạn có nhiệm vụ thuộc cấp xã, sau đó tạo công
việc dự kiến cùng nguồn. Có thể thêm công việc bị bỏ sót hoặc hủy đề xuất sai.
Chọn công việc, **Tham khảo gợi ý đơn vị**, xem độ tương đồng/căn cứ, chọn phòng,
ghi ý kiến và chuyển xử lý. Gợi ý không tự giao việc.

`GET /api/ai/status` cho biết phương pháp hiện dùng, yêu cầu đăng nhập.
`config/ai_runtime.json` chỉ chứa cấu hình/path, không chứa dữ liệu công vụ.
Muốn dùng luật thay AI, đặt `detection: "rules"`, `routing: "keywords"` rồi khởi
động lại. Nếu đã bật AI mà model lỗi, API trả 503, không âm thầm chuyển sang luật.

Lần phân tích đầu tiên có thời gian nạp model. Runtime giữ một loại model tại
một thời điểm để giảm RAM, nên đổi giữa trích nhiệm vụ/phân luồng có thể phải nạp
lại. Các thao tác suy luận trong tiến trình được tuần tự hóa. Chưa có OCR/AI
worker nền hoặc tiến độ phần trăm trên UI. Hồ sơ đã phân tích được giữ nguyên;
không tự phân tích lại và tạo trùng công việc.

## Cài lại hoặc tái lập

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-ai.txt
.\.venv\Scripts\python.exe scripts\prepare_ai_models.py
.\.venv\Scripts\python.exe scripts\train_task_phobert.py --smoke
.\.venv\Scripts\python.exe scripts\train_task_phobert.py
```

Hai lệnh train tạo thư mục run riêng, không ghi đè. Smoke là kiểm tra phần mềm,
không là kết quả nghiên cứu và không được triển khai vào ứng dụng.

Để fine-tune toàn bộ PhoBERT thay vì chỉ 2 tầng cuối, dùng
`scripts\train_task_phobert.py --train-layers 12`. Tùy chọn này cập nhật cả
embedding, 12 tầng encoder và classifier. Vẫn chỉ dùng TRAIN để huấn luyện,
DEV để chọn checkpoint; không mở TEST. Batch/seed/epoch/ngưỡng được giữ nguyên
nếu không truyền tùy chọn khác. Kiểm tra RAM bằng lượt `--train-layers 12 --smoke`
trước; kết quả smoke không được báo cáo như kết quả nghiên cứu.

Sau run thật:

```powershell
.\.venv\Scripts\python.exe scripts\deploy_task_checkpoint.py --run <thu_muc_run>
.\.venv\Scripts\python.exe scripts\report_phobert_dev.py --run <thu_muc_run>
```

Cập nhật `checkpoint` trong `config/ai_runtime.json` theo đường dẫn model được
deploy trả về; khởi động lại backend. Không tự chọn model dựa trên TEST.

Tải model chỉ tải trọng số công khai theo revision pin, không upload dữ liệu.
Suy luận dùng `local_files_only=True`. Pin:

- PhoBERT: `01daacda68afe13d83023d16ec647239e344a1e6`.
- MiniLM: `e8f8c211226b894fcb81acc59f3b34ba3efd5f42`.

`models/pretrained/public_models_manifest.json` giữ SHA-256 các file model tải
về. `models/` và `results/` đã bị ignore; không commit model, nhãn hoặc prediction.

## Bằng chứng và giới hạn

Kết quả DEV và cấu hình: [PHOBERT_UNIT_DEV.md](PHOBERT_UNIT_DEV.md).
Test mô hình thật qua HTTP trên dữ liệu tổng hợp:

```powershell
.\.venv\Scripts\python.exe scripts\smoke_ai_pipeline.py
```

Smoke dùng DB tạm và tài liệu/đơn vị tổng hợp, không sửa dữ liệu vận hành thật.
Không lấy số công việc được máy đề xuất trong smoke làm độ chính xác nghiên cứu.
Đã kiểm tra cả model thật, API và frontend build; chưa xác minh UI bằng ảnh
desktop/mobile do giới hạn công cụ trình duyệt đã ghi nhận.

Kiểm tra cuối ngày 07/12/2026: 115 unittest đạt, `git diff --check` và Python
compile đạt. HTTP smoke model thật lần cuối hoàn tất khoảng 14,8 giây gồm nạp
model, dùng DB tạm; đây không phải benchmark tốc độ xử lý văn bản thực.

Phân tích ban đầu được lưu bất biến tại `analyses`, khác nội dung người dùng đã
sửa. POST gợi ý lưu snapshot kết quả, config hash và task version trong
`task_ai_suggestions`. Quyết định chuyển phòng có thể tham chiếu suggestion ID;
gợi ý cũ sau sửa công việc bị từ chối. GET gợi ý giữ tương thích, không lưu lịch sử.
DB được bổ sung bảng mới bằng `CREATE TABLE IF NOT EXISTS`, không xóa/migrate
lại bảng hoặc hồ sơ đang có.
