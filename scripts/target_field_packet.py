"""Gói nhãn trường TRAIN/DEV điền sẵn, phê duyệt riêng và loader chống rò holdout."""
import argparse
import copy
import hashlib
import json
import re
import shutil
import sys
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import propose_train_dev_tasks as proposals
import task_gold_core as core
import task_extraction_model as external
import target_field_rules as rules

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BATCH = ROOT/'data/annotations/task_proposals_train_dev/20261209_140614_732214_7e523a'
DEFAULT_CHECKPOINT = ROOT/'results/task_extraction/20261215_133103_ota_pilot_fde615/checkpoint'
SCOPE = 'HUMAN_CONFIRMED_TARGET_TASK_FIELDS_TRAIN_DEV'


def write(path, value):
    with Path(path).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()


def verify_hashes(bindings, root):
    for name, expected in bindings.items():
        path = (root/name).resolve()
        if not path.is_relative_to(root) or not path.is_file() or core.human.io.sha256(path) != expected:
            raise ValueError('Nguồn đã đổi, không ghi đè quyết định mới: '+name)


def verify_partitions(documents, split_rows, reserved):
    """Kiểm tra cả ID/hash/family và nhóm khóa; không được chia lại để lấy điểm đẹp."""
    split = {r['document_id']: r for r in split_rows}
    if len(split) != len(split_rows):
        raise ValueError('Split trùng ID.')
    groups = {}
    for row in split_rows:
        for field in ['family_id', 'split_group_id']:
            key = row.get(field)
            if key and groups.setdefault((field, key), row['split']) != row['split']:
                raise ValueError('Nhóm gần trùng nối chéo split.')
    forbidden_ids = {r['document_id'] for r in reserved}
    forbidden_hashes = {r['file_sha256'] for r in reserved}
    hash_splits = {}
    for row in documents:
        original = split.get(row['document_id'], {})
        if (original.get('split') not in {'train', 'dev'} or row['document_id'] in forbidden_ids
                or row['file_sha256'] in forbidden_hashes):
            raise ValueError('Nguồn ngoài TRAIN/DEV hoặc là holdout.')
        if row.get('split') != original['split']:
            raise ValueError('Không được thay split đã khóa.')
        if hash_splits.setdefault(row['file_sha256'], row['split']) != row['split']:
            raise ValueError('Cùng file nguồn xuất hiện ở cả TRAIN/DEV.')


def context_for_task(session, task, radius=2):
    ids = [r['segment_id'] for r in task['evidence']['source_text']]
    if task['unit_id'] in session.state['units']:
        ids += session.unit(task['unit_id'])['member_segment_ids'].split(';')
    ordered = [s for s in session.segments.values() if s['document_id'] == task['document_id']]
    order = {s['segment_id']: i for i, s in enumerate(ordered)}
    selected = set(ids)
    for key in ids:
        for source in ordered[max(0, order[key]-radius):order[key]+radius+1]:
            selected.add(source['segment_id'])
    refs = [dict(segment_id=s['segment_id'], start=0, end=len(s['segment_text']),
                 source_location=s['source_location'], coordinate='raw_segment_text') for s in ordered
            if s['segment_id'] in selected and s['segment_text']]
    text = literal(refs, session.segments)
    return text, refs


def literal(refs, segments):
    return '\n'.join(segments[r['segment_id']]['segment_text'][r['start']:r['end']] for r in refs)


def context_spans(refs, context_refs):
    """Chiếu raw span về context duy nhất, không dùng find() khi chữ lặp."""
    result = []
    for ref in refs:
        offset, matches = 0, []
        for context in context_refs:
            if (ref['segment_id'] == context['segment_id'] and context['start'] <= ref['start'] < ref['end'] <= context['end']):
                matches.append([offset+ref['start']-context['start'], offset+ref['end']-context['start']])
            offset += context['end']-context['start']+1
        if len(matches) != 1:
            raise ValueError('Không chiếu duy nhất span vào context task.')
        result += matches
    return result


