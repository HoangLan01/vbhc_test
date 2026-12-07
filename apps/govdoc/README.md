# Ứng dụng điều hành văn bản

- `frontend/`: React + Vite, giao diện cho văn thư, phòng và chuyên viên.
- `backend/`: FastAPI + SQLite, API và xử lý nghiệp vụ.
- Dữ liệu: `data/operational/`, độc lập với dữ liệu nghiên cứu.

Tại root repo, chạy `.\.venv\Scripts\python.exe scripts\govdoc_web.py`, rồi mở
http://127.0.0.1:8765. Frontend đã build; sau thay đổi UI cần chạy
`npm.cmd --prefix apps/govdoc/frontend run build`.

Hướng dẫn đầy đủ: [DOCUMENT_OPERATIONS.md](../../docs/DOCUMENT_OPERATIONS.md).
