"""Review trường nhiệm vụ và phòng xử lý cùng luồng, giữ nguyên gold cấp đoạn."""
import copy
import hashlib
import json
import re
import shutil
import uuid
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path

import holdout_annotation_core as human
import task_workbench_core as routing
from prepare_holdout_review_packet import check_task

ROOT = human.ROOT
FOLDER = 'task_gold_review_v1'
PACKET = 'holdout_adjudication_v1/review_packets/20261211_083721_562941'


def fingerprint(task):
    data = {k: task.get(k) for k in ['task_id', 'unit_id', 'related_unit_ids', 'fields', 'evidence', 'anchor_segment_ids']}
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()


def validate_deadline(fields):
    """ISO chỉ là mốc có đủ ngày/tháng/năm trong nguyên văn, không đoán từ năm."""
    if not fields.get('deadline_iso'):
        return
    expected=date.fromisoformat(fields['deadline_iso'])
    raw=fields.get('deadline_raw','')
    dates=set()
    for day,month,year in re.findall(r'(?<!\d)(\d{1,2})\s*[/.-]\s*(\d{1,2})\s*[/.-]\s*(\d{4})(?!\d)',raw):
        dates.add(date(int(year),int(month),int(day)))
    for day,month,year in re.findall(r'ngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})',raw,re.I):
        dates.add(date(int(year),int(month),int(day)))
    for value in re.findall(r'(?<!\d)\d{4}-\d{2}-\d{2}(?!\d)',raw):
        dates.add(date.fromisoformat(value))
    if dates!={expected}:
        raise ValueError('Ngày ISO phải khớp một mốc ngày/tháng/năm rõ trong thời hạn gốc; thiếu hoặc nhiều mốc thì để ISO trống.')


def explicit_actor_in_quote(text, with_span=False):
    """Gợi ý QC từ cụm chủ thể trực tiếp trong quote, không suy phòng xử lý."""
    org=r'(?:Thanh tra|Sở|Phòng|Văn phòng|UBND|Ủy ban nhân dân)'
    patterns=[
        rf'(?:Giao|Yêu cầu|Đề nghị)\s+({org}[^;\n]{{1,350}}?)\s+(?:chủ động|chủ trì|phối hợp|rà soát|khẩn trương|tổ chức|làm đầu mối|quan tâm)(?:\b|,)',
        rf'Trách nhiệm của\s+({org}[^;\n]{{1,140}}?)\s+Chủ trì\b',
        r'(Mỗi xã,\s*phường)\s+lựa chọn\b',
        r'(các cơ sở giáo dục[^;\n]{1,120}?)\s+có trách nhiệm\b',
        r'(Các sở,\s*ban,\s*ngành và UBND các xã,\s*phường)\s+(?:tổng hợp|chuẩn bị)\b']
    for pattern in patterns:
        match=re.search(pattern,text,re.I)
        if match:
            value=match[1];start,end=match.span(1)
            start+=len(value)-len(value.lstrip());end-=len(value)-len(value.rstrip())
            return dict(value=text[start:end],start=start,end=end) if with_span else text[start:end]
    return None if with_span else ''


def explicit_product_in_quote(text):
    """QC các cụm sản phẩm có động từ tạo/chuẩn bị rõ, không lấy tên báo cáo viện dẫn."""
    patterns=[r'chuẩn bị đầy đủ\s+(báo cáo,\s*hồ sơ,\s*tài liệu(?: có liên quan)?)',
              r'xây dựng\s+(lịch hoạt động định kỳ)',
              r'xây dựng\s+(kho tư liệu,\s*ấn phẩm(?: giới thiệu mô hình tiêu biểu(?: của Thành phố)?)?)',
              r'chuẩn bị\s+(kế hoạch năm\s+\d{4})']
    for pattern in patterns:
        match=re.search(pattern,text,re.I)
        if match:return dict(value=match[1],start=match.start(1),end=match.end(1))
    return None


