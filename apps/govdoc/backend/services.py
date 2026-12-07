"""Đọc tài liệu và đề xuất công việc cục bộ cho ứng dụng vận hành."""
import re
import shutil
import zipfile
from datetime import date
from pathlib import Path


def read_document(path, ocr=False):
    if path.suffix == '.txt':
        text = path.read_text(encoding='utf-8-sig')
        return [dict(location=f'Dòng {i}', text=s.strip()) for i, s in enumerate(text.splitlines(), 1) if s.strip()]
    if path.suffix == '.docx':
        with zipfile.ZipFile(path) as archive:
            if sum(i.file_size for i in archive.infolist()) > 100_000_000:
                raise ValueError('DOCX có dung lượng giải nén quá lớn.')
        from docx import Document
        blocks = []
        for i, item in enumerate(Document(path).iter_inner_content(), 1):
            text = '\n'.join(' | '.join(c.text for c in r.cells) for r in item.rows) if hasattr(item, 'rows') else item.text
            if text.strip():
                blocks.append(dict(location=f'Mục {i}', text=text.strip()))
        return blocks
    import fitz
    result = []
    with fitz.open(path) as pdf:
        if len(pdf) > 500:
            raise ValueError('Tài liệu vượt giới hạn 500 trang cho một lần xử lý.')
        for i, page in enumerate(pdf, 1):
            text = page.get_text(sort=True).strip()
            if len(text) < 30 and ocr:
                import pytesseract
                from PIL import Image
                if not shutil.which('tesseract'):
                    candidate = Path('C:/Program Files/Tesseract-OCR/tesseract.exe')
                    if candidate.is_file():
                        pytesseract.pytesseract.tesseract_cmd = str(candidate)
                pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
                text = pytesseract.image_to_string(Image.frombytes('RGB', [pix.width, pix.height], pix.samples), lang='vie+eng').strip()
            if text:
                result.append(dict(location=f'Trang {i}', text=text))
    return result


def fields_from_text(text, location):
    """Lấy trường có căn cứ trực tiếp; không phải bộ trích xuất đã fine-tune."""
    deadline = re.compile(r'(?:trước|chậm nhất|hoàn thành|gửi)[^.;\n]{0,50}?\b(?:ngày\s*)?(\d{1,2})/(\d{1,2})/(\d{4})', re.I)
    match = deadline.search(text)
    when = ''
    if match:
        try:
            when = date(int(match[3]), int(match[2]), int(match[1])).isoformat()
        except ValueError:
            pass
    actor = re.search(r'(?:Giao|Yêu cầu|Đề nghị)\s+((?:UBND|Ủy ban nhân dân|Phòng|Sở|Văn phòng)[^;,.\n]{1,100}?)(?=\s+(?:chủ trì|phối hợp|rà soát|thực hiện|tổ chức|khẩn trương)|[;,.]|$)', text, re.I)
    return dict(title=text[:120], content=text, source_quote=text, source_location=location,
                source_actor=actor[1] if actor else '', deliverable='',
                deadline_raw=match[0] if match else '', due_date=when)


def propose_tasks(blocks):
    """Ứng viên dự kiến; không tự giao phòng hoặc đặt thời hạn ngoài nguồn."""
    action = re.compile(r'\b(giao|yêu cầu|đề nghị|rà soát|tham mưu|khẩn trương|hoàn thành|tổ chức|triển khai|thực hiện|kiểm tra|tổng hợp|xây dựng)\b', re.I)
    deadline = re.compile(r'(?:trước|chậm nhất|hoàn thành|gửi)[^.;\n]{0,50}?\b(?:ngày\s*)?(\d{1,2})/(\d{1,2})/(\d{4})', re.I)
    result = []
    for block in blocks:
        for text in re.split(r'[;\n]+', block['text']):
            text = text.strip()
            if len(text) < 25 or not action.search(text) or re.match(r'^(Căn cứ|Nơi nhận|Kính gửi|Danh sách|STT)\b', text, re.I):
                continue
            match = deadline.search(text)
            when = ''
            if match:
                try:
                    when = date(int(match[3]), int(match[2]), int(match[1])).isoformat()
                except ValueError:
                    pass
            result.append(fields_from_text(text, block['location']))
    return result


def suggest_departments(task, departments, as_of):
    """Gợi ý riêng theo nội dung công việc; chỉ dùng căn cứ/hiệu lực đã khai báo."""
    candidates = []
    for department in departments:
        if (not department['active'] or not department['authority'] or not department['valid_from']
            or department['valid_from'] > as_of or (department['valid_to'] and department['valid_to'] < as_of)):
            continue
        terms = {s.strip().casefold() for s in re.split(r'[,;\n]+', department['functions']) if len(s.strip()) >= 4}
        text = (task['title'] + ' ' + task['content']).casefold()
        hits = sorted(t for t in terms if re.search(r'(?<!\w)' + re.escape(t) + r'(?!\w)', text))
        if hits:
            candidates.append(dict(department_id=department['id'], name=department['name'], score=len(hits),
                                   matched_terms=hits, authority=department['authority']))
    candidates.sort(key=lambda c: (-c['score'], c['department_id']))
    abstain = not candidates or (len(candidates) > 1 and candidates[0]['score'] == candidates[1]['score'])
    return dict(method='department_function_phrases_v1', candidates=candidates, abstain=abstain,
                proposed_department_id='' if abstain else candidates[0]['department_id'])
