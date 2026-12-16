"""Ngữ cảnh E2 từ nguồn cùng tài liệu; không dùng nhãn để chọn chủ thể."""
import csv
import hashlib
import re
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
VERSION='nearest_actor_heading_previous_context_v1'
ACTOR=r'(?:Chủ tịch\s+)?(?:Ủy ban nhân dân|UBND|Sở|Phòng|Văn phòng|Công an|CATP|Bộ|Ban|Cục|Tổng Công ty)'
HEADING=re.compile(r'(?<!\w)(?:\d+[.)]|[a-zđ]\))\s*(?:(?:Đối với|Giao|Yêu cầu)\s+)?'+ACTOR+r'[^:;\n]{0,150}:',re.I)
SECTION=re.compile(r'(?:^|[\n.!?]\s*)(?:[IVX]+\.|\d+[.)])\s+[A-ZÀ-Ỹ]',re.M)
COMMUNE=re.compile(r'(?:UBND|Ủy ban nhân dân)[^.;:\n]{0,55}\b(?:xã|phường)\b',re.I)
UPPER=re.compile(r'\b(?:Sở|Bộ|CATP|Cục|Công an Thành phố)\b',re.I)


def file_hash(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()


def source_documents(path,allowed_documents):
    result={key:[] for key in allowed_documents}
    seen=set()
    with path.open(encoding='utf-8-sig',newline='') as stream:
        for row in csv.DictReader(stream):
            if row['document_id'] not in allowed_documents:continue
            if row['segment_id'] in seen:raise ValueError('Trùng segment nguồn.')
            seen.add(row['segment_id'])
            result[row['document_id']].append(row)
    return result


def build_context(unit,source):
    """Chỉ lấy quá khứ, tối đa 12 block để tìm mục, 2 block cho ngữ cảnh gần."""
    if any(s['document_id']!=unit['document_id'] for s in source):
        raise ValueError('Ngữ cảnh chứa tài liệu khác.')
    by_id={s['segment_id']:i for i,s in enumerate(source)}
    members=unit['member_segment_ids'].split(';')
    if not members or any(k not in by_id for k in members):raise ValueError('Thiếu member segment nguồn.')
    positions=[by_id[k] for k in members]
    if positions!=sorted(positions):raise ValueError('Member không đúng thứ tự nguồn.')
    first,last=positions[0],positions[-1]
    selected=[source[p] for p in positions]
    # Gold gốc được giữ nguyên; chỉ xác minh identity, không tự ghép hoặc đổi text.
    source_texts=[s['segment_text'] for s in selected]
    if unit['unit_text'] not in {'\n'.join(source_texts),' '.join(source_texts)} and not (len(selected)==1 and source_texts[0]==unit['unit_text']):
        raise ValueError('Text gold không khớp các member nguồn.')
    heading='';heading_ref=None
    for i in range(first,max(-1,first-13),-1):
        text=source[i]['segment_text']
        matches=list(HEADING.finditer(text))
        sections=list(SECTION.finditer(text))
        if i==first:
            matches=[m for m in matches if not text[:m.start()].strip()]
            sections=[m for m in sections if not text[:m.start()].strip()]
        if matches:
            match=matches[-1]
            if sections and sections[-1].start()>match.start():break
            heading=match[0]
            heading_ref=dict(segment_id=source[i]['segment_id'],source_location=source[i]['source_location'],start=match.start(),end=match.end())
            break
        if sections:break
    previous=source[max(0,first-2):first]
    # Không kéo text phía trước qua mục giao việc đã tìm thấy.
    if heading_ref:
        boundary=by_id[heading_ref['segment_id']]
        previous=[s for s in previous if by_id[s['segment_id']]>=boundary]
    references=[dict(segment_id=s['segment_id'],source_location=s['source_location'],
                     text_sha256=hashlib.sha256(s['segment_text'].encode()).hexdigest()) for s in previous]
    # Giới hạn ký tự ở đuôi đoạn gần; phần heading vẫn được giữ riêng ở đầu.
    nearby='\n'.join(s['segment_text'] for s in previous)[-1200:]
    context=(heading+'\n'+nearby).strip()
    if not context:context='Không có ngữ cảnh phía trước.'
    # Các đặc trưng chỉ nói có nhắc chủ thể, không tự quyết định nhãn E2.
    features=[float(bool(COMMUNE.search(unit['unit_text']))),float(bool(UPPER.search(unit['unit_text']))),
              float(bool(COMMUNE.search(heading))),float(bool(UPPER.search(heading))),float(bool(heading))]
    return dict(annotation_unit_id=unit['annotation_unit_id'],document_id=unit['document_id'],
                task_text=unit['unit_text'],context_text=context,actor_heading=heading,
                heading_reference=heading_ref,context_references=references,source_members=members,
                features=features,policy=VERSION)
