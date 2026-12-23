# Hệ thống vận hành văn bản và công việc

Ngày cập nhật: 04/12/2026, theo xác nhận của người dùng: xây frontend/backend
để cán bộ sử dụng theo workflow GovDoc. Ứng dụng nghiệp vụ độc lập với công cụ
gán nhãn và đánh giá nghiên cứu.

**Cập nhật 07/12/2026:** Đã bật PhoBERT fine-tune một phần cho nhận diện/phạm
vi cấp xã và embedding cho gợi ý phòng, chạy CPU cục bộ. Trích xuất trường vẫn
dùng luật có nguồn. Xem [AI_PIPELINE.md](AI_PIPELINE.md) và
[PHOBERT_UNIT_DEV.md](PHOBERT_UNIT_DEV.md) trước khi mô tả AI/kết quả nghiên cứu.

## Cấu trúc và khởi động

- `apps/govdoc/frontend/`: React 19 + Vite, gồm Tổng quan, Văn bản đến, Theo dõi
  công việc, Cơ cấu đơn vị và Người dùng.
- `apps/govdoc/backend/govdoc_api.py`: FastAPI, xác thực, API nghiệp vụ và quyền.
- `apps/govdoc/backend/services.py`: đọc PDF/DOCX/TXT, OCR cục bộ và đề xuất công việc.
- `data/operational/operations.sqlite3`: cơ sở dữ liệu vận hành độc lập.
- `data/operational/documents/`: tài liệu đính kèm. Toàn bộ dữ liệu vận hành đã
  được ignore trong Git.

PowerShell tại root, cài phụ thuộc và build frontend lần đầu:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-web.txt
npm.cmd --prefix apps/govdoc/frontend install
npm.cmd --prefix apps/govdoc/frontend run build
.\.venv\Scripts\python.exe scripts\govdoc_web.py
```

Mở **http://127.0.0.1:8765**. Người dùng tự đặt tài khoản quản trị đầu tiên; không
có tài khoản hoặc mật khẩu mặc định. Các phụ thuộc và frontend đã được cài/build
trong phiên triển khai này, nên hiện chỉ cần chạy lệnh Python cuối.

Phát triển riêng frontend/backend: chạy backend như trên, sau đó ở terminal khác:

```powershell
npm.cmd --prefix apps/govdoc/frontend run dev
```

Frontend dev tại **http://127.0.0.1:5173**, proxy `/api` về backend cổng 8765.
Sau sửa frontend cần build lại để dùng bản được backend phục vụ tại cổng 8765.
Backend có API docs tại `/api/docs`, health tại `/api/health`.

Có thể đổi cổng backend bằng `--port` và chọn thư mục dữ liệu khác bằng
`--data-dir <đường_dẫn>`. Dừng máy chủ bằng Ctrl+C. Không dùng thư mục nghiên
cứu làm thư mục dữ liệu vận hành.

## Sử dụng cho nghiệp vụ

1. **Quản trị** khai báo cơ cấu đơn vị và cấp tài khoản trong mục **Người dùng**.
   Chọn **Văn thư phòng** và đúng **Đơn vị công tác** cho người tiếp nhận của phòng.
2. **Văn thư cơ quan** tiếp nhận PDF/DOCX/TXT, ghi trích yếu, số ký hiệu, cơ quan ban
   hành, ngày và độ khẩn. Khi cần, bật OCR cho PDF scan.
3. **Lập công việc:** đọc bản gốc, tạo một hoặc nhiều công việc với nội dung,
   hạn xử lý và kết quả cần có. Có thể yêu cầu máy đề xuất công việc, rồi sửa
   danh sách trước khi giao. Không có bước gán nhãn dữ liệu.
4. **Chuyển phòng:** người có quyền chọn đơn vị chủ trì cho từng công việc,
   ghi ý kiến và chuyển xử lý. Mỗi công việc được chuyển độc lập.
5. **Văn thư phòng** mở **Xem nhiệm vụ chờ nhận**, xem nguồn và bấm **Xác nhận nhận
   nhiệm vụ**. Trưởng phòng sau đó phân công chuyên viên cùng phòng. Nếu phòng
   chưa có văn thư hoạt động, nhiệm vụ chuyển thẳng sang **Chờ phân công**.
6. **Chuyên viên:** xem công việc được giao và toàn văn tài liệu liên quan;
   bắt đầu xử lý, ghi kết quả và báo cáo hoàn thành.
7. **Nghiệm thu:** trưởng phòng/văn thư/quản trị nghiệm thu hoặc yêu cầu bổ sung.
   Chuyên viên không tự nghiệm thu công việc của mình.
8. **Theo dõi:** tìm văn bản/công việc, lọc trạng thái, xem tổng quan, hạn xử lý
   và lịch sử giao/nhận/nghiệm thu.

Giao việc thủ công hoạt động theo cơ cấu do quản trị khai báo và quyết định
người dùng, không chờ hoàn thành dataset hay huấn luyện mô hình. Trường hạn xử
lý do người giao quyết định, tách với thời hạn nguyên văn được nêu trong nguồn.

Gợi ý phòng là tùy chọn: bản cập nhật AI dùng cosine embedding giữa nhiệm vụ
và chức năng đơn vị; cấu hình luật cũ vẫn có thể chọn rõ. Chỉ dùng đơn vị có
căn cứ và ngày hiệu lực phù hợp. Thiếu căn cứ, điểm thấp hoặc các ứng viên quá
gần nhau thì không đề xuất một phòng duy nhất. Ngưỡng hiện là mặc định vận hành,
chưa được đánh giá trên routing gold. Chọn gợi ý chưa tự chuyển công việc;
người dùng vẫn chọn phòng và ghi ý kiến chuyển. Không suy phòng từ tên chủ thể.

## Quyền truy cập và vòng đời

| Vai trò | Quyền nghiệp vụ |
|---|---|
| Quản trị | Cơ cấu đơn vị, cấp tài khoản và toàn bộ nghiệp vụ văn thư |
| Văn thư cơ quan | Tiếp nhận văn bản, lập/sửa công việc chờ giao, chuyển phòng, theo dõi, thu hồi/hủy, nghiệm thu |
| Văn thư phòng | Xem nhiệm vụ và nguồn thuộc phòng mình, xác nhận nhận và theo dõi |
| Trưởng phòng | Công việc thuộc phòng mình; phân công chuyên viên cùng phòng, theo dõi, nghiệm thu/yêu cầu bổ sung |
| Chuyên viên | Chỉ công việc được giao cho mình; bắt đầu xử lý và báo cáo hoàn thành |

Phòng/chuyên viên được xem toàn văn nguồn nếu được xem ít nhất một công việc
thuộc văn bản. API chi tiết và lịch sử vẫn lọc các công việc khác theo quyền.

Nhiệm vụ mới gửi tới phòng có văn thư hoạt động đi qua **Chờ văn thư phòng
nhận** trước **Chờ phân công**. Lịch sử ghi tài khoản và giờ nhận. Công việc
đã gửi theo luồng trước đó tiếp tục từ trạng thái hiện tại.

```text
Chờ giao đơn vị → Chờ phân công → Đã giao chuyên viên → Đang xử lý
                                                        ↓
                                                 Chờ nghiệm thu
                                                  ↙          ↘
                                             Cần bổ sung    Hoàn thành
                                                  ↓
                                             Đang xử lý
