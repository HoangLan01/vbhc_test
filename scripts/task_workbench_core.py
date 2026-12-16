"""Lõi đề xuất và review nhiệm vụ có nguồn; độc lập với gold và metric."""
import copy
import hashlib
import json
import re
import shutil
import unicodedata
import uuid
from datetime import date, datetime, timezone
from pathlib import Path

import adjudicate_pilot as io

ROOT = Path(__file__).resolve().parents[1]
VERSION = 'local_rule_task_proposals_v1'
FIELDS = ['task_text', 'source_actor', 'actor_role', 'deadline_raw', 'deadline_iso', 'deliverable']


def now():
    return datetime.now(timezone.utc).isoformat()


def normalized(text):
    text = unicodedata.normalize('NFD', text.lower()).replace('đ', 'd')
    return re.sub(r'\s+', ' ', ''.join(c for c in text if not unicodedata.combining(c))).strip()


ACTION = re.compile(r'\b(giao|yeu cau|de nghi|chu tri|phoi hop|ra soat|tham muu|'
                    r'khan truong|hoan thien|gui bao cao|bao cao|hoan thanh|to chuc|trien khai|'
                    r'thuc hien|kiem tra|tong hop|xay dung|tiep tuc|phai)\b')
SKIP = re.compile(r'^(noi nhan|kt\.|tm\.|chu tich$|pho chu tich$|danh sach|stt\b|can cu|'
                  r'kinh gui|muc luc|don de nghi|ho so de nghi)')
DATE = re.compile(r'(?:(?:trước|chậm nhất|trong|đến|hoàn thành|gửi)[^.;\n]{0,65}?)'
                  r'(?:ngày\s*)?\d{1,2}(?:[/.-]\d{1,2}[/.-]\d{4}|\s+tháng\s+\d{1,2}\s+năm\s+\d{4})', re.I)
ACTOR = re.compile(r'(?:Giao|Yêu cầu|Đề nghị)\s+((?:UBND|Ủy ban nhân dân|Sở|Phòng|Văn phòng|Chủ tịch UBND)'
                   r'[^:;,.\n]{0,100}?)(?=\s+(?:chủ trì|phối hợp|rà soát|thực hiện|khẩn trương|tổ chức|báo cáo)|[:;,.]|$)', re.I)
PRODUCT = re.compile(r'\b(?:báo cáo|danh sách|kế hoạch|phương án|dự thảo)\b', re.I)


def span(segment, start, end):
    return dict(segment_id=segment['segment_id'], source_location=segment['source_location'],
                start=start, end=end, text_sha256=hashlib.sha256(segment['segment_text'].encode('utf-8')).hexdigest())


def fields_from_source(segment, start, end):
    text = segment['segment_text'][start:end]
    fields = dict(task_text=text, source_actor='', actor_role='', deadline_raw='', deadline_iso='', deliverable='')
    evidence = {'task_text': span(segment, start, end)}
    for field, rx in [('source_actor', ACTOR), ('deadline_raw', DATE), ('deliverable', PRODUCT)]:
        match = rx.search(text)
        if match:
            group = 1 if field == 'source_actor' else 0
            fields[field] = match.group(group)
            evidence[field] = span(segment, start+match.start(group), start+match.end(group))
    if fields['deadline_raw']:
        parts = re.findall(r'\d+', fields['deadline_raw'])
        if len(parts) == 3:
            try:
                fields['deadline_iso'] = date(int(parts[2]), int(parts[1]), int(parts[0])).isoformat()
                evidence['deadline_iso'] = dict(derived_from='deadline_raw', normalizer='explicit_calendar_date_v1')
            except ValueError:
                pass
    return fields, evidence


