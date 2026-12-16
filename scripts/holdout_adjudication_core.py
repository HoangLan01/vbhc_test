"""Đối soát A/B holdout trên bản dẫn xuất; không sửa nhãn gốc hay tự duyệt gold."""
import copy
import json
import shutil
import uuid
from pathlib import Path

import holdout_annotation_core as human

ROOT = human.ROOT
FOLDER = 'holdout_adjudication_v1'


def signature(task):
    """So sánh trường và span, không lấy ID/người gán làm bất đồng nội dung."""
    return json.dumps(dict(fields=task['fields'], evidence=task['evidence']), sort_keys=True, ensure_ascii=False)


def compare(source):
    result = {}
    for unit in source.active_units():
        key = unit['annotation_unit_id']
        labels = {r: source.state['labels'][r].get(key, {}) for r in ['A', 'B']}
        tasks = {r: [t for t in source.state['tasks'][r] if t['lifecycle'] == 'active' and t['unit_id'] == key]
                 for r in ['A', 'B']}
        for role, label in labels.items():
            if not label.get('task_inventory_complete'):
                raise ValueError('A/B chưa hoàn tất mọi đoạn; chưa mở đối soát.')
            pair = (label.get('task_present'), label.get('commune_relevance'))
            if pair not in {('0', '0'), ('1', '0'), ('1', '1')}:
                raise ValueError('Nhãn A/B không hợp lệ.')
            ts = tasks[role]
            expected = ('1', str(int(any(t['fields']['commune_relevance'] == '1' for t in ts)))) if ts else ('0', '0')
            if pair != expected or any(t['label_status'] != 'reviewed_draft' for t in ts):
                raise ValueError('Nhãn đoạn và danh mục nhiệm vụ A/B chưa khớp.')
        a, b = labels['A'], labels['B']
        reason = ''
        if a['task_present'] != b['task_present']:
            reason = 'task_presence_disagreement'
        elif a['commune_relevance'] != b['commune_relevance']:
            reason = 'commune_scope_disagreement'
        elif sorted(map(signature, tasks['A'])) != sorted(map(signature, tasks['B'])):
            reason = 'task_records_differ'
        result[key] = dict(document_id=unit['document_id'], reason=reason,
                           positive=bool(tasks['A'] or tasks['B']))
    if source.progress()['qc_pending']:
        raise ValueError('Còn QC nguồn/phân đoạn chưa xử lý.')
    return result


def initialize(batch=human.DEFAULT_BATCH, root=ROOT):
    root, batch = Path(root).resolve(), Path(batch).resolve()
    parent = batch / human.DIRECTORY
    path = parent / FOLDER
    if path.exists():
        # Mở lại không được thay snapshot hoặc làm mất quyết định đã lưu.
        Session(path, root=root)
        return path
    source = human.Session(parent / human.FOLDER, 'A', root)
    queue = compare(source)
    lock = human.io.acquire_lock(path)
    try:
        if path.exists():
            Session(path, root=root)
            return path
        stage = parent / ('.' + FOLDER + '_' + uuid.uuid4().hex + '.tmp')
        stage.mkdir()
        for name in ['source_units.csv', 'source_segments.csv', 'source_documents.csv']:
            shutil.copy2(source.path / name, stage / name)
        shutil.copy2(source.state_path, stage / 'independent_AB_state.json')
        if human.io.sha256(stage / 'independent_AB_state.json') != source.expected_hash:
            raise ValueError('A/B đổi trong lúc chuẩn bị; chưa tạo phiên đối soát.')
        state = copy.deepcopy(source.state)
        state.update(revision=0, decisions={}, seed_origins={})
        state['labels']['B'], state['tasks']['B'] = {}, []
        state['document_checks'] = {'A': {}, 'B': {}}
        for key, item in queue.items():
            state['seed_origins'][key] = 'A'
            if item['reason']:
                state['labels']['A'].pop(key, None)
            else:
                state['labels']['A'][key]['source'] = 'independent_AB_agreement_reused_draft'
        human.write_json(stage / 'state.json', state)
        bindings = dict(source.manifest['source_bindings'])
        bindings.update({str((source.path / name).relative_to(root)): human.io.sha256(source.path / name)
                         for name in ['manifest.json', 'state.json']})
        manifest = dict(created_utc=human.now(), source_bindings=bindings,
            immutable_hashes={name: human.io.sha256(stage / name) for name in
                              ['source_units.csv', 'source_segments.csv', 'source_documents.csv', 'independent_AB_state.json']},
            initial_state_sha256=human.io.sha256(stage / 'state.json'), comparison=queue,
            source_state_sha256=source.expected_hash, source_revision=source.state['revision'],
            machine_predictions_used=False, gold_approved=False,
            research_status='HOLDOUT_AB_ADJUDICATION_DRAFT_NOT_GOLD')
        human.write_json(stage / 'manifest.json', manifest)
        source.check_sources()
        if human.io.sha256(source.state_path) != source.expected_hash:
            raise ValueError('A/B vừa thay đổi; giữ nguyên dữ liệu và kiểm tra lại.')
        stage.rename(path)
    finally:
        human.io.release_lock(lock)
    return path


