"""QC ranh giới và gán nhiệm vụ holdout bằng quyết định người; không gọi mô hình."""
import copy
import hashlib
import json
import shutil
import uuid
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from pathlib import Path

import annotate_units as annotation
import review_manifest_metadata as io
from prepare_holdout_labels import DEFAULT_BATCH, DIRECTORY, check as check_parent

ROOT = Path(__file__).resolve().parents[1]
FOLDER = 'human_workbench_v1'
FIELDS = ['source_text', 'task_text', 'source_actor', 'actor_role', 'deadline_raw',
          'deadline_iso', 'deadline_type', 'deliverable', 'commune_relevance']


def now():
    return datetime.now(timezone.utc).isoformat()


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write_json(path, data):
    # Dùng cùng ghi atomic đã được kiểm thử cho metadata.
    from adjudicate_pilot import write_json_atomic
    write_json_atomic(path, data)


def initialize(batch=DEFAULT_BATCH, root=ROOT):
    root, batch = Path(root).resolve(), Path(batch).resolve()
    checked = check_parent(batch, root)
    parent = batch / DIRECTORY
    path = parent / FOLDER
    if path.exists():
        return path
    lock = io.acquire_lock(path)
    try:
        if path.exists():
            return path
        units = io.read_csv_rows(parent / 'holdout_context_units.csv', True)[1]
        qc = io.read_csv_rows(parent / 'holdout_segmentation_review.csv', True)[1]
        flagged = {r['annotation_unit_id'] for r in qc}
        docs = io.read_csv_rows(parent / 'holdout_document_review.csv', True)[1]
        receipt = read_json(parent / 'metadata_sync_manifest.json')
        metadata_path = root / receipt['approved_metadata_copy']
        approved_metadata = {r['document_id']: r for r in io.read_csv_rows(metadata_path, True)[1]}
        for doc in docs:
            doc['doc_date'] = approved_metadata[doc['document_id']]['doc_date']
        ids = {r['document_id'] for r in docs}
        raw_path = root / 'data/processed/candidate_segments.csv'
        segments = [r for r in io.read_csv_rows(raw_path, True)[1] if r['document_id'] in ids]
        bindings = {str(p.relative_to(root)): io.sha256(p) for p in [
            parent / 'preparation_manifest.json', parent / 'holdout_context_units.csv',
            parent / 'holdout_unit_mapping.csv', parent / 'holdout_split.csv',
            parent / 'metadata_sync_manifest.json', raw_path,
            root / 'data/splits/research_refresh_holdout_reservation.json']}
        bindings[str(metadata_path.relative_to(root))] = receipt['approved_metadata_sha256']
        for row in docs:
            source = (root / row['filename']).resolve()
            if not source.is_relative_to(root) or io.sha256(source) != row['file_sha256']:
                raise ValueError('Bản gốc thiếu hoặc sai hash.')
            bindings[str(source.relative_to(root))] = row['file_sha256']
        state = dict(version=1, revision=0, units={}, qc={}, labels={'A': {}, 'B': {}},
                     tasks={'A': [], 'B': []}, document_checks={'A': {}, 'B': {}})
        for row in units:
            key = row['annotation_unit_id']
            state['units'][key] = dict(unit_id=key, lifecycle='active', parents=[],
                ranges=[dict(source_unit_id=key, start=0, end=len(row['unit_text']))])
            if key in flagged:
                state['qc'][key] = dict(status='pending', reviewer_id='', rationale='')
        imported = {}
        for role in ['A', 'B']:
            original_path = parent / ('holdout_annotator' + role + '.csv')
            bindings[str(original_path.relative_to(root))] = io.sha256(original_path)
            rows = io.read_csv_rows(original_path, True)[1]
            imported[role] = 0
            for row in rows:
                if annotation.is_complete(row):
                    state['labels'][role][row['annotation_unit_id']] = dict(
                        **{k: row[k] for k in ['task_present', 'commune_relevance', 'annotator_id', 'label_status', 'notes']},
                        task_inventory_complete=False, source='imported_existing_human_labels')
                    imported[role] += 1
        stage = parent / ('.' + FOLDER + '_' + uuid.uuid4().hex + '.tmp')
        stage.mkdir()
        io.write_csv_atomic(stage / 'source_units.csv', annotation.CONTEXT_COLUMNS, units)
        io.write_csv_atomic(stage / 'source_segments.csv', list(segments[0]), segments)
        io.write_csv_atomic(stage / 'source_documents.csv', list(docs[0]), docs)
        write_json(stage / 'state.json', state)
        manifest = dict(created_utc=now(), parent=str(parent.relative_to(root)), source_bindings=bindings,
            immutable_hashes={n: io.sha256(stage / n) for n in ['source_units.csv', 'source_segments.csv', 'source_documents.csv']},
            original_units=checked['units'], flagged_units=len(flagged), imported_human_labels=imported,
            initial_state_sha256=io.sha256(stage / 'state.json'),
            machine_predictions_used=False, research_status='HUMAN_HOLDOUT_ANNOTATION_DRAFT_NOT_GOLD')
        write_json(stage / 'manifest.json', manifest)
        if any(io.sha256(root / p) != h for p, h in bindings.items()):
            raise ValueError('Nguồn đổi trong lúc mở workbench.')
        if stage.resolve().parent != parent or path.resolve().parent != parent:
            raise ValueError('Đường dẫn xuất ngoài phạm vi cho phép.')
        stage.rename(path)
    finally:
        io.release_lock(lock)
    return path