def propose(segments):
    """Đề xuất theo câu; mọi trường trích xuất cần người duyệt kiểm tra."""
    tasks = []
    for s in segments:
        raw = s['segment_text']
        for match in re.finditer(r'[^;\n]+(?:;|$)', raw):
            start, end = match.start(), match.end()
            while start < end and raw[start].isspace():
                start += 1
            text = raw[start:end].strip()
            if len(text) < 15 or SKIP.search(normalized(text)) or not ACTION.search(normalized(text)):
                continue
            # Không coi từ giao trong giao thông/tôn giáo là động từ.
            clean = re.sub(r'\b(giao thong|ton giao)\b', '', normalized(text))
            if not ACTION.search(clean):
                continue
            fields, evidence = fields_from_source(s, start, end)
            key = f'{s["document_id"]}|{s["segment_id"]}|{start}|{end}|{VERSION}'
            tasks.append(dict(task_id='TASK_CAND_'+hashlib.sha256(key.encode('utf-8')).hexdigest()[:20],
                document_id=s['document_id'], member_segment_ids=[s['segment_id']],
                fields=fields, field_evidence=evidence, proposal_method=VERSION,
                extraction_status='suggested', lifecycle='active', derived_from=[],
                routing_suggestion=None, routing_decision=None,
                flags=['HUMAN_REVIEW_REQUIRED', 'PRODUCT_MENTION_NOT_CONFIRMED'], confidence='unscored'))
    return tasks


def validate_config(config, root=ROOT):
    units = config.get('units', [])
    ids = [u.get('unit_id') for u in units]
    if not units or any(not k for k in ids) or len(ids) != len(set(ids)):
        raise ValueError('Cấu hình thiếu đơn vị hoặc mã đơn vị bị trùng.')
    ignored = config.get('routing_subject_ignored_phrases', [])
    if not isinstance(ignored, list) or any(not isinstance(v, str) or not v.strip() for v in ignored):
        raise ValueError('Cụm bỏ qua khi xác định lĩnh vực phải là danh sách chữ có nội dung.')
    for u in units:
        if not u.get('authority_source') or not u.get('keywords'):
            raise ValueError('Đơn vị cần căn cứ và từ khóa chức năng.')
        p = (root/u['source_file']).resolve()
        if not p.is_relative_to(root.resolve()) or not p.is_file() or io.sha256(p) != u['source_sha256']:
            raise ValueError('Tài liệu chức năng thiếu hoặc sai hash.')
        for field in ['keywords', 'excluded_keywords']:
            if not isinstance(u.get(field, []), list) or any(not isinstance(v, str) or not v.strip() for v in u.get(field, [])):
                raise ValueError('Từ khóa chức năng/loại trừ phải là danh sách cụm chữ có nội dung.')
        for rule in u.get('keyword_suppressions', []):
            if (not rule.get('when_any') or not rule.get('suppress_keywords')
                    or not set(rule['suppress_keywords']).issubset(u['keywords']) or not rule.get('source_basis')):
                raise ValueError('Quy tắc bỏ khớp từ rộng thiếu điều kiện/căn cứ hoặc dùng từ khóa chưa khai báo.')
        for group in u.get('function_groups', []):
            if (not group.get('group_id') or not group.get('title') or not group.get('source_reference')
                    or not group.get('keywords') or not set(group['keywords']).issubset(u['keywords'])):
                raise ValueError('Nhóm chức năng thiếu căn cứ hoặc chứa từ khóa ngoài phạm vi đơn vị.')
            if any(type(page) is not int or page < 1 or page > u.get('source_page_count', page)
                   for page in group.get('source_pages', [])):
                raise ValueError('Trang căn cứ của nhóm chức năng không hợp lệ.')
        if u.get('valid_from'):
            date.fromisoformat(u['valid_from'])
        if u.get('valid_to'):
            date.fromisoformat(u['valid_to'])
            if not u.get('valid_from') or u['valid_to'] < u['valid_from']:
                raise ValueError('Khoảng hiệu lực không hợp lệ.')
    for rule in config.get('routing_review_rules', []):
        if (not rule.get('rule_id') or not rule.get('when_any') or not rule.get('source_basis')
                or not rule.get('review_note') or not set(rule.get('unit_ids', [])).issubset(ids)):
            raise ValueError('Quy tắc phối hợp thiếu căn cứ hoặc tham chiếu phòng ngoài danh mục.')
    if config.get('confirmed'):
        if not config.get('catalog_complete') or not config.get('confirmed_by'):
            raise ValueError('Cấu hình chính thức cần xác nhận danh mục đầy đủ và người xác nhận.')
        for u in units:
            if not u.get('valid_from'):
                raise ValueError('Cấu hình chính thức thiếu valid_from.')
            date.fromisoformat(u['valid_from'])
            if u.get('valid_to'):
                if date.fromisoformat(u['valid_to']) < date.fromisoformat(u['valid_from']):
                    raise ValueError('Khoảng hiệu lực không hợp lệ.')


