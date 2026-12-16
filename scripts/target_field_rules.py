"""Điền nhãn trường TRAIN/DEV có căn cứ chữ nguồn; mọi đề xuất vẫn cần người duyệt."""
import re
from datetime import date

LITERAL = ['source_text', 'task_text', 'source_actor', 'deadline_raw', 'deliverable']
ROLES = ['', 'chủ trì', 'phối hợp', 'thông tin', 'không rõ']
TYPES = ['', 'trước ngày', 'chậm nhất', 'định kỳ', 'trong khoảng', 'tương đối', 'không rõ']
ORG = r'(?:(?:Các\s+|các\s+)?(?:Ủy ban nhân dân|Uỷ ban nhân dân|UBND|Sở|sở|Phòng|phòng|Văn phòng|Thanh tra|Ban|Trung tâm|cơ quan|đơn vị|cơ sở giáo dục)|Chủ tịch\s+UBND)'
ACTOR = re.compile(r'(?:Giao|Yêu cầu|Đề nghị)\s+('+ORG+r'[^;:\n]{1,200}?)\s+(?:chủ trì|phối hợp|tổ chức|thực hiện|rà soát|khẩn trương|báo cáo|tổng hợp|chuẩn bị|có trách nhiệm|chủ động|lựa chọn)\b', re.I)
ACTOR_HEADER = re.compile(r'^\s*(?:\d+(?:\.\d+)*\.?\s+)?('+ORG+r'[^;:\n]{0,160})\s*:', re.I)
ACTOR_DIRECT = re.compile(r'^\s*(?:\d+(?:\.\d+)*\.?\s+|-\s*)?('+ORG+r'[^;:\n]{0,180}?)\s+(?:chủ trì|phối hợp|tổ chức|thực hiện|rà soát|khẩn trương|báo cáo|tổng hợp|chuẩn bị|có trách nhiệm|chủ động|lựa chọn)\b', re.I)
CALENDAR = r'(?:\d{1,2}\s*[/.-]\s*\d{1,2}\s*[/.-]\s*\d{4}|ngày\s+\d{1,2}\s+tháng\s+\d{1,2}\s+năm\s+\d{4})'
TIME = re.compile(r'(?:trước(?:\s+ngày)?|chậm nhất(?:\s+là)?(?:\s+ngày)?|đến(?:\s+ngày)?)\s*(?:'+CALENDAR+r'|\d{1,2}\s+hàng tháng)|(?:trong|đến)\s+quý\s+(?:IV|III|II|I|[1-4])\s*(?:/|năm)\s*\d{4}|(?:không quá|trong thời hạn)\s+\d+\s+ngày(?:\s+làm việc)?(?:\s+kể từ[^.;\n]{0,90})?', re.I)
PRODUCT = re.compile(r'(?:xây dựng|lập|hoàn thiện|trình|gửi|nộp|chuẩn bị(?:\s+đầy đủ)?|ban hành|tổng hợp)\s+((?:(?:dự thảo|báo cáo|kế hoạch|phương án|danh sách|hồ sơ|tài liệu|lịch hoạt động|kho tư liệu|ấn phẩm)\b)[^.;\n]{0,160}?)(?=\s+(?:để|nhằm|trước|chậm nhất|gửi|trình|theo quy định|về\s+(?:UBND|Ủy ban))\b|[.;\n]|$)', re.I)


def normalize_deadline(raw):
    """Chỉ chuyển ISO khi có một ngày đầy đủ duy nhất; quý/định kỳ không đoán ngày."""
    if not raw:
        return '', ''
    lower = raw.lower()
    kind = ('định kỳ' if re.search(r'hàng\s+(?:tháng|quý|năm|tuần)', lower) else
            'trước ngày' if lower.startswith('trước') else 'chậm nhất' if lower.startswith('chậm nhất') else
            'tương đối' if re.search(r'không quá|trong thời hạn|kể từ', lower) else
            'trong khoảng' if re.search(r'quý|tháng|từ.*đến', lower) else 'không rõ')
    values = []
    for match in re.finditer(r'(?<!\d)(\d{1,2})\s*[/.-]\s*(\d{1,2})\s*[/.-]\s*(\d{4})(?!\d)|ngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})', raw, re.I):
        numbers = match.groups()[:3] if match[1] else match.groups()[3:]
        try:
            values.append(date(int(numbers[2]), int(numbers[1]), int(numbers[0])).isoformat())
        except ValueError:
            return kind, ''
    return kind, values[0] if len(values) == 1 else ''


def field_candidates(text):
    result = {field: [] for field in ['source_actor', 'deadline_raw', 'deliverable']}
    for field, regex, group in [('source_actor', ACTOR, 1), ('source_actor', ACTOR_HEADER, 1), ('source_actor', ACTOR_DIRECT, 1),
                                ('deadline_raw', TIME, 0), ('deliverable', PRODUCT, 1)]:
        for match in regex.finditer(text):
            value = match[group]
            start = match.start(group) + len(value)-len(value.lstrip())
            end = match.end(group) - (len(value)-len(value.rstrip()))
            if start < end:
                proposal = dict(value=text[start:end], start=start, end=end,
                                method='literal_syntax_rule', human_confirmed=False)
                if proposal not in result[field]:
                    result[field].append(proposal)
    return result


def role_candidate(text, actor_span):
    """Chỉ gợi ý vai trò ngay sau chủ thể, không lấy vai trò của cơ quan khác."""
    if actor_span is None:
        return '', None
    match = re.match(r'\s*,?\s*(chủ trì|phối hợp)\b', text[actor_span[1]:], re.I)
    if match:
        return match[1].lower(), [actor_span[1]+match.start(1), actor_span[1]+match.end(1)]
    return '', None
