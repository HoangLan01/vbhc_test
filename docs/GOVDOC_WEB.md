# Hệ thống web theo workflow GovDoc

Ứng dụng hiện hành là hệ thống nghiệp vụ cho cán bộ: **frontend React/Vite,
backend FastAPI/SQLite**, độc lập với công cụ nghiên cứu/gán nhãn.

Hướng dẫn chính: [DOCUMENT_OPERATIONS.md](DOCUMENT_OPERATIONS.md).

Chạy tại root bằng PowerShell:

```powershell
.\.venv\Scripts\python.exe scripts\govdoc_web.py
```

Mở http://127.0.0.1:8765. Quản trị tạo cơ cấu đơn vị và tài khoản; văn thư tiếp
nhận văn bản, lập công việc, chuyển phòng; trưởng phòng phân công chuyên viên;
chuyên viên xử lý và báo cáo hoàn thành để nghiệm thu.

Prototype web review trước đây được giữ tại `scripts/task_review_web.py` và
`web/`, chỉ phục vụ công việc nghiên cứu cũ. Ứng dụng vận hành không dùng chung
Session/CSV/split/gold với prototype đó.