class Session(human.Session):
    allowed_folder = FOLDER

    def __init__(self, path, role='A', root=ROOT):
        if role != 'A':
            raise ValueError('Phiên đối soát chỉ có một bản quyết định, không phải người gán A/B mới.')
        super().__init__(path, role, root)
        self.independent = human.read_json(self.path / 'independent_AB_state.json')
        self.comparison = self.manifest['comparison']

    def original_tasks(self, key, role):
        if role not in {'A', 'B'}:
            raise ValueError('Chọn A hoặc B.')
        return [copy.deepcopy(t) for t in self.independent['tasks'][role]
                if t['unit_id'] == key and t['lifecycle'] == 'active']

    def commit(self, state, action, ids, reviewer, rationale):
        # Sửa nhiệm vụ phải hủy xác nhận cũ; lịch sử/backup vẫn giữ quyết định trước.
        if action in {'save_human_task', 'delete_tasks', 'derive_human_tasks', 'reopen_unit_labels'}:
            affected = {k for k in ids if k in state['units']}
            affected.update(t['unit_id'] for t in state['tasks']['A'] if t['task_id'] in ids)
            for key in affected:
                state['decisions'].pop(key, None)
                state['seed_origins'][key] = 'edited'
        super().commit(state, action, ids, reviewer, rationale)

    def load_side(self, key, role, reviewer, rationale):
        """Chỉ nạp vào bản sửa; chưa phải quyết định của adjudicator."""
        self.unit(key)
        chosen = self.original_tasks(key, role)
        state = copy.deepcopy(self.state)
        for task in state['tasks']['A']:
            if task['unit_id'] == key and task['lifecycle'] == 'active':
                task['lifecycle'] = 'superseded'
        existing = {t['task_id']: i for i, t in enumerate(state['tasks']['A'])}
        for task in chosen:
            task['adjudication_seed_role'] = role
            if task['task_id'] in existing:
                state['tasks']['A'][existing[task['task_id']]] = task
            else:
                state['tasks']['A'].append(task)
        state['labels']['A'].pop(key, None)
        state['decisions'].pop(key, None)
        state['seed_origins'][key] = role
        self.invalidate_documents(state, [key])
        self.commit(state, 'load_independent_side_' + role, [key], reviewer, rationale)

    def finish_units(self, *args, **kwargs):
        raise ValueError('Dùng nút Chốt đối soát và xác nhận đã rà nguồn/các trường.')

    def split_unit(self, *args, **kwargs):
        raise ValueError('Giữ mapping A/B khi đối soát; vấn đề ranh giới nguồn cần xử lý riêng.')

    merge_units = split_unit

    def adjudicate(self, key, reviewer, rationale, fields_checked, no_tasks=False):
        self.unit(key)
        if not fields_checked:
            raise ValueError('Xác nhận đã rà nguồn và các trường, kể cả trường để trống.')
        if not reviewer.strip() or not rationale.strip():
            raise ValueError('Nhập mã người duyệt và lý do chốt theo nguồn.')
        ts = self.tasks(key)
        if no_tasks and ts:
            raise ValueError('Bản sửa còn nhiệm vụ: nạp bên không có nhiệm vụ hoặc loại task trước khi chốt âm.')
        if not no_tasks and (not ts or any(t['label_status'] != 'reviewed_draft' for t in ts)):
            raise ValueError('Lưu đủ các task/trường trước khi chốt; nếu không có task dùng F5.')
        state = copy.deepcopy(self.state)
        state['labels']['A'][key] = dict(task_present='0' if no_tasks else '1',
            commune_relevance='0' if no_tasks else str(int(any(t['fields']['commune_relevance'] == '1' for t in ts))),
            annotator_id=reviewer.strip(), label_status='draft', notes=rationale.strip(),
            task_inventory_complete=True, source='human_adjudication', updated_utc=human.now())
        state['decisions'][key] = dict(reviewer_id=reviewer.strip(), rationale=rationale.strip(),
            fields_and_absences_checked=True, source_checked=True, updated_utc=human.now(),
            selected_origin=state['seed_origins'].get(key, 'edited'), label_status='reviewed_draft')
        self.invalidate_documents(state, [key])
        self.commit(state, 'adjudicate_unit', [key] + [t['task_id'] for t in ts], reviewer, rationale)

    def mark_document(self, document_id, reviewer, rationale):
        if any(self.comparison[u['annotation_unit_id']]['positive'] and
               u['annotation_unit_id'] not in self.state['decisions'] for u in self.active_units(document_id)):
            raise ValueError('Còn đoạn dương A/B chưa được đối soát trường/kiểm tra trường trống.')
        super().mark_document(document_id, reviewer, rationale)

    def progress(self):
        result = super().progress()
        queue = self.manifest['comparison']
        decisions = self.state.get('decisions', {})
        mandatory = [k for k, q in queue.items() if q['reason']]
        positive = [k for k, q in queue.items() if q['positive']]
        result.update(mandatory_total=len(mandatory), mandatory_done=sum(k in decisions for k in mandatory),
            positive_fields_total=len(positive), positive_fields_done=sum(k in decisions for k in positive),
            adjudication_draft=True)
        return result

    def export(self):
        folder = super().export()
        for kind in ['units', 'tasks']:
            (folder / (kind + '_annotatorA.csv')).rename(folder / (kind + '_adjudicated_draft.csv'))
        rows = []
        for unit in self.active_units():
            key = unit['annotation_unit_id']
            decision = self.state['decisions'].get(key, {})
            rows.append(dict(annotation_unit_id=key, document_id=unit['document_id'],
                conflict_reason=self.comparison[key]['reason'],
                task_fields_review_required=str(int(self.comparison[key]['positive'])),
                review_status='reviewed_draft' if decision else 'pending' if
                    self.comparison[key]['reason'] or self.comparison[key]['positive'] else 'agreement_reused_draft',
                reviewer_id=decision.get('reviewer_id', ''), rationale=decision.get('rationale', ''),
                selected_origin=decision.get('selected_origin', ''),
                fields_and_absences_checked=str(int(decision.get('fields_and_absences_checked', False)))))
        human.io.write_csv_atomic(folder / 'adjudication_review.csv', list(rows[0]), rows)
        manifest = human.read_json(folder / 'export_manifest.json')
        manifest.update(scope='HOLDOUT_AB_ADJUDICATED_DRAFT_NOT_APPROVED', progress=self.progress(),
            document_checks=self.state['document_checks']['A'],
            ready_for_human_acceptance=self.progress()['mandatory_done'] == self.progress()['mandatory_total'] and
                self.progress()['positive_fields_done'] == self.progress()['positive_fields_total'] and
                self.progress()['documents_checked'] == self.progress()['documents'], gold_approved=False)
        manifest['outputs'] = {p.name: human.io.sha256(p) for p in folder.iterdir()
                               if p.is_file() and p.name != 'export_manifest.json'}
        human.write_json(folder / 'export_manifest.json', manifest)
        return folder