class Session:
    allowed_root = 'data/annotations/research_refresh'
    allowed_folder = FOLDER

    def __init__(self, path, role='A', root=ROOT):
        self.root = Path(root).resolve()
        self.path = Path(path).resolve()
        if not self.path.is_relative_to(self.root / self.allowed_root) or self.path.name != self.allowed_folder:
            raise ValueError('Chỉ mở workbench holdout đã chuẩn bị.')
        if role not in {'A', 'B'}:
            raise ValueError('Chọn vai trò A hoặc B.')
        self.role = role
        self.lock = None
        self.manifest_path = self.path / 'manifest.json'
        self.manifest_hash = io.sha256(self.manifest_path)
        self.manifest = read_json(self.manifest_path)
        self.check_sources()
        source_rows = io.read_csv_rows(self.path / 'source_units.csv', True)[1]
        self.source_units = {r['annotation_unit_id']: r for r in source_rows}
        self.source_order = {r['annotation_unit_id']: i for i, r in enumerate(source_rows)}
        raw = io.read_csv_rows(self.path / 'source_segments.csv', True)[1]
        self.segments = {r['segment_id']: r for r in raw}
        self.segment_order = {r['segment_id']: i for i, r in enumerate(raw)}
        self.documents = {r['document_id']: r for r in io.read_csv_rows(self.path / 'source_documents.csv', True)[1]}
        self.state_path = self.path / 'state.json'
        self.expected_hash = io.sha256(self.state_path)
        self.state = read_json(self.state_path)
        self.validate_structure(self.state)
        audit = self.path / 'audit.jsonl'
        committed = [json.loads(s) for s in audit.read_text(encoding='utf-8').splitlines()
                     if s.strip() and json.loads(s).get('phase') == 'committed'] if audit.exists() else []
        recorded_hash = committed[-1]['after_sha256'] if committed else self.manifest['initial_state_sha256']
        if recorded_hash != self.expected_hash:
            raise ValueError('State không khớp nhật ký đã lưu; cần kiểm tra, không ghi đè.')
        if io.sha256(self.state_path) != self.expected_hash:
            raise ValueError('Phiên vừa thay đổi trong lúc đọc; mở lại tool.')

    def check_sources(self):
        if io.sha256(self.manifest_path) != self.manifest_hash:
            raise ValueError('Manifest phiên đã đổi; mở lại để kiểm tra.')
        for name, digest in self.manifest['immutable_hashes'].items():
            if Path(name).name != name or io.sha256(self.path / name) != digest:
                raise ValueError('Snapshot nguồn đã đổi.')
        for name, digest in self.manifest['source_bindings'].items():
            path = (self.root / name).resolve()
            if not path.is_relative_to(self.root) or not path.is_file() or io.sha256(path) != digest:
                raise ValueError('Nguồn phiên đã đổi; đóng/mở lại để kiểm tra, không ghi đè.')

    def source(self, document_id):
        row = self.documents[document_id]
        path = (self.root / row['filename']).resolve()
        if not path.is_relative_to(self.root) or io.sha256(path) != row['file_sha256']:
            raise ValueError('Bản gốc không khớp hash.')
        return path

    def open(self):
        self.lock = io.acquire_lock(self.state_path)
        try:
            self.check_sources()
            if io.sha256(self.state_path) != self.expected_hash:
                raise ValueError('Phiên đã đổi; mở lại tool.')
        except Exception:
            self.close()
            raise

    def close(self):
        io.release_lock(self.lock)
        self.lock = None

    def unit(self, unit_id, state=None):
        data = self.state if state is None else state
        u = data['units'].get(unit_id)
        if u is None or u['lifecycle'] != 'active':
            raise ValueError('Unit không còn active; chọn bản dẫn xuất hiện hành.')
        first = self.source_units[u['ranges'][0]['source_unit_id']]
        text = '\n'.join(self.source_units[x['source_unit_id']]['unit_text'][x['start']:x['end']] for x in u['ranges'])
        members = list(dict.fromkeys(s for x in u['ranges'] for s in self.source_units[x['source_unit_id']]['member_segment_ids'].split(';')))
        return dict(annotation_unit_id=unit_id, document_id=first['document_id'], unit_text=text,
                    member_segment_ids=';'.join(members), source_locations=';'.join(self.segments[s]['source_location'] for s in members))

    def active_units(self, document_id=None, state=None):
        data = self.state if state is None else state
        keys = [k for k, u in data['units'].items() if u['lifecycle'] == 'active']
        keys.sort(key=lambda k: (self.source_order[data['units'][k]['ranges'][0]['source_unit_id']], data['units'][k]['ranges'][0]['start']))
        return [self.unit(k, data) for k in keys if document_id is None or self.unit(k, data)['document_id'] == document_id]

    def validate_structure(self, state):
        covered = defaultdict(list)
        for key, u in state['units'].items():
            if u['lifecycle'] != 'active':
                continue
            docs = set()
            for part in u['ranges']:
                source = self.source_units[part['source_unit_id']]
                if not 0 <= part['start'] < part['end'] <= len(source['unit_text']):
                    raise ValueError('Khoảng ký tự nguồn không hợp lệ.')
                docs.add(source['document_id'])
                covered[part['source_unit_id']].append((part['start'], part['end']))
            if len(docs) != 1:
                raise ValueError('Unit dẫn xuất trộn tài liệu khác nhau.')
        for key, source in self.source_units.items():
            previous = 0
            for start, end in sorted(covered[key]):
                if start < previous or source['unit_text'][previous:start].strip():
                    raise ValueError('Mapping mất chữ hoặc chồng lấn unit.')
                previous = end
            if source['unit_text'][previous:].strip():
                raise ValueError('Mapping chưa phủ hết nội dung nguồn.')

    def commit(self, state, action, ids, reviewer, rationale):
        if self.lock is None or not self.lock.is_file():
            raise ValueError('Chưa khóa phiên ghi.')
        if not reviewer.strip() or not rationale.strip():
            raise ValueError('Cần mã người duyệt và lý do.')
        if action in {'save_human_task', 'derive_human_tasks', 'confirm_no_tasks', 'finish_task_inventory'}:
            other = 'B' if self.role == 'A' else 'A'
            other_reviewers = {r.get('annotator_id') for r in self.state['labels'][other].values()}
            other_reviewers.update(t.get('reviewer_id') for t in self.state['tasks'][other])
            if reviewer.strip() in other_reviewers:
                raise ValueError('Mã này đã gán nhãn ở vai trò kia; dùng mã riêng để giữ A/B độc lập.')
        self.check_sources()
        if io.sha256(self.state_path) != self.expected_hash:
            raise ValueError('Phiên bị sửa ở nơi khác; mở lại, không ghi đè.')
        self.validate_structure(state)
        stamp = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f') + '_' + uuid.uuid4().hex[:6]
        backup = self.path / 'backups' / (stamp + '.json')
        backup.parent.mkdir(exist_ok=True)
        shutil.copy2(self.state_path, backup)
        if io.sha256(backup) != self.expected_hash:
            raise ValueError('Backup không khớp phiên hiện hành.')
        state['revision'] = self.state['revision'] + 1
        event = dict(utc=now(), role=self.role, reviewer_id=reviewer.strip(), action=action,
                     ids=ids, before_sha256=self.expected_hash, backup=backup.name, revision=state['revision'])
        io.append_audit(self.path / 'audit.jsonl', dict(event, phase='before_write'))
        write_json(self.state_path, state)
        self.state = state
        self.expected_hash = io.sha256(self.state_path)
        io.append_audit(self.path / 'audit.jsonl', dict(event, phase='committed', after_sha256=self.expected_hash))

    def groups(self):
        grouped = defaultdict(list)
        for key in self.state['qc']:
            grouped[self.source_units[key]['unit_text']].append(key)
        return list(grouped.items())

    def invalidate_documents(self, state, ids, roles=None):
        docs = {self.source_units[state['units'][k]['ranges'][0]['source_unit_id']]['document_id'] for k in ids}
        for role in roles or [self.role]:
            for key in docs:
                state['document_checks'][role].pop(key, None)

    def mark_qc(self, ids, status, reviewer, rationale, source_checked):
        if not ids or not source_checked or status not in {'keep', 'needs_source_check'}:
            raise ValueError('Chọn các vị trí đã xem nguồn và quyết định QC hợp lệ.')
        state = copy.deepcopy(self.state)
        for key in ids:
            if key not in state['qc']:
                raise ValueError('Unit không thuộc hàng đợi QC.')
            if status == 'keep':
                self.unit(key, state)
            state['qc'][key] = dict(status=status, reviewer_id=reviewer.strip(), rationale=rationale.strip(), updated_utc=now())
        self.invalidate_documents(state, ids, ['A', 'B'])
        self.commit(state, 'qc_' + status, ids, reviewer, rationale)

    def protect_structure(self, ids):
        for role in ['A', 'B']:
            if any(k in self.state['labels'][role] for k in ids) or any(
                    t['unit_id'] in ids and t['lifecycle'] == 'active' for t in self.state['tasks'][role]):
                raise ValueError('Unit đã có nhãn/nhiệm vụ người duyệt; giữ nguyên và đánh dấu cần kiểm tra riêng.')

    def merge_units(self, ids, reviewer, rationale):
        if len(set(ids)) < 2:
            raise ValueError('Chọn ít nhất hai unit để ghép.')
        self.protect_structure(ids)
        source = [self.unit(k) for k in ids]
        if len({r['document_id'] for r in source}) != 1:
            raise ValueError('Không ghép khác tài liệu.')
        active = [r['annotation_unit_id'] for r in self.active_units(source[0]['document_id'])]
        positions = sorted(active.index(k) for k in ids)
        if positions != list(range(positions[0], positions[-1] + 1)):
            raise ValueError('Chỉ ghép các unit liền nhau trong nguồn.')
        ordered = [active[i] for i in positions]
        state = copy.deepcopy(self.state)
        ranges = [x for k in ordered for x in state['units'][k]['ranges']]
        key = 'HOLDOUT_MERGE_' + hashlib.sha256(json.dumps(ranges, sort_keys=True).encode()).hexdigest()[:16]
        if key in state['units']:
            raise ValueError('Đơn vị dẫn xuất đã tồn tại.')
        state['units'][key] = dict(unit_id=key, lifecycle='active', parents=ordered, ranges=ranges)
        for parent in ordered:
            state['units'][parent]['lifecycle'] = 'superseded'
        for part in ranges:
            origin = part['source_unit_id']
            if origin in state['qc']:
                state['qc'][origin] = dict(status='merged', derived_unit_id=key, reviewer_id=reviewer, rationale=rationale)
        self.invalidate_documents(state, ordered, ['A', 'B'])
        self.commit(state, 'merge_units', ordered + [key], reviewer, rationale)
        return key

    def split_unit(self, key, parts, reviewer, rationale):
        self.protect_structure([key])
        unit = self.unit(key)
        if len(parts) < 2 or any(not p.strip() for p in parts):
            raise ValueError('Tách cần ít nhất hai đoạn có nội dung.')
        ranges, cursor = [], 0
        for text in parts:
            start = unit['unit_text'].find(text, cursor)
            if start < 0 or unit['unit_text'][cursor:start].strip():
                raise ValueError('Các phần phải giữ đúng chữ/thứ tự nguồn, chỉ bỏ khoảng trắng ở ranh giới.')
            ranges.append((start, start + len(text)))
            cursor = start + len(text)
        if unit['unit_text'][cursor:].strip():
            raise ValueError('Các phần chưa phủ hết unit gốc.')
        projected = []
        offset = 0
        for p in self.state['units'][key]['ranges']:
            length = p['end'] - p['start']
            projected.append((offset, offset + length, p))
            offset += length + 1
        state = copy.deepcopy(self.state)
        children = []
        for start, end in ranges:
            mapped = []
            for left, right, original in projected:
                a, b = max(start, left), min(end, right)
                if a < b:
                    mapped.append(dict(source_unit_id=original['source_unit_id'],
                        start=original['start'] + a - left, end=original['start'] + b - left))
            child = 'HOLDOUT_SPLIT_' + hashlib.sha256(json.dumps(mapped, sort_keys=True).encode()).hexdigest()[:16]
            if child in state['units']:
                raise ValueError('Unit dẫn xuất đã tồn tại.')
            state['units'][child] = dict(unit_id=child, lifecycle='active', parents=[key], ranges=mapped)
            children.append(child)
        state['units'][key]['lifecycle'] = 'superseded'
        for p in state['units'][key]['ranges']:
            if p['source_unit_id'] in state['qc']:
                state['qc'][p['source_unit_id']] = dict(status='split', derived_unit_ids=children,
                                                       reviewer_id=reviewer, rationale=rationale)
        self.invalidate_documents(state, [key], ['A', 'B'])
        self.commit(state, 'split_unit', [key] + children, reviewer, rationale)
        return children

    def tasks(self, unit_id=None, state=None):
        state = self.state if state is None else state
        return [t for t in state['tasks'][self.role] if t['lifecycle'] == 'active' and (unit_id is None or t['unit_id'] == unit_id)]

    def evidence(self, value, anchors, document_id):
        if not value:
            return []
        anchors = sorted(set(anchors), key=lambda k: self.segment_order.get(k, -1))
        if not anchors or any(k not in self.segments or self.segments[k]['document_id'] != document_id for k in anchors):
            raise ValueError('Căn cứ phải thuộc đúng tài liệu đang gán.')
        joined = '\n'.join(self.segments[k]['segment_text'] for k in anchors)
        start = joined.find(value)
        if start < 0:
            raise ValueError('Trường chưa khớp nguyên văn nguồn. Chọn lại chữ trong nguồn hoặc đánh dấu cần kiểm tra.')
        if joined.find(value, start + 1) >= 0:
            raise ValueError('Cụm chữ xuất hiện nhiều lần; bôi chọn đúng vị trí trong nguồn để lưu span chính xác.')
        end, offset, result = start + len(value), 0, []
        for key in anchors:
            text = self.segments[key]['segment_text']
            a, b = max(start, offset), min(end, offset + len(text))
            if a < b:
                result.append(dict(segment_id=key, source_location=self.segments[key]['source_location'],
                                   start=a - offset, end=b - offset, coordinate='raw_segment_text'))
            offset += len(text) + 1
        return result

    def keep_for_annotation(self, state, unit_id, reviewer, rationale):
        for p in state['units'][unit_id]['ranges']:
            origin = p['source_unit_id']
            if origin in state['qc'] and state['qc'][origin]['status'] in {'pending', 'needs_source_check'}:
                state['qc'][origin] = dict(status='keep', reviewer_id=reviewer, rationale=rationale, updated_utc=now())

    def save_task(self, unit_id, fields, anchors, reviewer, rationale, task_id=None, evidence_overrides=None):
        unit = self.unit(unit_id)
        fields = {k: str(fields.get(k, '')).strip() for k in FIELDS}
        if not fields['source_text'] or not fields['task_text'] or fields['commune_relevance'] not in {'0', '1'}:
            raise ValueError('Cần trích dẫn nguồn, nội dung nhiệm vụ và phạm vi cấp xã.')
        quote, current = ' '.join(fields['source_text'].split()), ' '.join(unit['unit_text'].split())
        if quote not in current and current not in quote:
            raise ValueError('Trích dẫn nội dung phải thuộc đoạn đang gán; căn cứ chủ thể/thời hạn có thể nằm trong ngữ cảnh.')
        ev = {}
        for key in ['source_text', 'source_actor', 'deadline_raw', 'deliverable']:
            override = (evidence_overrides or {}).get(key)
            if override:
                parts = []
                for ref in override:
                    source = self.segments.get(ref['segment_id'])
                    if (source is None or ref['segment_id'] not in anchors or source['document_id'] != unit['document_id']
                            or not 0 <= ref['start'] < ref['end'] <= len(source['segment_text'])):
                        raise ValueError('Span chọn không thuộc đúng nguồn của nhiệm vụ.')
                    parts.append(source['segment_text'][ref['start']:ref['end']])
                if '\n'.join(parts) != fields[key]:
                    raise ValueError('Trường đã sửa khác span đã chọn; bôi chọn lại bằng chứng nguồn.')
                ev[key] = [dict(r, source_location=self.segments[r['segment_id']]['source_location'], coordinate='raw_segment_text') for r in override]
            else:
                ev[key] = self.evidence(fields[key], anchors, unit['document_id'])
        try:
            ev['task_text'] = self.evidence(fields['task_text'], anchors, unit['document_id'])
        except ValueError:
            # Diễn đạt của người không được gắn span nguyên văn giả.
            ev['task_text'] = []
        if fields['deadline_iso']:
            value = date.fromisoformat(fields['deadline_iso'])
            if not fields['deadline_raw'] or str(value.year) not in fields['deadline_raw']:
                raise ValueError('Ngày chuẩn cần thời hạn gốc có năm rõ; chưa đủ căn cứ thì để ISO trống.')
        state = copy.deepcopy(self.state)
        task = next((t for t in state['tasks'][self.role] if t['task_id'] == task_id and t['lifecycle'] == 'active'), None)
        if task_id is not None and (task is None or task['unit_id'] != unit_id):
            raise ValueError('Task không thuộc unit/vai trò hiện hành.')
        if task is None:
            task = dict(task_id='HOLDOUT_TASK_' + self.role + '_' + uuid.uuid4().hex,
                        unit_id=unit_id, document_id=unit['document_id'], lifecycle='active', derived_from=[])
            state['tasks'][self.role].append(task)
        task.update(fields=fields, evidence=ev, anchor_segment_ids=list(dict.fromkeys(anchors)),
                    reviewer_id=reviewer.strip(), rationale=rationale.strip(), updated_utc=now(),
                    label_status='reviewed_draft', machine_proposal=False,
                    task_text_evidence_kind='exact_source_span' if ev['task_text'] else 'human_normalization_from_source_quote')
        state['labels'][self.role].pop(unit_id, None)
        self.invalidate_documents(state, [unit_id])
        self.keep_for_annotation(state, unit_id, reviewer, rationale)
        self.commit(state, 'save_human_task', [unit_id, task['task_id']], reviewer, rationale)
        return task['task_id']

    def delete_tasks(self, task_ids, reviewer, rationale):
        state = copy.deepcopy(self.state)
        found = [t for t in state['tasks'][self.role] if t['task_id'] in task_ids and t['lifecycle'] == 'active']
        if len(found) != len(set(task_ids)):
            raise ValueError('Chọn task active của đúng vai trò.')
        for task in found:
            task['lifecycle'] = 'deleted'
            state['labels'][self.role].pop(task['unit_id'], None)
        self.invalidate_documents(state, [t['unit_id'] for t in found])
        self.commit(state, 'delete_tasks', task_ids, reviewer, rationale)

    def derive_tasks(self, task_ids, texts, reviewer, rationale):
        """Tách/gộp chỉ tạo bản nháp mới; trường nguồn phải được người duyệt chốt lại."""
        parents = [t for t in self.tasks() if t['task_id'] in task_ids]
        if not parents or len(parents) != len(set(task_ids)) or len({t['unit_id'] for t in parents}) != 1:
            raise ValueError('Chọn task cùng unit và đúng vai trò.')
        if not texts or any(not t.strip() for t in texts) or (len(parents) == 1 and len(texts) < 2):
            raise ValueError('Cần ít nhất hai phần để tách, hoặc nhiều task để gộp.')
        state = copy.deepcopy(self.state)
        unit_id = parents[0]['unit_id']
        state['labels'][self.role].pop(unit_id, None)
        self.invalidate_documents(state, [unit_id])
        for t in state['tasks'][self.role]:
            if t['task_id'] in task_ids:
                t['lifecycle'] = 'superseded'
        children = []
        for text in texts:
            key = 'HOLDOUT_TASK_' + self.role + '_' + uuid.uuid4().hex
            fields = dict.fromkeys(FIELDS, '')
            fields['task_text'] = text.strip()
            state['tasks'][self.role].append(dict(task_id=key, unit_id=unit_id, document_id=parents[0]['document_id'],
                lifecycle='active', derived_from=task_ids, fields=fields, evidence={}, anchor_segment_ids=[],
                label_status='draft', reviewer_id=reviewer, rationale=rationale, machine_proposal=False))
            children.append(key)
        self.commit(state, 'derive_human_tasks', task_ids + children, reviewer, rationale)
        return children

    def finish_units(self, ids, reviewer, rationale, no_tasks=False, source_checked=False):
        if not ids or not source_checked:
            raise ValueError('Cần xác nhận đã kiểm tra nguồn các unit đang chọn.')
        state = copy.deepcopy(self.state)
        for key in ids:
            self.unit(key, state)
            tasks = self.tasks(key, state)
            if no_tasks and tasks:
                raise ValueError('Đoạn đã có task; xem lại/xóa task bằng quyết định riêng trước khi chốt không nhiệm vụ.')
            if not no_tasks and (not tasks or any(t['label_status'] != 'reviewed_draft' for t in tasks)):
                raise ValueError('Lưu/xác nhận các trường của mọi task trong đoạn trước khi chốt.')
            if no_tasks and state['labels'][self.role].get(key, {}).get('task_present') == '1':
                raise ValueError('Đã có nhãn dương trước đây; cần rà riêng trước khi đổi thành không nhiệm vụ.')
            self.keep_for_annotation(state, key, reviewer, rationale)
            state['labels'][self.role][key] = dict(task_present='0' if no_tasks else '1',
                commune_relevance='0' if no_tasks else str(int(any(t['fields']['commune_relevance'] == '1' for t in tasks))),
                annotator_id=reviewer.strip(), label_status='draft', notes=rationale.strip(),
                task_inventory_complete=True, updated_utc=now())
        self.invalidate_documents(state, ids)
        self.commit(state, 'confirm_no_tasks' if no_tasks else 'finish_task_inventory', ids, reviewer, rationale)

    def mark_document(self, document_id, reviewer, rationale):
        units = self.active_units(document_id)
        if any(not self.state['labels'][self.role].get(u['annotation_unit_id'], {}).get('task_inventory_complete') for u in units):
            raise ValueError('Còn unit trong tài liệu chưa chốt nhiệm vụ/không nhiệm vụ.')
        original_ids = {x['source_unit_id'] for u in units for x in self.state['units'][u['annotation_unit_id']]['ranges']}
        if any(self.state['qc'].get(k, {}).get('status') in {'pending', 'needs_source_check'} for k in original_ids):
            raise ValueError('Tài liệu còn vấn đề nguồn/phân đoạn chưa xử lý.')
        state = copy.deepcopy(self.state)
        state['document_checks'][self.role][document_id] = dict(all_source_pages_checked=True,
            reviewer_id=reviewer, rationale=rationale, updated_utc=now())
        self.commit(state, 'confirm_document_coverage', [document_id], reviewer, rationale)

    def reopen_unit(self, unit_id, reviewer, rationale):
        self.unit(unit_id)
        state = copy.deepcopy(self.state)
        state['labels'][self.role].pop(unit_id, None)
        self.invalidate_documents(state, [unit_id])
        self.commit(state, 'reopen_unit_labels', [unit_id], reviewer, rationale)

    def progress(self):
        active = self.active_units()
        done = sum(self.state['labels'][self.role].get(u['annotation_unit_id'], {}).get('task_inventory_complete', False) for u in active)
        return dict(role=self.role, units=len(active), units_completed=done,
            qc_pending=sum(q['status'] in {'pending', 'needs_source_check'} for q in self.state['qc'].values()),
            qc_total=len(self.state['qc']), qc_groups=len(self.groups()), tasks=len(self.tasks()),
            tasks_reviewed=sum(t['label_status'] == 'reviewed_draft' for t in self.tasks()),
            documents_checked=len(self.state['document_checks'][self.role]), documents=len(self.documents),
            machine_predictions_used=False, gold_approved=False)

    def export(self):
        if self.lock is None or not self.lock.is_file():
            raise ValueError('Cần khóa phiên trước khi xuất nhãn.')
        self.check_sources()
        if io.sha256(self.state_path) != self.expected_hash:
            raise ValueError('Phiên đã đổi; mở lại trước khi xuất.')
        folder = self.path / 'exports' / (datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f') + '_' + self.role)
        folder.mkdir(parents=True, exist_ok=False)
        units, mapping, tasks = [], [], []
        for source in self.active_units():
            key = source['annotation_unit_id']
            label = self.state['labels'][self.role].get(key, {})
            units.append(dict(source, **{k: label.get(k, '') for k in ['task_present', 'commune_relevance', 'annotator_id', 'label_status', 'notes']},
                              task_inventory_complete=str(int(label.get('task_inventory_complete', False)))))
            for part in self.state['units'][key]['ranges']:
                original = self.source_units[part['source_unit_id']]
                mapping.append(dict(annotation_unit_id=key, document_id=source['document_id'], **part,
                                    member_segment_ids=original['member_segment_ids'], coordinate='original_unit_text'))
        for task in self.tasks():
            if task['label_status'] != 'reviewed_draft':
                continue
            tasks.append(dict(task_id=task['task_id'], annotation_unit_id=task['unit_id'], document_id=task['document_id'],
                **task['fields'], evidence_json=json.dumps(task['evidence'], ensure_ascii=False),
                source_location=';'.join(dict.fromkeys(e['source_location'] for e in task['evidence']['source_text'])),
                evidence_source=json.dumps(task['evidence']['source_text'], ensure_ascii=False),
                task_text_evidence_kind=task.get('task_text_evidence_kind', 'human_normalization_from_source_quote'),
                anchor_segment_ids=';'.join(task['anchor_segment_ids']), reviewer_id=task['reviewer_id'],
                rationale=task['rationale'], label_status='reviewed_draft',
                gold_unit='', routing_as_of='', evidence_unit='', research_status='HUMAN_TASK_REVIEW_NOT_GOLD'))
        io.write_csv_atomic(folder / ('units_annotator' + self.role + '.csv'), list(units[0]), units)
        io.write_csv_atomic(folder / 'unit_mapping.csv', list(mapping[0]), mapping)
        task_headers = ['task_id', 'annotation_unit_id', 'document_id', *FIELDS, 'source_location', 'evidence_source',
                        'task_text_evidence_kind', 'evidence_json', 'anchor_segment_ids',
                        'reviewer_id', 'rationale', 'label_status', 'gold_unit', 'routing_as_of', 'evidence_unit', 'research_status']
        io.write_csv_atomic(folder / ('tasks_annotator' + self.role + '.csv'), task_headers, tasks)
        write_json(folder / 'export_manifest.json', dict(progress=self.progress(), state_sha256=self.expected_hash,
            source_manifest_sha256=self.manifest_hash, scope='ROLE_' + self.role + '_HUMAN_REVIEW_DRAFT_ONLY',
            outputs={p.name: io.sha256(p) for p in folder.iterdir() if p.is_file()}, gold_approved=False))
        return folder