def validate_record(row, segments):
    fields = row['fields']
    if fields['actor_role'] not in rules.ROLES or fields['deadline_type'] not in rules.TYPES:
        raise ValueError('Vai trò/loại hạn chưa hợp lệ.')
    if fields['commune_relevance'] not in {'0', '1', ''} or not fields['source_text'] or not fields['task_text']:
        raise ValueError('Task thiếu nội dung/phạm vi.')
    if not ({r['segment_id'] for r in row['evidence'].get('source_text', [])} &
            {r['segment_id'] for r in row['original_evidence']['source_text']}):
        raise ValueError('Không chuyển task sang nguồn khác mà thiếu lineage.')
    for ref in row['context_refs']:
        source = segments.get(ref['segment_id'])
        if (not source or source['document_id'] != row['document_id']
                or ref['coordinate'] != 'raw_segment_text' or ref['source_location'] != source['source_location']
                or not 0 <= ref['start'] < ref['end'] <= len(source['segment_text'])):
            raise ValueError('Context trộn tài liệu hoặc sai tọa độ nguồn.')
    if literal(row['context_refs'], segments) != row['context_text']:
        raise ValueError('Context khác nguồn.')
    for field in rules.LITERAL:
        refs = row['evidence'].get(field, [])
        if field == 'task_text' and not refs and row.get('human_normalized_task_text'):
            continue
        if bool(fields[field]) != bool(refs):
            raise ValueError('Trường thiếu/thừa span: '+field)
        context_spans(refs, row['context_refs'])
        for ref in refs:
            source = segments[ref['segment_id']]
            if (source['document_id'] != row['document_id'] or ref['source_location'] != source['source_location']
                    or ref['coordinate'] != 'raw_segment_text'):
                raise ValueError('Span trường sai tài liệu/vị trí.')
        if literal(refs, segments) != fields[field]:
            raise ValueError('Span khác giá trị trường: '+field)
    core.validate_deadline(fields)
    if fields['actor_role']:
        refs = row.get('role_evidence', [])
        reused_role = (row.get('reused_human_review') and row.get('source_reviewer_id')
                       and row.get('original_fields', {}).get('actor_role') == fields['actor_role'])
        if not reused_role and (not refs or literal(refs, segments).lower() != fields['actor_role']):
            raise ValueError('Vai trò phải có căn cứ chữ nguồn riêng.')
        context_spans(refs, row['context_refs'])


def propose_row(session, task, split, predictor=None):
    context, refs = context_for_task(session, task)
    fields, evidence = copy.deepcopy(task['fields']), copy.deepcopy(task['evidence'])
    quote = fields['source_text']
    options = rules.field_candidates(quote)
    flags, changes = list(task.get('flags', [])), []
    # Quote/nội dung sẵn có được giữ; neural chỉ là phương án actor phụ để người so.
    for field in ['source_actor', 'deadline_raw', 'deliverable']:
        candidates = options[field]
        if len(candidates) == 1:
            value = candidates[0]
            field_refs = external.project_spans(evidence['source_text'], {field: [[value['start'], value['end']]]}, session.segments)[field]
            if fields[field] != literal(field_refs, session.segments):
                changes.append(field)
            fields[field], evidence[field] = literal(field_refs, session.segments), field_refs
        elif len(candidates) > 1:
            flags.append('MULTIPLE_'+field.upper()+'_CANDIDATES')
        elif field == 'deliverable' and fields[field]:
            # Mention cũ chưa chắc là sản phẩm được giao: giữ ở phương án so sánh,
            # không tự xác nhận một tên báo cáo viện dẫn thành sản phẩm task.
            flags.append('OLD_PRODUCT_MENTION_NOT_REQUESTED')
            fields[field], evidence[field] = '', []
            changes.append(field)
    fields['deadline_type'], fields['deadline_iso'] = rules.normalize_deadline(fields['deadline_raw'])
    try:
        actor_positions = context_spans(evidence.get('source_actor', []), evidence['source_text']) if evidence.get('source_actor') else []
    except ValueError:
        actor_positions = []
        flags.append('ACTOR_FROM_WIDER_CONTEXT_ROLE_NOT_ASSUMED')
    role, role_pos = rules.role_candidate(quote, actor_positions[0] if len(actor_positions) == 1 else None)
    role_refs = external.project_spans(evidence['source_text'], {'role': [role_pos]}, session.segments)['role'] if role_pos else []
    fields['actor_role'] = role
    alternatives = {}
    if predictor is not None:
        try:
            neural, spans, count = predictor.predict(quote)
            alternatives = dict(source_actor=neural['source_actor'], source_actor_evidence=external.project_spans(
                evidence['source_text'], {'source_actor': spans['source_actor']}, session.segments)['source_actor'],
                neural_windows=count, origin='external_OTA_checkpoint_proposal_not_gold')
            if neural['source_actor'] and neural['source_actor'] != fields['source_actor']:
                flags.append('NEURAL_RULE_ACTOR_DISAGREEMENT')
        except ValueError:
            flags.append('NEURAL_SOURCE_ALIGNMENT_REQUIRES_REVIEW')
    # Quyết định người đã lưu có ưu tiên cao hơn mọi gợi ý mới.
    reused = task.get('label_status') == 'reviewed_draft' and bool(task.get('reviewer_id'))
    if reused:
        fields, evidence = copy.deepcopy(task['fields']), copy.deepcopy(task['evidence'])
        role_refs = []
        flags.append('EXISTING_HUMAN_REVIEW_PRESERVED')
        if fields['actor_role']:
            flags.append('EXISTING_ROLE_REQUIRES_EVIDENCE')
    row = dict(task_id=task['task_id'], annotation_unit_id=task['unit_id'], document_id=task['document_id'], split=split,
        source_task_sha256=core.fingerprint(task), fields=fields, evidence=evidence, role_evidence=role_refs,
        context_text=context, context_refs=refs, original_fields=task['fields'], original_evidence=task['evidence'],
        alternatives=alternatives, flags=sorted(set(flags)), changed_fields=sorted(set(changes)),
        reused_human_review=reused, source_reviewer_id=task.get('reviewer_id', ''),
        action='keep', label_status='pending_human_confirmation', reviewer_id='',
        human_normalized_task_text=bool(fields['task_text'] and not evidence.get('task_text')))
    validate_record(row, session.segments)
    return row


