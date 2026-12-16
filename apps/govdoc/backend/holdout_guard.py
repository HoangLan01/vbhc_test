"""Giữ riêng tài liệu dự kiến holdout khỏi phát triển mô hình và phân tích AI."""
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]
RESERVATION=ROOT/'data/splits/research_refresh_holdout_reservation.json'


def reserved_documents(path=RESERVATION):
    path=Path(path)
    if not path.is_file():return []
    try:
        value=json.loads(path.read_text(encoding='utf-8'))
        rows=value['reserved_documents']
        if not isinstance(rows,list) or any(not r.get('document_id') or not r.get('file_sha256') for r in rows):
            raise ValueError('Thiếu identity holdout.')
        return rows
    except (ValueError,KeyError,TypeError) as exc:
        raise ValueError('Cấu hình giữ riêng holdout chưa hợp lệ; kiểm tra trước khi chạy AI.') from exc


def source_reserved(digest,path=RESERVATION):
    return digest in {r['file_sha256'] for r in reserved_documents(path)}


def assert_development_documents(document_ids,root=ROOT):
    path=Path(root)/'data/splits/research_refresh_holdout_reservation.json'
    forbidden={r['document_id'] for r in reserved_documents(path)}
    if set(document_ids)&forbidden:
        raise ValueError('TRAIN/DEV chứa tài liệu đang được giữ riêng cho holdout mới.')