def initialize(batch=human.DEFAULT_BATCH, root=ROOT, packet=None, config=None, routing_as_of='2026-12-15'):
    root, batch = Path(root).resolve(), Path(batch).resolve()
    if not batch.is_relative_to(root / 'data/annotations/research_refresh'):
        raise ValueError('Chỉ tạo review task trong lô research_refresh.')
    date.fromisoformat(routing_as_of)
    parent = batch / human.DIRECTORY
    path = parent / FOLDER
    if path.exists():
        Session(path, root=root)
        return path
    packet = Path(packet).resolve() if packet else parent / PACKET
    if not packet.is_relative_to(parent):
        raise ValueError('Gói nguồn nằm ngoài holdout.')
    config = Path(config).resolve() if config else root / 'config/units.json'
    cfg = human.read_json(config)
    routing.validate_config(cfg, root)
    if not cfg.get('confirmed'):
        raise ValueError('Cần cấu hình chức năng/hiệu lực đã được xác nhận.')
    approval = human.read_json(packet / 'accepted_unit_labels/approval_manifest.json')
    pm = human.read_json(packet / 'packet_manifest.json')
    if (approval['scope'] != 'UNIT_LABELS_ONLY'
            or human.io.sha256(packet / 'packet_manifest.json') != approval['packet_manifest_sha256']
            or human.io.sha256(packet / 'accepted_unit_labels/units_approved.csv') != approval['units_sha256']):
        raise ValueError('Chưa có nhãn unit approved đúng gói.')
    source_path = packet.parent.parent
    bindings = dict(pm['source_bindings'])
    for name, digest in pm['outputs'].items():
        if Path(name).name != name:
            raise ValueError('Đường dẫn gói không hợp lệ.')
        bindings[str((packet / name).relative_to(root))] = digest
    for p in [packet / 'packet_manifest.json', packet / 'accepted_unit_labels/approval_manifest.json',
              packet / 'accepted_unit_labels/units_approved.csv', source_path / 'manifest.json']:
        bindings[str(p.relative_to(root))] = human.io.sha256(p)
    if bindings[str((source_path / 'manifest.json').relative_to(root))] != pm['source_manifest_sha256']:
        raise ValueError('Snapshot nguồn khác gói.')
    original = human.read_json(source_path / 'manifest.json')
    for name, digest in original['immutable_hashes'].items():
        bindings[str((source_path / name).relative_to(root))] = digest
    for unit in cfg['units']:
        bindings[unit['source_file']] = unit['source_sha256']
    for name, digest in bindings.items():
        if human.io.sha256(root / name) != digest:
            raise ValueError('Nguồn gói đã đổi: ' + Path(name).name)
    lock = human.io.acquire_lock(path)
    try:
        if path.exists():
            return path
        stage = parent / ('.' + FOLDER + '_' + uuid.uuid4().hex + '.tmp')
        stage.mkdir()
        for name in ['source_units.csv', 'source_segments.csv', 'source_documents.csv']:
            shutil.copy2(source_path / name, stage / name)
        shutil.copy2(packet / 'accepted_unit_labels/units_approved.csv', stage / 'approved_units_snapshot.csv')
        shutil.copy2(config, stage / 'units_config.json')
        seed = human.read_json(packet / 'human_state_at_packet.json')
        state = dict(version=1, revision=0, units=copy.deepcopy(seed['units']), qc=copy.deepcopy(seed['qc']),
            labels={'A': {}, 'B': {}}, tasks={'A': [], 'B': []}, document_checks={'A': {}, 'B': {}},
            field_reviews={}, routing_reviews={}, default_routing_as_of=routing_as_of)
        approved_units = human.io.read_csv_rows(stage / 'approved_units_snapshot.csv', True)[1]
        for u in approved_units:
            state['labels']['A'][u['annotation_unit_id']] = dict(task_present=u['task_present'],
                commune_relevance=u['commune_relevance'], annotator_id=u.get('approved_by', ''),
                label_status='reused_unit_label', notes='Tái dùng nhãn unit đã nghiệm thu; không tự chứng nhận đủ task/PDF.',
                task_inventory_complete=u['task_present'] == '0', source='approved_unit_label_reuse')
        previous = {t['task_id']: t for t in seed['tasks']['A'] if t['lifecycle'] == 'active'}
        suggestions_path = packet / 'field_suggestions.json'
        suggestions = human.read_json(suggestions_path) if suggestions_path.is_file() else []
        applied, reused = 0, 0
        for row in human.io.read_csv_rows(packet / 'tasks_candidate.csv', True)[1]:
            task = dict(task_id=row['task_id'], unit_id=row['annotation_unit_id'], document_id=row['document_id'],
                related_unit_ids=[row['annotation_unit_id']], lifecycle='active', derived_from=[],
                fields={f: row.get(f, '') for f in human.FIELDS}, evidence=json.loads(row['evidence_json']),
                anchor_segment_ids=row['anchor_segment_ids'].split(';'), label_status='draft', reviewer_id='',
                rationale='', machine_proposal=True, proposal_origin=row.get('provenance', 'reused_candidate'))
            old = previous.get(task['task_id'])
            decision = seed.get('decisions', {}).get(task['unit_id'], {})
            prior_review = (row.get('label_status') == 'reviewed_draft' and old and
                old['fields'] == task['fields'] and old['evidence'] == task['evidence'] and
                decision.get('fields_and_absences_checked'))
            if prior_review:
                task.update(label_status='reviewed_draft', reviewer_id=decision['reviewer_id'],
                            rationale=decision['rationale'], machine_proposal=False)
                state['field_reviews'][task['task_id']] = dict(task_sha256=fingerprint(task),
                    reviewer_id=decision['reviewer_id'], rationale=decision['rationale'],
                    source_checked=True, absences_checked=True, reused_prior_review=True)
                reused += 1
            else:
                for hint in suggestions:
                    if hint['task_id'] == task['task_id'] and not task['fields'].get(hint['field']):
                        task['fields'][hint['field']] = hint['proposed_value']
                        task['evidence'][hint['field']] = hint['evidence']
                        task['anchor_segment_ids'] = list(dict.fromkeys(task['anchor_segment_ids'] +
                            [e['segment_id'] for e in hint['evidence']]))
                        applied += 1
            state['tasks']['A'].append(task)
        if len({t['task_id'] for t in state['tasks']['A']}) != len(state['tasks']['A']):
            raise ValueError('Task nguồn trùng ID.')
        human.write_json(stage / 'state.json', state)
        manifest = dict(created_utc=human.now(), source_bindings=bindings,
            immutable_hashes={n: human.io.sha256(stage / n) for n in
                ['source_units.csv', 'source_segments.csv', 'source_documents.csv', 'approved_units_snapshot.csv', 'units_config.json']},
            initial_state_sha256=human.io.sha256(stage / 'state.json'), machine_predictions_used=False,
            machine_assisted_annotation=True, seed_tasks=len(state['tasks']['A']), reused_field_reviews=reused,
            field_suggestions_applied=applied, routing_as_of_default=routing_as_of,
            routing_protocol='Tasks reviewed against catalog effective on the separately confirmed routing date, not historical document date.',
            research_status='TASK_FIELDS_AND_ROUTING_REVIEW_DRAFT_NOT_GOLD')
        human.write_json(stage / 'manifest.json', manifest)
        for name, digest in bindings.items():
            if human.io.sha256(root / name) != digest:
                raise ValueError('Nguồn đổi trong lúc tạo phiên task.')
        stage.rename(path)
    finally:
        human.io.release_lock(lock)
    return path