def additional_dev_tasks(session, per_document=3):
    """Bổ sung từ DEV đã khóa, ngoài các unit đã gán; chọn theo cue trường, chưa là gold."""
    sampled = {segment for unit in session.active_units() for segment in unit['member_segment_ids'].split(';')}
    selected = []
    for document_id, document in session.documents.items():
        if document['split'] != 'dev':
            continue
        candidates = []
        for source in session.segments.values():
            text = source['segment_text']
            if source['document_id'] != document_id or source['segment_id'] in sampled:
                continue
            if not re.search(r'\b(?:Giao|Yêu cầu|Đề nghị|chủ trì|có trách nhiệm)\b', text, re.I):
                continue
            options = rules.field_candidates(text)
            if not (options['source_actor'] or options['deliverable']):
                continue
            ref = dict(segment_id=source['segment_id'], start=0, end=len(text),
                source_location=source['source_location'], coordinate='raw_segment_text')
            token = hashlib.sha256((document_id+'|'+source['segment_id']+'|field_dev_expansion_v1').encode()).hexdigest()[:20]
            fields = dict.fromkeys(core.human.FIELDS, '')
            fields.update(source_text=text, task_text=text)
            task = dict(task_id='TASK_FIELDS_DEV_'+token, unit_id='FIELD_SEG_'+token,
                document_id=document_id, lifecycle='active', derived_from=[], fields=fields,
                evidence={'source_text': [ref], 'task_text': [ref]}, anchor_segment_ids=[source['segment_id']],
                flags=['ADDITIONAL_DEV_SOURCE_PROPOSAL_NOT_GOLD', 'COMMUNE_SCOPE_NOT_ANNOTATED',
                       'TASK_BOUNDARY_AND_REPORTED_DUTY_REVIEW_REQUIRED'], label_status='machine_suggested')
            score = 2*bool(options['source_actor'])+2*bool(options['deliverable'])+bool(options['deadline_raw'])
            candidates.append((score, source['segment_id'], task))
        selected += [task for _, _, task in sorted(candidates, key=lambda x: (-x[0], x[1]))[:per_document]]
    return selected