```

Nội dung đã giao phải được thu hồi trước khi sửa. Thu hồi xóa phân công hiện
hành và thu hồi quyền phòng/chuyên viên cũ, giữ lịch sử. Hủy công việc giữ bản
ghi và lịch sử. Version được kiểm tra trong transaction để từ chối ghi đè cũ.

## Dữ liệu và phạm vi triển khai

Request: React → API cùng origin → xác thực cookie/CSRF/quyền → SQLite + kho
tài liệu cục bộ → phản hồi theo phạm vi được phép xem. File gốc được phục vụ
qua endpoint có xác thực, không mount công khai thư mục dữ liệu. Nguồn được
kiểm tra SHA-256 khi mở. Nhật ký nghiệp vụ lưu actor, thời gian, ý kiến và hành
động; DB có trigger cấm UPDATE/DELETE nhật ký qua ứng dụng.

Luồng nghiệp vụ mặc định không import `workflow.py`, `task_workbench_core.py`,
không đọc corpus, split hoặc nhãn nghiên cứu. Khởi tạo được trên thư mục trống. Phiên cũ và dữ liệu
nghiên cứu được giữ nguyên, không tự nhập vào ứng dụng vận hành.

Đề xuất tự động hiện dùng PhoBERT nhận diện kết hợp luật trích trường theo cấu
hình `config/ai_runtime.json`. Kết quả máy được lưu riêng trong bảng `analyses`,
không bị sửa theo nội dung người dùng điều chỉnh. Không gọi Qwen, API/LLM/cloud.

Bản thử ngày17/12/2026 chọn riêng bằng `--pipeline research`: adapter nạp
helper suy luận/đọc PDF của nghiên cứu, dùng extractor structured và routing
hybrid. Không đọc corpus/gold/split; dữ liệu vận hành thử ở thư mục riêng.
Xem [RESEARCH_PIPELINE_APP.md](RESEARCH_PIPELINE_APP.md) và launcher
`Mo_App_Pipeline_Moi.cmd`. Lệnh mặc định vẫn dùng cấu hình cũ.

Đây là phiên bản chạy localhost. Mật khẩu băm scrypt, cookie HttpOnly và
SameSite=Strict, CSRF, giới hạn đăng nhập sai, hết hạn phiên sau 8 giờ. Chưa
triển khai LAN/Internet, HTTPS, SSO, đổi/reset mật khẩu, khóa tài khoản qua UI,
thông báo, chữ ký số, file kết quả đính kèm hoặc OCR nền. Không coi là hệ thống
công vụ đã nghiệm thu; cần hoàn thiện vận hành khi chốt môi trường triển khai.
Sao lưu DB và thư mục documents cùng nhau khi dừng máy chủ.

## Kiểm chứng

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_document_operations.py -v
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
npm.cmd --prefix apps/govdoc/frontend run build
```

Đã chạy 9 kiểm thử nghiệp vụ mới với dữ liệu tổng hợp trong thư mục tạm;
toàn bộ 104 unittest đạt, frontend build thành công. Kiểm thử bao gồm khởi tạo
không cần dữ liệu nghiên cứu, đăng nhập/CSRF, nhiều phòng/nhiều công việc trong
một văn bản, toàn văn nguồn theo quyền, giao/thu hồi/hủy, nghiệm thu, ghi cạnh
tranh, lưu bền, hash nguồn và gợi ý phòng không tự phân công.

Chưa xác minh giao diện bằng ảnh desktop/mobile vì công cụ điều khiển trình
duyệt trước đó không khả dụng. Các test phần mềm không phải số đo nghiên cứu.

Prototype web phục vụ review trước đó được giữ ở `scripts/task_review_web.py`
và `web/` để bảo toàn công việc đã làm. Lệnh `scripts/govdoc_web.py` nay chỉ mở
ứng dụng nghiệp vụ React/FastAPI mới.