def route(task, config, config_hash, as_of=''):
    """Scoring theo từng nhiệm vụ; không dùng source_actor làm đáp án phòng."""
    if as_of:
        date.fromisoformat(as_of)
    def lexical(value):
        return re.sub(r'\s+', ' ', re.sub(r'[^\w\s]', ' ', normalized(value))).strip()
    text = lexical(task['fields']['task_text'])
    def matches(word):
        return bool(re.search(r'(?<!\w)' + re.escape(lexical(word)) + r'(?!\w)', text))
    # Chữ giáo dục trong giáo dục pháp luật không tự tạo ngữ cảnh ngành giáo dục.
    subject_text = text
    for phrase in config.get('routing_subject_ignored_phrases', []):
        subject_text = re.sub(r'(?<!\w)' + re.escape(lexical(phrase)) + r'(?!\w)', ' ', subject_text)
    def subject_matches(word):
        return bool(re.search(r'(?<!\w)' + re.escape(lexical(word)) + r'(?!\w)', subject_text))
    candidates = []
    excluded = []
    for u in config['units']:
        if as_of and ((u.get('valid_from') and as_of < u['valid_from']) or
                      (u.get('valid_to') and as_of > u['valid_to'])):
            continue
        blocked = sorted({word for word in u.get('excluded_keywords', []) if matches(word)})
        if blocked:
            excluded.append(dict(unit_id=u['unit_id'], matched_exclusions=blocked,
                                 source_basis=u.get('exclusion_source', u['authority_source'])))
            continue
        suppressed = {word for rule in u.get('keyword_suppressions', []) if any(matches(w) for w in rule['when_any'])
                      for word in rule['suppress_keywords']}
        hits = sorted({word for word in u['keywords'] if word not in suppressed and matches(word)})
        if hits:
            candidates.append(dict(unit_id=u['unit_id'], unit_name=u['unit_name'],
                score=len(hits), matched_keywords=hits, authority_source=u['authority_source'],
                source_file=u['source_file'], source_sha256=u['source_sha256'],
                matched_function_groups=[dict(group_id=g['group_id'], title=g['title'],
                    source_reference=g['source_reference'], source_pages=g.get('source_pages', []),
                    matched_keywords=sorted(set(g['keywords']) & set(hits)))
                    for g in u.get('function_groups', []) if set(g['keywords']) & set(hits)]))
    candidates.sort(key=lambda c: (-c['score'], c['unit_id']))
    tied = len(candidates) > 1 and candidates[0]['score'] == candidates[1]['score']
    review_triggers = [dict(rule_id=rule['rule_id'], unit_ids=rule['unit_ids'],
                           source_basis=rule['source_basis'], review_note=rule['review_note'])
                      for rule in config.get('routing_review_rules', [])
                      if any(subject_matches(w) for w in rule['when_any']) and
                      (not rule.get('context_any') or any(matches(w) for w in rule['context_any']))]
    draft = not config.get('confirmed') or not config.get('catalog_complete') or not as_of
    abstain = draft or tied or not candidates or bool(excluded) or bool(review_triggers)
    return dict(method=config.get('routing_method', 'per_task_keyword_evidence_v1'), units_config_sha256=config_hash,
                routing_as_of=as_of, candidates=candidates, abstain=abstain,
                proposed_unit='' if abstain else candidates[0]['unit_id'],
                excluded_candidates=excluded, review_triggers=review_triggers,
                preview_only=draft, reason='draft_or_incomplete_or_undated' if draft else
                'documented_scope_exclusion_requires_review' if excluded else
                'shared_function_requires_review' if review_triggers else
                'no_match' if not candidates else 'tied_candidates' if tied else 'candidate_requires_confirmation')