def build(batch, checkpoint=None, root=ROOT, predictor=None, expand_dev=3):
    root, batch = Path(root).resolve(), Path(batch).resolve()
    session = proposals.TrainDevSession(batch/'review_workbench', root=root)
    splits = core.human.io.read_csv_rows(root/'data/splits/batch_01_unit_split.csv', True)[1]
    reserved = proposals.reserved_documents(root/'data/splits/research_refresh_holdout_reservation.json')
    verify_partitions(list(session.documents.values()), splits, reserved)
    by_document = {r['document_id']: r['split'] for r in splits}
    bindings = dict(session.manifest['source_bindings'])
    for path in [session.state_path, session.manifest_path, batch/'batch_manifest.json', batch/'completion.json',
                 root/'data/splits/research_refresh_holdout_reservation.json']:
        bindings[str(path.relative_to(root))] = core.human.io.sha256(path)
    for name in session.manifest['immutable_hashes']:
        path = session.path/name
        bindings[str(path.relative_to(root))] = core.human.io.sha256(path)
    if checkpoint:
        checkpoint = Path(checkpoint).resolve()
        if not checkpoint.is_relative_to(root):
            raise ValueError('Checkpoint ngoài workspace.')
        if predictor is None:
            import torch
            torch.set_num_threads(4)
            predictor = external.Predictor(checkpoint, root)
        for path in checkpoint.iterdir():
            if path.is_file():
                bindings[str(path.relative_to(root))] = core.human.io.sha256(path)
    records = []
    additional = additional_dev_tasks(session, expand_dev)
    for i, task in enumerate(session.tasks()+additional, 1):
        records.append(propose_row(session, task, by_document[task['document_id']], predictor))
        if i % 25 == 0:
            print(json.dumps(dict(phase='prefill', tasks=i)), flush=True)
    if not records or not {'train', 'dev'}.issubset({r['split'] for r in records}):
        raise ValueError('Gói cần task của cả TRAIN và DEV.')
    negative = []
    for key, label in session.state['labels']['A'].items():
        if label.get('source') == 'existing_approved_negative_unit' and label['task_present'] == '0':
            unit = session.unit(key)
            refs = [dict(segment_id=s, start=0, end=len(session.segments[s]['segment_text']),
                    source_location=session.segments[s]['source_location'], coordinate='raw_segment_text')
                    for s in unit['member_segment_ids'].split(';')]
            negative.append(dict(annotation_unit_id=key, document_id=unit['document_id'], split=by_document[unit['document_id']],
                context_text=literal(refs, session.segments), context_refs=refs, source_approval=label,
                task_present='0', field_supervision='task_presence_only_other_field_labels_unknown'))
    verify_hashes(bindings, root)
    target = root/'data/annotations/task_field_packets'/f'{datetime.now(timezone.utc):%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:6]}'
    target.mkdir(parents=True, exist_ok=False)
    for name in ['source_units.csv', 'source_segments.csv', 'source_documents.csv']:
        shutil.copy2(session.path/name, target/name)
    shutil.copy2(session.state_path, target/'source_state.json')
    shutil.copy2(batch/'rule_gold_conflicts.csv', target/'excluded_conflicts.csv')
    write(target/'candidates.json', records)
    write(target/'negative_units.json', negative)
    write(target/'additional_dev_lineage.json', [dict(task_id=t['task_id'], annotation_unit_id=t['unit_id'],
        document_id=t['document_id'], source_refs=t['evidence']['source_text'],
        reason='new_DEV_field_annotation_proposal_from_unsampled_source_not_a_change_to_existing_IDs_or_split') for t in additional])
    for name, destination in [('target_field_packet.py','packet_source.py'), ('target_field_rules.py','field_rules_source.py'),
                               ('target_field_report.py','field_report_source.py')]:
        shutil.copy2(Path(__file__).parent/name, target/destination)
    summary = dict(tasks=len(records), tasks_by_split=dict(Counter(r['split'] for r in records)),
        positive_units=len({t['unit_id'] for t in session.tasks()}),
        review_units=len({r['annotation_unit_id'] for r in records}), reused_negative_units=len(negative),
        excluded_conflicts=sum(t['lifecycle'] != 'active' for t in session.state['tasks']['A']),
        fields_filled={f: sum(bool(r['fields'].get(f)) for r in records) for f in core.human.FIELDS},
        reused_human_reviews=sum(r['reused_human_review'] for r in records),
        actor_disagreements=sum('NEURAL_RULE_ACTOR_DISAGREEMENT' in r['flags'] for r in records),
        additional_dev_proposals=len(additional),
        fields_filled_by_split={split: {f: sum(bool(r['fields'].get(f)) for r in records if r['split'] == split)
            for f in ['source_actor','actor_role','deadline_raw','deliverable']} for split in ['train','dev']},
        gold_approved=False, training_permitted=False, target_holdout_accessed=False)
    write(target/'summary.json', summary)
    from target_field_report import render
    render(target/'review.html', records, negative, summary)
    manifest = dict(created_utc=core.human.now(), scope='TARGET_FIELD_PROPOSALS_PENDING_HUMAN_CONFIRMATION',
        summary=summary, source_batch=str(batch.relative_to(root)), source_state_sha256=session.expected_hash,
        source_bindings=bindings, checkpoint=str(checkpoint.relative_to(root)) if checkpoint else None,
        outputs={p.name: core.human.io.sha256(p) for p in target.iterdir() if p.is_file()},
        dev_expansion_policy='field_cue_priority_max_'+str(expand_dev)+'_per_locked_DEV_document_outside_previously_labeled_units',
        annotation_protocol='existing_unit_gold_then_source_grounded_machine_field_proposals_then_human_batch_confirmation',
        holdout_used=False, evaluation_run=False, training_permitted=False)
    verify_hashes(bindings, root)
    write(target/'packet_manifest.json', manifest)
    return target, manifest