class Session(human.Session):
    allowed_folder = FOLDER

    def __init__(self, path, role='A', root=ROOT):
        if role != 'A':
            raise ValueError('Tool này là review task cuối, không phải vai trò gán A/B mới.')
        self._capturing = False
        super().__init__(path, role, root)
        self.config = human.read_json(self.path / 'units_config.json')
        routing.validate_config(self.config, self.root)
        self.config_hash = self.manifest['immutable_hashes']['units_config.json']
        self.unit_gold = {r['annotation_unit_id']: r for r in human.io.read_csv_rows(self.path / 'approved_units_snapshot.csv', True)[1]}
        self.segment_units = {}
        for unit in self.active_units():
            for segment in unit['member_segment_ids'].split(';'):
                self.segment_units.setdefault(segment, []).append(unit['annotation_unit_id'])
        for task in self.tasks():
            check_task(self, task)

    def field_done(self, task, state=None):
        state = state or self.state
        review = state.get('field_reviews', {}).get(task['task_id'], {})
        return bool(review.get('source_checked') and review.get('absences_checked') and
                    review.get('task_sha256') == fingerprint(task))

    def route_done(self, task, state=None):
        state = state or self.state
        review = state.get('routing_reviews', {}).get(task['task_id'], {})
        return bool(review.get('reviewer_id') and review.get('task_sha256') == fingerprint(task)
                    and review.get('units_config_sha256') == self.config_hash)

    def related_units(self, task):
        return list(dict.fromkeys([task['unit_id']] + task.get('related_unit_ids', [])))

    def commit(self, state, action, ids, reviewer, rationale):
        if action in {'save_human_task', 'delete_tasks', 'derive_human_tasks', 'merge_cross_unit_tasks'}:
            affected = [t for t in state['tasks']['A'] if t['task_id'] in ids]
            for task in affected:
                previous = next((t for t in self.state['tasks']['A'] if t['task_id']==task['task_id']), None)
                keys = self.related_units(task) + (self.related_units(previous) if previous else [])
                if action == 'save_human_task':
                    quoted = [u for ref in task.get('evidence', {}).get('source_text', [])
                              for u in self.segment_units.get(ref['segment_id'], [])]
                    task['related_unit_ids'] = list(dict.fromkeys([task['unit_id']] + quoted))
                    keys += task['related_unit_ids']
                state['field_reviews'].pop(task['task_id'], None)
                state['routing_reviews'].pop(task['task_id'], None)
                for key in keys:
                    state['labels']['A'].pop(key, None)
                self.invalidate_documents(state, keys)
            if affected:
                self.invalidate_documents(state, [k for t in affected for k in self.related_units(t)])
        if self._capturing:
            self._captured_state = state
            return
        super().commit(state, action, ids, reviewer, rationale)

    def split_unit(self, *args, **kwargs):
        raise ValueError('Giữ nguyên unit nguồn; tách/gộp nhiệm vụ với lineage thay vì đổi nhãn đoạn đã khóa.')

    merge_units = split_unit

    def suggestion(self, task_id, as_of):
        task = next(t for t in self.tasks() if t['task_id'] == task_id)
        return routing.route(task, self.config, self.config_hash, as_of)

    def routing_review(self, task, mode, unit_id, cooperating, as_of, evidence_unit, reviewer, rationale):
        if mode not in {'assigned', 'abstain', 'outside_scope'}:
            raise ValueError('Chọn giao phòng, chưa đủ căn cứ hoặc ngoài cấp xã.')
        if not as_of:
            raise ValueError('Nhập thời điểm phân luồng riêng, không tự lấy ngày văn bản.')
        date.fromisoformat(as_of)
        if mode == 'outside_scope' and task['fields']['commune_relevance'] != '0':
            raise ValueError('Task còn thuộc cấp xã; chọn phòng hoặc chưa đủ căn cứ.')
        if mode != 'outside_scope' and task['fields']['commune_relevance'] != '1':
            raise ValueError('Nhiệm vụ ngoài cấp xã không gán phòng nội bộ.')
        units = {u['unit_id']: u for u in self.config['units']}
        cooperating = list(dict.fromkeys(cooperating))
        if mode == 'assigned':
            if unit_id not in units or not evidence_unit.strip():
                raise ValueError('Chọn phòng chủ trì và căn cứ chức năng/phần việc.')
            if unit_id in cooperating or any(k not in units for k in cooperating):
                raise ValueError('Phòng phối hợp không hợp lệ hoặc trùng chủ trì.')
            for key in [unit_id] + cooperating:
                u = units[key]
                if as_of < u['valid_from'] or (u.get('valid_to') and as_of > u['valid_to']):
                    raise ValueError('Phòng chưa có hiệu lực tại thời điểm phân luồng.')
        elif unit_id or cooperating:
            raise ValueError('Chưa đủ căn cứ/ngoài cấp xã phải để trống phòng.')
        assistance=routing.route(task,self.config,self.config_hash,as_of)
        return dict(mode=mode, gold_unit=unit_id if mode == 'assigned' else '', cooperating_units=cooperating,
            routing_as_of=as_of, evidence_unit=evidence_unit.strip() if mode == 'assigned' else rationale.strip(),
            reviewer_id=reviewer.strip(), rationale=rationale.strip(), updated_utc=human.now(),
            task_sha256=fingerprint(task), units_config_sha256=self.config_hash,
            authority_source=units[unit_id]['authority_source'] if mode == 'assigned' else '',
            source_file=units[unit_id]['source_file'] if mode == 'assigned' else '',
            source_sha256=units[unit_id]['source_sha256'] if mode == 'assigned' else '',
            cooperating_sources=[dict(unit_id=key,authority_source=units[key]['authority_source'],
                source_file=units[key]['source_file'],source_sha256=units[key]['source_sha256']) for key in cooperating],
            suggestion_at_review=assistance, human_chose_despite_machine_abstention=mode=='assigned' and assistance['abstain'])

    def review_and_route(self, unit_id, fields, anchors, reviewer, rationale, task_id=None, evidence_overrides=None,
                         checked=False, mode='assigned', unit='', cooperating=(), as_of='', evidence_unit='', inventory_complete=False):
        if not checked or not reviewer.strip() or not rationale.strip():
            raise ValueError('Cần mã người duyệt, lý do và tick đã rà nguồn/trường/phân phòng.')
        validate_deadline(fields)
        self._capturing = True
        try:
            key = super().save_task(unit_id, fields, anchors, reviewer, rationale, task_id, evidence_overrides)
            state = self._captured_state
        finally:
            self._capturing = False
        task = next(t for t in state['tasks']['A'] if t['task_id'] == key)
        task.setdefault('related_unit_ids', [unit_id])
        review = self.routing_review(task, mode, unit, cooperating, as_of, evidence_unit, reviewer, rationale)
        state['field_reviews'][key] = dict(task_sha256=fingerprint(task), reviewer_id=reviewer.strip(),
            rationale=rationale.strip(), source_checked=True, absences_checked=True, updated_utc=human.now(),
            field_presence={f: 'stated' if task['fields'].get(f) else 'not_stated_after_source_review'
                            for f in ['source_actor', 'deadline_raw', 'deliverable']})
        state['routing_reviews'][key] = review
        if inventory_complete:
            self.close_inventories(state, self.related_units(task), reviewer, rationale)
        self.commit(state, 'review_task_fields_and_route', [unit_id, key], reviewer, rationale)
        return key

    def close_inventories(self, state, keys, reviewer, rationale):
        for key in keys:
            ts = [t for t in self.tasks(state=state) if key in self.related_units(t)]
            if all(self.field_done(t, state) and self.route_done(t, state) for t in ts):
                state['labels']['A'][key] = dict(task_present=str(int(bool(ts))),
                    commune_relevance=str(int(any(t['fields']['commune_relevance'] == '1' for t in ts))),
                    annotator_id=reviewer.strip(), label_status='reviewed_draft', notes=rationale.strip(),
                    task_inventory_complete=True, source='human_task_inventory_review', updated_utc=human.now())

    def finish_units(self, ids, reviewer, rationale, no_tasks=False, source_checked=False):
        if not source_checked:
            raise ValueError('Cần xác nhận đã rà đủ nhiệm vụ trong đoạn.')
        state = copy.deepcopy(self.state)
        for key in ids:
            self.unit(key)
            ts = [t for t in self.tasks() if key in self.related_units(t)]
            if no_tasks and ts:
                raise ValueError('Còn task trong đoạn: cần loại/ghép bằng quyết định riêng trước khi chốt âm.')
            if any(not self.field_done(t) or not self.route_done(t) for t in ts):
                raise ValueError('Còn task chưa rà trường và phòng trong đoạn.')
        self.close_inventories(state, ids, reviewer, rationale)
        self.invalidate_documents(state, ids)
        self.commit(state, 'confirm_task_inventory', ids, reviewer, rationale)

    def merge_across_units(self, task_ids, reviewer, rationale):
        parents = [t for t in self.tasks() if t['task_id'] in task_ids]
        if len(parents) < 2 or len(parents) != len(set(task_ids)) or len({t['document_id'] for t in parents}) != 1:
            raise ValueError('Chọn ít nhất hai task active trong cùng văn bản.')
        state = copy.deepcopy(self.state)
        keys = sorted({k for t in parents for k in self.related_units(t)}, key=lambda k:self.source_order[self.state['units'][k]['ranges'][0]['source_unit_id']])
        segments = sorted({s for k in keys for s in self.unit(k)['member_segment_ids'].split(';')}, key=self.segment_order.get)
        quote = '\n'.join(self.segments[k]['segment_text'] for k in segments)
        refs = [dict(segment_id=k, start=0, end=len(self.segments[k]['segment_text']),
            source_location=self.segments[k]['source_location'], coordinate='raw_segment_text') for k in segments]
        key = 'TASK_REVIEW_' + uuid.uuid4().hex
        fields = dict.fromkeys(human.FIELDS, '')
        fields.update(source_text=quote, task_text=quote,
                      commune_relevance=str(int(any(t['fields']['commune_relevance'] == '1' for t in parents))))
        for task in state['tasks']['A']:
            if task['task_id'] in task_ids:
                task['lifecycle'] = 'superseded'
        state['tasks']['A'].append(dict(task_id=key, unit_id=keys[0], related_unit_ids=keys,
            document_id=parents[0]['document_id'], lifecycle='active', derived_from=list(task_ids), fields=fields,
            evidence={'source_text': refs, 'task_text': copy.deepcopy(refs)}, anchor_segment_ids=segments,
            label_status='draft', reviewer_id='', rationale='', machine_proposal=False))
        self.commit(state, 'merge_cross_unit_tasks', list(task_ids) + [key], reviewer, rationale)
        return key

    def mark_document(self, document_id, reviewer, rationale):
        if any(not self.field_done(t) or not self.route_done(t) for t in self.tasks() if t['document_id'] == document_id):
            raise ValueError('Văn bản còn task chưa rà trường/phòng.')
        super().mark_document(document_id, reviewer, rationale)

    def unit_label_differences(self):
        result = []
        for key, old in self.unit_gold.items():
            new = self.state['labels']['A'].get(key, {})
            if new.get('task_inventory_complete') and any(new.get(f) != old[f] for f in ['task_present','commune_relevance']):
                result.append(dict(annotation_unit_id=key, old_task_present=old['task_present'],
                    old_commune_relevance=old['commune_relevance'], task_review_present=new['task_present'],
                    task_review_commune_relevance=new['commune_relevance']))
        return result

    def progress(self):
        result = super().progress()
        ts = self.tasks()
        result.update(fields_reviewed=sum(self.field_done(t) for t in ts),
            routing_reviewed=sum(self.route_done(t) for t in ts),
            pending_tasks=sum(not self.field_done(t) or not self.route_done(t) for t in ts),
            quality_issues=len(self.quality_issues()),
            annotation_assistance=True, unit_gold_modified=False)
        return result

    def duplicate_groups(self):
        groups=defaultdict(list)
        for task in self.tasks():
            data={k:task.get(k) for k in ['document_id','unit_id','related_unit_ids','fields','evidence','anchor_segment_ids']}
            groups[json.dumps(data,sort_keys=True,ensure_ascii=False)].append(task)
        return [group for group in groups.values() if len(group)>1]

    def quality_issues(self):
        issues=[]
        for group in self.duplicate_groups():
            issues.append(dict(kind='exact_duplicate_tasks',task_ids=[t['task_id'] for t in group],
                unit_ids=sorted({t['unit_id'] for t in group}),note='Trùng toàn bộ trường và span nguồn; cần phân biệt đầu việc hoặc gộp bản trùng có mapping.'))
        for task in self.tasks():
            fields=task['fields'];text=fields['task_text'];actor=fields['source_actor']
            if not fields['deadline_raw'] and re.search(r'(?:trước ngày|chậm nhất|không quá|trong thời hạn)\s+(?:ngày\s+)?\d|(?:trong|đến)\s+quý\s+(?:IV|III|II|I)\s*/\s*\d{4}',text,re.I):
                issues.append(dict(kind='time_expression_not_recorded',task_ids=[task['task_id']],unit_ids=[task['unit_id']],
                    note='Nội dung task có biểu thức thời hạn rõ nhưng deadline_raw đang trống; cần rà quan hệ của thời hạn với task.'))
            if actor and (re.fullmatch(r'\s*(?:yêu cầu|đề nghị)(?:\s+các)?\s*',actor,re.I)
                          or re.search(r'\btập trung thực hiện\b',actor,re.I)):
                issues.append(dict(kind='actor_contains_instruction',task_ids=[task['task_id']],unit_ids=[task['unit_id']],
                    note='Chủ thể đang là lời chỉ dẫn/cả câu có hành động; cần chọn lại cụm cơ quan, tổ chức trong nguồn.'))
            if not actor and explicit_actor_in_quote(fields['source_text']):
                issues.append(dict(kind='explicit_actor_not_recorded',task_ids=[task['task_id']],unit_ids=[task['unit_id']],
                    note='Quote có cụm chủ thể trực tiếp nhưng source_actor đang trống; cần rà/ghi cụm chủ thể được nêu.'))
            if not fields['deliverable'] and explicit_product_in_quote(text):
                issues.append(dict(kind='explicit_product_not_recorded',task_ids=[task['task_id']],unit_ids=[task['unit_id']],
                    note='Task có yêu cầu tạo/chuẩn bị sản phẩm được nêu rõ nhưng deliverable đang trống.'))
        return issues

    def qc_field_proposals(self, task_id):
        task=next(t for t in self.tasks() if t['task_id']==task_id)
        fields=task['fields'];actor=fields['source_actor'];quote=fields['source_text'];changes={};positions={}
        if actor and re.fullmatch(r'\s*(?:yêu cầu|đề nghị)(?:\s+các)?\s*',actor,re.I) and ':' in quote:
            changes['source_actor']=quote.split(':',1)[1].split('nghiêm túc',1)[0].strip()
        elif actor and 'tập trung thực hiện' in actor:
            match=re.search(r'(Các cơ quan chủ trì)\s+tập trung thực hiện',quote,re.I)
            if match:changes['source_actor']=match[1];positions['source_actor']=match.span(1)
        elif not actor:
            candidate=explicit_actor_in_quote(quote,True)
            if candidate:
                changes['source_actor']=candidate['value'];positions['source_actor']=(candidate['start'],candidate['end'])
        if not fields['deadline_raw']:
            match=re.search(r'trước ngày\s+\d{1,2}(?:[/.-]\d{1,2}[/.-]\d{4}|\s+hàng tháng)|(?:trong|đến)\s+quý\s+(?:IV|III|II|I)\s*/\s*\d{4}',quote,re.I)
            if match:
                changes['deadline_raw']=match[0]
                positions['deadline_raw']=match.span()
                changes['deadline_type']='định kỳ' if 'hàng tháng' in match[0].lower() else 'trong khoảng' if 'quý' in match[0].lower() else 'trước ngày'
                full=re.search(r'(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})',match[0])
                changes['deadline_iso']=date(int(full[3]),int(full[2]),int(full[1])).isoformat() if full else ''
        if not fields['deliverable']:
            product=explicit_product_in_quote(quote)
            if product:
                changes['deliverable']=product['value'];positions['deliverable']=(product['start'],product['end'])
        evidence={}
        for field in ['source_actor','deadline_raw','deliverable']:
            if changes.get(field):
                value=changes[field];quote=fields['source_text']
                if field in positions:start,end=positions[field]
                else:
                    matches=list(re.finditer(re.escape(value),quote))
                    if len(matches)!=1:
                        raise ValueError('Cụm QC xuất hiện nhiều lần trong quote; bôi chọn đúng vị trí thay vì đoán span.')
                    start,end=matches[0].span()
                offset=0;refs=[]
                for ref in task['evidence']['source_text']:
                    length=ref['end']-ref['start'];a,b=max(start,offset),min(end,offset+length)
                    if a<b:refs.append(dict(ref,start=ref['start']+a-offset,end=ref['start']+b-offset))
                    offset+=length+1
                if '\n'.join(self.segments[r['segment_id']]['segment_text'][r['start']:r['end']] for r in refs)!=value:
                    raise ValueError('Không chiếu được đề xuất QC về quote đã xác minh.')
                evidence[field]=refs
        return dict(task_id=task_id,task_sha256=fingerprint(task),changes=changes,evidence=evidence,
                    status='SOURCE_GROUNDED_QC_PROPOSAL_NOT_APPLIED')

    def consolidate_exact_duplicates(self, reviewer, rationale):
        """Chỉ thực hiện khi người duyệt yêu cầu; giữ ID chuẩn và alias, không xóa nguồn."""
        groups=self.duplicate_groups()
        if not groups:
            raise ValueError('Không có nhóm task trùng chính xác.')
        state=copy.deepcopy(self.state);aliases=[]
        def decision(task):
            value=self.state['routing_reviews'].get(task['task_id'],{})
            return {k:value.get(k) for k in ['mode','gold_unit','cooperating_units','routing_as_of','evidence_unit','units_config_sha256']}
        for group in groups:
            if any(not self.field_done(t) or not self.route_done(t) for t in group):
                raise ValueError('Nhóm trùng chưa được rà đủ trường/phòng.')
            if any(decision(t)!=decision(group[0]) for t in group[1:]):
                raise ValueError('Nhóm trùng có quyết định phòng khác nhau; không tự chọn bên nào.')
            canonical=group[0]
            for other in group[1:]:
                target=next(t for t in state['tasks']['A'] if t['task_id']==other['task_id'])
                target.update(lifecycle='duplicate_alias',canonical_task_id=canonical['task_id'])
                aliases.append(dict(alias_task_id=other['task_id'],canonical_task_id=canonical['task_id'],
                    reviewer_id=reviewer.strip(),rationale=rationale.strip(),updated_utc=human.now()))
            self.invalidate_documents(state,[canonical['unit_id']])
        state.setdefault('duplicate_aliases',[]).extend(aliases)
        self.commit(state,'consolidate_identical_reviewed_duplicates',
                    [x[k] for x in aliases for k in ['alias_task_id','canonical_task_id']],reviewer,rationale)
        return aliases

    def export(self, approved=False, reviewer='', rationale=''):
        if self.lock is None or not self.lock.is_file():
            raise ValueError('Cần khóa phiên ghi trước khi xuất.')
        self.check_sources()
        if human.io.sha256(self.state_path) != self.expected_hash:
            raise ValueError('Phiên vừa đổi; mở lại để kiểm tra.')
        p = self.progress()
        if approved and (not reviewer.strip() or not rationale.strip() or p['pending_tasks'] or
                         p['units_completed'] != p['units'] or p['qc_pending'] or p['quality_issues']):
            raise ValueError('Chưa đủ reviewer/lý do, review task/phòng, chốt danh mục đoạn hoặc QC để khóa gold.')
        rows = []
        mapping = []
        for task in self.tasks():
            check_task(self, task)
            review = self.state['field_reviews'].get(task['task_id'], {})
            route = self.state['routing_reviews'].get(task['task_id'], {})
            rows.append(dict(task_id=task['task_id'], annotation_unit_id=task['unit_id'], document_id=task['document_id'],
                **task['fields'], source_location=';'.join(dict.fromkeys(r['source_location'] for r in task['evidence']['source_text'])),
                evidence_json=json.dumps(task['evidence'], ensure_ascii=False), related_unit_ids=';'.join(self.related_units(task)),
                task_text_evidence_kind=task.get('task_text_evidence_kind', 'exact_source_span' if task['evidence'].get('task_text') else 'human_normalization_from_source_quote'),
                anchor_segment_ids=';'.join(task['anchor_segment_ids']), derived_from=';'.join(task.get('derived_from', [])),
                field_reviewed=str(int(self.field_done(task))), routing_reviewed=str(int(self.route_done(task))),
                field_presence_json=json.dumps(review.get('field_presence', {}), ensure_ascii=False),
                gold_unit=route.get('gold_unit',''), cooperating_units=';'.join(route.get('cooperating_units', [])),
                routing_status=route.get('mode','pending'), routing_as_of=route.get('routing_as_of',''),
                evidence_unit=route.get('evidence_unit',''), source_unit_sha256=route.get('source_sha256',''),
                routing_decision_json=json.dumps(route,ensure_ascii=False),
                field_reviewer=review.get('reviewer_id',''), routing_reviewer=route.get('reviewer_id',''),
                review_rationale=route.get('rationale',''), approved_by=reviewer.strip() if approved else '',
                label_status='approved' if approved else 'reviewed_draft' if self.field_done(task) and self.route_done(task) else 'needs_review'))
            for key in self.related_units(task):
                mapping.append(dict(task_id=task['task_id'], annotation_unit_id=key, document_id=task['document_id'], relation='task_source_unit'))
        stamp = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f') + ('_approved' if approved else '_draft')
        folder = self.path / 'exports' / stamp
        folder.mkdir(parents=True, exist_ok=False)
        headers = list(rows[0]) if rows else ['task_id','document_id','label_status']
        human.io.write_csv_atomic(folder / 'tasks_gold.csv' if approved else folder / 'tasks_draft.csv', headers, rows)
        human.io.write_csv_atomic(folder / 'task_unit_mapping.csv', ['task_id','annotation_unit_id','document_id','relation'], mapping)
        human.write_json(folder / 'unit_label_differences.json', self.unit_label_differences())
        human.write_json(folder / 'quality_issues.json', self.quality_issues())
        human.write_json(folder / 'duplicate_aliases.json', self.state.get('duplicate_aliases',[]))
        human.write_json(folder / 'review_state.json', self.state)
        shutil.copy2(self.path / 'units_config.json', folder / 'units_config.json')
        shutil.copy2(Path(__file__), folder / 'task_gold_core_source.py')
        if human.io.sha256(self.state_path) != self.expected_hash:
            raise ValueError('State thay đổi khi xuất; chưa phát hành manifest nghiệm thu.')
        human.write_json(folder / 'approval_manifest.json' if approved else folder / 'export_manifest.json',
            dict(created_utc=human.now(), approved=approved, approved_by=reviewer.strip() if approved else '',
                approval_rationale=rationale.strip() if approved else '', scope='E3_TASK_FIELDS_AND_E4_ROUTING',
                state_sha256=self.expected_hash, source_manifest_sha256=self.manifest_hash,
                source_bindings=self.manifest['source_bindings'], progress=p,
                document_checks=self.state['document_checks']['A'],
                document_ids=list(self.documents),
                E5_document_coverage_complete=p['documents_checked']==p['documents'],
                E5_predictions_or_matching_created=False, unit_gold_modified=False,
                batch_qc_acceptances=self.state.get('batch_qc_acceptances', []),
                annotation_protocol='Reused independent AB and accepted unit labels; assisted task review plus explicit human field/routing decisions.',
                output_hashes={f.name:human.io.sha256(f) for f in folder.iterdir() if f.is_file()}))
        return folder