class Session:
    def __init__(self, path, root=ROOT):
        self.root, self.path = root.resolve(), path.resolve()
        self.state_path = self.path/'review.json'
        self.state = json.loads(self.state_path.read_text(encoding='utf-8'))
        self.expected_hash = io.sha256(self.state_path)
        self.verify()
        self.config = json.loads((self.path/'units_snapshot.json').read_text(encoding='utf-8'))
        self.segments = io.read_csv_rows(self.path/'source_segments.csv')[1]
        self.by_segment = {s['segment_id']: s for s in self.segments}

    def verify(self):
        for filename, digest in self.state['immutable_hashes'].items():
            if io.sha256(self.path/filename) != digest:
                raise ValueError('Artifact nguồn/prediction của phiên đã thay đổi.')
        meta = json.loads((self.path/'session_manifest.json').read_text(encoding='utf-8'))
        current_split = self.root/'data/splits/batch_01_unit_split.csv'
        if io.sha256(current_split) != meta['split_sha256']:
            raise ValueError('Split thay đổi; không mở phiên cũ.')
        validate_config(json.loads((self.path/'units_snapshot.json').read_text(encoding='utf-8')), self.root)

    def active(self):
        return [t for t in self.state['tasks'] if t['lifecycle'] == 'active']

    def get(self, task_id, state=None):
        candidates = self.state if state is None else state
        return next(t for t in candidates['tasks'] if t['task_id'] == task_id and t['lifecycle'] == 'active')

    def commit(self, state, action, ids, reviewer, rationale):
        if not reviewer.strip() or not rationale.strip():
            raise ValueError('Cần người duyệt và lý do thao tác.')
        self.verify()
        if io.sha256(self.state_path) != self.expected_hash:
            raise ValueError('Phiên đã thay đổi ở nơi khác; hãy mở lại.')
        event = dict(event_id=uuid.uuid4().hex, utc=now(), action=action, task_ids=ids,
                     reviewer_id=reviewer.strip(), rationale_present=True,
                     prior_state_sha256=self.expected_hash)
        state['journal'].append(event)
        state['revision'] += 1
        backup = self.path/'backups'/f'{self.state["revision"]:05d}_{uuid.uuid4().hex}.json'
        backup.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(self.state_path, backup)
        if io.sha256(backup) != self.expected_hash:
            raise ValueError('Hash backup không khớp.')
        io.write_json_atomic(self.state_path, state)
        self.state, self.expected_hash = state, io.sha256(self.state_path)
        io.append_audit_event(self.path/'audit.jsonl', dict(**event, state_sha256=self.expected_hash))

    def source_ids(self, values):
        ids = list(dict.fromkeys(values))
        if not ids or any(k not in self.by_segment for k in ids):
            raise ValueError('Chọn segment nguồn hợp lệ trong đúng văn bản.')
        return ids

    def evidence(self, fields, ids):
        evidence = {}
        for field in FIELDS:
            value = fields.get(field, '')
            if value and field != 'deadline_iso':
                for k in ids:
                    s = self.by_segment[k]
                    start = s['segment_text'].find(value)
                    if start >= 0:
                        evidence[field] = span(s, start, start+len(value))
                        break
        return evidence

    def edit(self, task_id, fields, ids, reviewer, rationale, confirm=False):
        ids = self.source_ids(ids)
        fields = {k: fields.get(k, '').strip() for k in FIELDS}
        if not fields['task_text']:
            raise ValueError('Nội dung nhiệm vụ không được rỗng.')
        if fields['deadline_iso']:
            date.fromisoformat(fields['deadline_iso'])
            if not fields['deadline_raw']:
                raise ValueError('Ngày chuẩn hóa cần chuỗi thời hạn gốc.')
        state = copy.deepcopy(self.state)
        t = self.get(task_id, state)
        t.update(fields=fields, member_segment_ids=ids, field_evidence=self.evidence(fields, ids),
                 extraction_status='reviewed' if confirm else 'draft_edited',
                 routing_suggestion=None, routing_decision=None,
                 last_review=dict(reviewer_id=reviewer, rationale=rationale, utc=now()))
        self.commit(state, 'confirm_extraction' if confirm else 'edit', [task_id], reviewer, rationale)

    def add(self, texts, ids, reviewer, rationale, parents=None, action='add'):
        ids = self.source_ids(ids)
        if not texts or any(not text.strip() for text in texts):
            raise ValueError('Cần nội dung nhiệm vụ cho từng dòng.')
        state = copy.deepcopy(self.state)
        parents = list(dict.fromkeys(parents or []))
        for k in parents:
            self.get(k, state)['lifecycle'] = 'superseded'
        new_ids = []
        for text in texts:
            task_id = 'TASK_HUMAN_'+uuid.uuid4().hex
            fields = dict.fromkeys(FIELDS, '')
            fields['task_text'] = text.strip()
            task = dict(task_id=task_id, document_id=self.state['document_id'], fields=fields,
                        member_segment_ids=ids, field_evidence=self.evidence(fields, ids),
                        extraction_status='draft_edited', lifecycle='active', derived_from=parents,
                        proposal_method='human_'+action, confidence='unscored', flags=['HUMAN_REVIEW_REQUIRED'],
                        routing_suggestion=None, routing_decision=None,
                        last_review=dict(reviewer_id=reviewer, rationale=rationale, utc=now()))
            state['tasks'].append(task)
            new_ids.append(task_id)
        self.commit(state, action, parents+new_ids, reviewer, rationale)
        return new_ids

    def split(self, task_id, texts, reviewer, rationale):
        if len(texts) < 2:
            raise ValueError('Tách cần ít nhất hai dòng nhiệm vụ.')
        return self.add(texts, self.get(task_id)['member_segment_ids'], reviewer, rationale, [task_id], 'split')

    def merge(self, task_ids, text, reviewer, rationale):
        if len(set(task_ids)) < 2:
            raise ValueError('Gộp cần ít nhất hai nhiệm vụ.')
        ids = [k for task_id in task_ids for k in self.get(task_id)['member_segment_ids']]
        return self.add([text], ids, reviewer, rationale, task_ids, 'merge')

    def delete(self, task_ids, reviewer, rationale):
        state = copy.deepcopy(self.state)
        for k in task_ids:
            t = self.get(k, state)
            t.update(lifecycle='deleted', routing_decision=None,
                     last_review=dict(reviewer_id=reviewer, rationale=rationale, utc=now()))
        if not task_ids:
            raise ValueError('Chọn nhiệm vụ cần loại.')
        self.commit(state, 'delete_tombstone', task_ids, reviewer, rationale)

    def suggest_route(self, task_id, as_of, reviewer, rationale):
        state = copy.deepcopy(self.state)
        t = self.get(task_id, state)
        if t['extraction_status'] != 'reviewed':
            raise ValueError('Xác nhận trường trích xuất trước khi phân luồng.')
        t['routing_suggestion'] = route(t, self.config, self.state['immutable_hashes']['units_snapshot.json'], as_of)
        t['routing_decision'] = None
        self.commit(state, 'suggest_route', [task_id], reviewer, rationale)

    def decide_route(self, task_id, unit_id, reviewer, rationale):
        state = copy.deepcopy(self.state)
        t = self.get(task_id, state)
        suggestion = t.get('routing_suggestion')
        if not suggestion or t['extraction_status'] != 'reviewed':
            raise ValueError('Cần đề xuất phân luồng mới sau khi xác nhận nhiệm vụ.')
        if unit_id and unit_id not in {u['unit_id'] for u in self.config['units']}:
            raise ValueError('Đơn vị không có trong cấu hình.')
        if unit_id and not suggestion['preview_only']:
            unit = next(u for u in self.config['units'] if u['unit_id'] == unit_id)
            when = suggestion['routing_as_of']
            if when < unit['valid_from'] or (unit.get('valid_to') and when > unit['valid_to']):
                raise ValueError('Đơn vị không có hiệu lực tại thời điểm phân luồng.')
        provisional = suggestion['preview_only']
        t['routing_decision'] = dict(action='abstain' if not unit_id else 'provisional' if provisional else 'confirmed',
            final_unit='' if provisional else unit_id, provisional_unit=unit_id if provisional else '',
            reviewer_id=reviewer, rationale=rationale, utc=now(),
            units_config_sha256=suggestion['units_config_sha256'], routing_as_of=suggestion['routing_as_of'])
        self.commit(state, 'routing_decision', [task_id], reviewer, rationale)