def verify_packet(packet, root=ROOT):
    packet, root = Path(packet).resolve(), Path(root).resolve()
    if not packet.is_relative_to(root/'data/annotations/task_field_packets'):
        raise ValueError('Không phải gói field TRAIN/DEV.')
    manifest = core.human.read_json(packet/'packet_manifest.json')
    for name, expected in manifest['outputs'].items():
        if Path(name).name != name or core.human.io.sha256(packet/name) != expected:
            raise ValueError('Gói đã đổi sau khi lập, không tự phê duyệt: '+name)
    verify_hashes(manifest['source_bindings'], root)
    documents = core.human.io.read_csv_rows(packet/'source_documents.csv', True)[1]
    split = core.human.io.read_csv_rows(root/'data/splits/batch_01_unit_split.csv', True)[1]
    verify_partitions(documents, split, proposals.reserved_documents(root/'data/splits/research_refresh_holdout_reservation.json'))
    segments = {r['segment_id']: r for r in core.human.io.read_csv_rows(packet/'source_segments.csv', True)[1]}
    rows = core.human.read_json(packet/'candidates.json')
    if len({r['task_id'] for r in rows}) != len(rows):
        raise ValueError('Gói trùng task ID.')
    for row in rows:
        validate_record(row, segments)
    return manifest, rows, segments


def accept(packet, expected_hash, reviewer, rationale, confirmation, decisions=None, root=ROOT):
    packet, root = Path(packet).resolve(), Path(root).resolve()
    if not reviewer.strip() or not rationale.strip() or not confirmation.strip():
        raise ValueError('Cần người xác nhận, lý do và căn cứ xác nhận gói cụ thể.')
    if core.human.io.sha256(packet/'packet_manifest.json') != expected_hash:
        raise ValueError('Fingerprint gói khác bản được xác nhận.')
    manifest, rows, segments = verify_packet(packet, root)
    by_id = {r['task_id']: r for r in rows}
    if decisions:
        decision = core.human.read_json(Path(decisions))
        if (decision.get('packet_manifest_sha256') != expected_hash and
                decision.get('candidate_sha256') != manifest['outputs']['candidates.json']):
            raise ValueError('File sửa thuộc gói khác.')
        seen = set()
        for edit in decision['edits']:
            key = edit['task_id']
            if key not in by_id or key in seen:
                raise ValueError('File sửa có task ngoài gói hoặc trùng ID.')
            seen.add(key)
            if set(edit) - {'task_id', 'fields', 'evidence', 'role_evidence', 'action', 'human_normalized_task_text'}:
                raise ValueError('Không sửa ID/split/nguồn qua file sửa.')
            row = by_id[key]
            if set(edit.get('fields', {})) - set(core.human.FIELDS):
                raise ValueError('Trường sửa ngoài schema.')
            row['fields'].update(edit.get('fields', {}))
            row['evidence'].update(edit.get('evidence', {}))
            for field in ['role_evidence', 'action', 'human_normalized_task_text']:
                if field in edit:
                    row[field] = edit[field]
            if row['action'] not in {'keep', 'exclude'}:
                raise ValueError('Cần chốt giữ/loại task trước khi huấn luyện.')
            if row['action'] == 'keep':
                validate_record(row, segments)
    approved = []
    for row in rows:
        if row['action'] == 'keep':
            validate_record(row, segments)
            row.update(label_status='approved', reviewer_id=reviewer.strip(),
                field_absences_checked=True, task_boundary_checked=True,
                confirmation_kind='explicit_batch_confirmation_not_individual_GUI_reviews')
            approved.append(row)
    if not {'train', 'dev'}.issubset({r['split'] for r in approved}):
        raise ValueError('Thiếu nhãn task được duyệt trong TRAIN hoặc DEV.')
    destination = packet/'approved_fields_v1'
    lock = core.human.io.acquire_lock(destination)
    try:
        if destination.exists():
            raise ValueError('Gói đã nghiệm thu; không ghi đè.')
        stage = packet/('.accepting_'+uuid.uuid4().hex)
        stage.mkdir()
        write(stage/'tasks_approved.json', approved)
        write(stage/'review_decisions.json', rows)
        shutil.copy2(packet/'negative_units.json', stage/'negative_units.json')
        receipt = dict(scope=SCOPE, approved=True, training_permitted=True, synthetic=False,
            approved_utc=core.human.now(), approved_by=reviewer.strip(), rationale=rationale.strip(),
            confirmation=confirmation.strip(), packet_manifest_sha256=expected_hash,
            source_bindings=manifest['source_bindings'], field_absences_confirmed=True,
            split_counts=dict(Counter(r['split'] for r in approved)), excluded_tasks=len(rows)-len(approved),
            human_batch_confirmation=True, individual_GUI_reviews_created=False,
            negative_units_scope='reused_unit_task_presence_only_other_fields_unknown',
            outputs={p.name: core.human.io.sha256(p) for p in stage.iterdir() if p.is_file()})
        verify_packet(packet, root)
        write(stage/'approval_manifest.json', receipt)
        stage.rename(destination)
    finally:
        core.human.io.release_lock(lock)
    return destination


def load_approved(folder, root=ROOT):
    folder, root = Path(folder).resolve(), Path(root).resolve()
    if folder.name != 'approved_fields_v1' or not (folder/'approval_manifest.json').is_file():
        raise ValueError('Chỉ train từ approved_fields_v1, không train candidate máy.')
    receipt = core.human.read_json(folder/'approval_manifest.json')
    if receipt.get('scope') != SCOPE or not receipt.get('approved') or not receipt.get('training_permitted'):
        raise ValueError('Nhãn trường chưa được người duyệt cho huấn luyện.')
    if core.human.io.sha256(folder.parent/'packet_manifest.json') != receipt['packet_manifest_sha256']:
        raise ValueError('Gói nguồn khác receipt.')
    _, _, segments = verify_packet(folder.parent, root)
    for name, expected in receipt['outputs'].items():
        if Path(name).name != name or core.human.io.sha256(folder/name) != expected:
            raise ValueError('Nhãn approved đã đổi.')
    rows = core.human.read_json(folder/'tasks_approved.json')
    source = {r['document_id']: r['split'] for r in core.human.io.read_csv_rows(folder.parent/'source_documents.csv', True)[1]}
    for row in rows:
        if (row['label_status'] != 'approved' or not row.get('reviewer_id') or not row.get('field_absences_checked')
                or row['split'] != source.get(row['document_id'])):
            raise ValueError('Nhãn task thiếu xác nhận hoặc sai split.')
        validate_record(row, segments)
    return rows, core.human.read_json(folder/'negative_units.json'), receipt


def main():
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    p = sub.add_parser('prepare')
    p.add_argument('--batch', type=Path, default=DEFAULT_BATCH)
    p.add_argument('--checkpoint', type=Path, default=DEFAULT_CHECKPOINT)
    p = sub.add_parser('check')
    p.add_argument('--packet', type=Path, required=True)
    p = sub.add_parser('accept')
    p.add_argument('--packet', type=Path, required=True)
    p.add_argument('--packet-manifest-sha256', required=True)
    p.add_argument('--reviewer-id', required=True)
    p.add_argument('--rationale', required=True)
    p.add_argument('--confirmation', required=True)
    p.add_argument('--decisions', type=Path)
    args = parser.parse_args()
    if args.action == 'prepare':
        folder, manifest = build(args.batch, args.checkpoint)
        print(json.dumps(dict(packet=str(folder), **manifest['summary']), ensure_ascii=False, indent=2))
    elif args.action == 'check':
        manifest, _, _ = verify_packet(args.packet)
        print(json.dumps(manifest['summary'], ensure_ascii=False, indent=2))
    else:
        print(accept(args.packet, args.packet_manifest_sha256, args.reviewer_id, args.rationale,
                     args.confirmation, args.decisions))


if __name__ == '__main__':
    main()