def allowed_documents(root=ROOT):
    splits = {r['document_id']: r['split'] for r in io.read_csv_rows(root/'data/splits/batch_01_unit_split.csv')[1]}
    docs = io.read_csv_rows(root/'data/processed/documents_manifest.csv')[1]
    return [r for r in docs if splits.get(r['document_id']) in {'train', 'dev'}]


def prepare_session(document_id, config_path, preview_draft=False, root=ROOT):
    docs = {r['document_id']: r for r in allowed_documents(root)}
    if document_id not in docs:
        raise ValueError('Chỉ mở tài liệu train/dev trong giai đoạn phát triển; không mở TEST.')
    config = json.loads(config_path.read_text(encoding='utf-8'))
    validate_config(config, root)
    if not config.get('confirmed') and not preview_draft:
        raise ValueError('Cấu hình phòng là dự thảo; cần bật rõ chế độ xem thử.')
    doc = docs[document_id]
    raw = (root/doc['filename']).resolve()
    if not raw.is_relative_to(root.resolve()) or not raw.is_file() or io.sha256(raw) != doc['file_sha256']:
        raise ValueError('File gốc không tồn tại hoặc sai hash.')
    segments_path = root/'data/processed/candidate_segments.csv'
    segments = [r for r in io.read_csv_rows(segments_path)[1] if r['document_id'] == document_id]
    io.validate_unique(segments, 'segment_id', 'source segments')
    if not segments:
        raise ValueError('Văn bản chưa có đoạn trích xuất.')
    tasks = propose(segments)
    path = root/'data/annotations/task_workbench'/f'{datetime.now(timezone.utc):%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:8]}'
    path.mkdir(parents=True)
    io.write_csv_atomic(path/'source_segments.csv', list(segments[0]), segments)
    io.write_json_atomic(path/'predictions.json', dict(method=VERSION, tasks=tasks, research_status='MACHINE_PROPOSALS_NOT_GOLD'))
    io.write_json_atomic(path/'units_snapshot.json', config)
    shutil.copy2(raw, path/('source'+raw.suffix.lower()))
    if io.sha256(path/('source'+raw.suffix.lower())) != doc['file_sha256']:
        raise ValueError('Hash bản sao nguồn không khớp; không tạo phiên review.')
    io.write_json_atomic(path/'session_manifest.json', dict(document_id=document_id,
        source_sha256=doc['file_sha256'], source_filename=doc['filename'], source_snapshot='source'+raw.suffix.lower(),
        segments_sha256=io.sha256(segments_path), config_sha256=io.sha256(config_path),
        split_sha256=io.sha256(root/'data/splits/batch_01_unit_split.csv'),
        method=VERSION, runner_sha256=io.sha256(Path(__file__)), created_utc=now(),
        scope='LOCAL_TRAIN_DEV_WORKBENCH_NOT_GOLD_NOT_OFFICIAL_ROUTING'))
    artifacts = ['source_segments.csv', 'predictions.json', 'units_snapshot.json',
                 'session_manifest.json', 'source'+raw.suffix.lower()]
    state = dict(schema_version=1, document_id=document_id, tasks=tasks, revision=0, journal=[],
                 immutable_hashes={p: io.sha256(path/p) for p in artifacts},
                 research_status='REVIEW_WORKBENCH_NOT_GOLD')
    io.write_json_atomic(path/'review.json', state)
    return path
