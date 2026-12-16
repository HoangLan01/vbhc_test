"""Áp đúng gói QC đã được người dùng duyệt theo lô, giữ quyết định phòng và lịch sử."""
import argparse
import copy
import json
import shutil
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import task_gold_core as core

PATCH_FIELDS = {'source_actor', 'deadline_raw', 'deadline_iso', 'deadline_type', 'deliverable'}
ROUTE_FIELDS = ['mode', 'gold_unit', 'cooperating_units', 'routing_as_of', 'evidence_unit',
                'units_config_sha256', 'authority_source', 'source_file', 'source_sha256', 'cooperating_sources']


def apply_packet(session, packet, manifest_sha256, reviewer, rationale, approval_evidence, validate_only=False):
    """Một giao dịch theo xác nhận thật; không giả các lần bấm GUI hay tính lại phòng."""
    packet = Path(packet).resolve()
    if not reviewer.strip() or not rationale.strip() or not approval_evidence.strip():
        raise ValueError('Cần người xác nhận, lý do và nguyên văn xác nhận theo lô.')
    if session.lock is None or not session.lock.is_file():
        raise ValueError('Cần khóa phiên ghi trước khi áp QC.')
    if not packet.is_relative_to(session.root / 'evidence/task_gold_review_checks'):
        raise ValueError('Gói phải thuộc evidence/task_gold_review_checks của dự án.')
    manifest_path = packet / 'packet_manifest.json'
    if core.human.io.sha256(manifest_path) != manifest_sha256:
        raise ValueError('Fingerprint manifest khác gói đã được duyệt.')
    manifest = core.human.read_json(manifest_path)
    required = {'correction_proposals.json', 'state_at_check.json', 'tasks_qc_candidate.csv', 'quality_issues.json'}
    if not required.issubset(manifest['outputs']):
        raise ValueError('Gói QC thiếu snapshot/đề xuất/candidate/cờ nguồn.')
    for name, digest in manifest['outputs'].items():
        if Path(name).name != name or core.human.io.sha256(packet / name) != digest:
            raise ValueError('Nội dung gói QC đã đổi: ' + name)
    proposal = core.human.read_json(packet / 'correction_proposals.json')
    if (manifest['source_state_sha256'] != session.expected_hash
            or proposal['source_state_sha256'] != session.expected_hash
            or manifest['outputs']['state_at_check.json'] != session.expected_hash):
        raise ValueError('State đã đổi sau QC; không ghi đè quyết định mới, cần cập nhật gói.')
    session.check_sources()
    if core.human.io.sha256(session.state_path) != session.expected_hash:
        raise ValueError('Có thay đổi đồng thời; mở lại phiên.')
    if core.human.read_json(packet / 'quality_issues.json') != session.quality_issues():
        raise ValueError('Cờ QC hiện hành khác gói đã duyệt.')
    progress = session.progress()
    if progress['pending_tasks'] or progress['units_completed'] != progress['units'] or progress['qc_pending']:
        raise ValueError('Cần hoàn tất review trường/phòng và danh mục unit trước QC theo lô.')

    original = {t['task_id']: t for t in session.tasks()}
    state = copy.deepcopy(session.state)
    tasks = {t['task_id']: t for t in state['tasks']['A']}
    alias_plan = proposal['duplicate_alias_proposals']
    aliases = {r['alias_task_id']: r['canonical_task_id'] for r in alias_plan}
    if len(aliases) != len(alias_plan) or set(aliases) & set(aliases.values()):
        raise ValueError('Alias trùng hoặc tạo chuỗi/vòng; không đổi ID.')
    expected_aliases = {}
    for group in session.duplicate_groups():
        ids = {t['task_id'] for t in group}
        canonical = ids - set(aliases)
        if len(canonical) != 1:
            raise ValueError('Gói không xác định duy nhất ID chuẩn cho nhóm trùng.')
        canonical = canonical.pop()
        route = state['routing_reviews'][canonical]
        for task in group:
            other = state['routing_reviews'][task['task_id']]
            if any(route.get(f) != other.get(f) for f in ROUTE_FIELDS):
                raise ValueError('Nhóm trùng có quyết định phòng khác nhau; cần phân xử riêng.')
            if task['task_id'] != canonical:
                expected_aliases[task['task_id']] = canonical
    if aliases != expected_aliases:
        raise ValueError('Mapping alias không khớp các bản trùng chính xác.')

    stamp = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f') + '_' + uuid.uuid4().hex[:6]
    snapshot = session.path / 'qc_acceptances' / stamp
    acceptance = dict(accepted_utc=core.human.now(), reviewer_id=reviewer.strip(), rationale=rationale.strip(),
        approval_evidence=approval_evidence.strip(), approval_source='explicit_user_confirmation_in_conversation',
        acceptance_kind='batch_qc_acceptance_not_individual_gui_reviews',
        packet=str(packet.relative_to(session.root)), packet_manifest_sha256=manifest_sha256,
        source_state_sha256=session.expected_hash, source_revision=state['revision'],
        snapshot=str(snapshot.relative_to(session.root)), routing_decisions_preserved=True,
        application_source_sha256=core.human.io.sha256(Path(__file__)),
        unit_gold_modified=False, document_coverage_confirmed=False)
    seen = set()
    for patch in proposal['field_proposals']:
        key = patch['task_id']
        if key not in original or key in aliases or key in seen or core.fingerprint(original[key]) != patch['task_sha256']:
            raise ValueError('Task trong đề xuất trùng, không còn active hoặc khác fingerprint.')
        seen.add(key)
        if set(patch['source_task_ids']) != {key} | {a for a, c in aliases.items() if c == key}:
            raise ValueError('Đề xuất không giữ đủ lineage của task chuẩn và alias.')
        changes = patch['changes']
        if not changes or set(changes) - PATCH_FIELDS:
            raise ValueError('QC chỉ được sửa các trường đã duyệt, không sửa nội dung/phạm vi/phòng.')
        if set(patch['evidence']) != set(changes) & {'source_actor', 'deadline_raw', 'deliverable'}:
            raise ValueError('Trường sửa nguyên văn phải có span riêng.')
        task = tasks[key]
        task['fields'].update(changes)
        task['evidence'].update(copy.deepcopy(patch['evidence']))
        core.validate_deadline(task['fields'])
        core.check_task(session, task)
        new_hash = core.fingerprint(task)
        previous_review = copy.deepcopy(state['field_reviews'][key])
        state['field_reviews'][key] = dict(previous_review, task_sha256=new_hash,
            reviewer_id=reviewer.strip(), rationale=rationale.strip(), updated_utc=acceptance['accepted_utc'],
            previous_review=previous_review, qc_batch_acceptance=stamp,
            field_presence={f: 'stated' if task['fields'].get(f) else 'not_stated_after_source_review'
                            for f in ['source_actor', 'deadline_raw', 'deliverable']})
        # Giữ người/lý do/thời điểm/quyết định phòng cũ. Chỉ gắn lại fingerprint sau
        # sửa trường theo xác nhận gói; không chạy thuật toán hay giả review phòng mới.
        route = state['routing_reviews'][key]
        route['qc_fingerprint_rebinding'] = dict(previous_task_sha256=route['task_sha256'],
            batch_acceptance=stamp, accepted_by=reviewer.strip())
        route['task_sha256'] = new_hash

    for alias, canonical in aliases.items():
        tasks[alias].update(lifecycle='duplicate_alias', canonical_task_id=canonical)
        state.setdefault('duplicate_aliases', []).append(dict(alias_task_id=alias, canonical_task_id=canonical,
            reviewer_id=reviewer.strip(), rationale=rationale.strip(), updated_utc=acceptance['accepted_utc'],
            batch_acceptance=stamp))
    affected = seen | set(aliases) | set(aliases.values())
    session.invalidate_documents(state, list({u for key in affected for u in session.related_units(tasks[key])}))
    acceptance.update(field_task_ids=sorted(seen), duplicate_aliases=aliases)
    state.setdefault('batch_qc_acceptances', []).append(acceptance)

    # Candidate là kết quả cụ thể người đã chấp nhận: đối chiếu toàn bộ, không
    # sinh lại gợi ý theo helper có thể đã thay đổi sau thời điểm lập gói.
    candidate = core.human.io.read_csv_rows(packet / 'tasks_qc_candidate.csv', True)[1]
    candidate_by_id = {r['task_id']: r for r in candidate}
    active = {k: t for k, t in tasks.items() if t['lifecycle'] == 'active'}
    if len(candidate_by_id) != len(candidate) or set(candidate_by_id) != set(active):
        raise ValueError('Candidate không khớp ID task chuẩn sau QC.')
    for key, task in active.items():
        row = candidate_by_id[key]
        route = state['routing_reviews'][key]
        expected = dict(annotation_unit_id=task['unit_id'], document_id=task['document_id'], **task['fields'],
            gold_unit=route['gold_unit'], cooperating_units=';'.join(route['cooperating_units']),
            routing_status=route['mode'], routing_as_of=route['routing_as_of'], evidence_unit=route['evidence_unit'])
        if any(row.get(f) != value for f, value in expected.items()) or json.loads(row['evidence_json']) != task['evidence']:
            raise ValueError('Kết quả áp QC khác candidate đã duyệt.')
        core.check_task(session, task)
    probe = copy.copy(session)
    probe.state = state
    after = probe.progress()
    if after['pending_tasks'] or after['quality_issues'] or after['units_completed'] != after['units']:
        raise ValueError('Sau áp gói vẫn còn QC/review chờ; chưa được ghi hoặc khóa gold.')
    if validate_only:
        return dict(valid=True, source_state_sha256=session.expected_hash, projected_progress=after,
                    field_tasks=len(seen), duplicate_aliases=len(aliases), data_modified=False)

    snapshot.mkdir(parents=True, exist_ok=False)
    shutil.copy2(Path(__file__), snapshot / 'accept_task_gold_qc_source.py')
    for source, name in [(session.state_path, 'state_before.json'), (session.manifest_path, 'source_manifest.json')]:
        shutil.copy2(source, snapshot / name)
    if (session.path / 'audit.jsonl').exists():
        shutil.copy2(session.path / 'audit.jsonl', snapshot / 'audit_before.jsonl')
    shutil.copytree(packet, snapshot / 'accepted_packet')
    for name, digest in manifest['outputs'].items():
        if core.human.io.sha256(snapshot / 'accepted_packet' / name) != digest:
            raise ValueError('Snapshot gói thay đổi trong lúc sao lưu; chưa ghi state.')
    if (core.human.io.sha256(snapshot / 'state_before.json') != session.expected_hash
            or core.human.io.sha256(snapshot / 'accepted_packet/packet_manifest.json') != manifest_sha256):
        raise ValueError('Snapshot state/manifest khác fingerprint; chưa ghi state.')
    core.human.write_json(snapshot / 'acceptance.json', acceptance)
    session.commit(state, 'accept_source_grounded_qc_packet_in_batch', sorted(affected), reviewer, rationale)
    return snapshot


def main():
    for stream in [sys.stdout, sys.stderr]:
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch', type=Path, default=core.human.DEFAULT_BATCH)
    parser.add_argument('--packet', type=Path, required=True)
    parser.add_argument('--packet-manifest-sha256', required=True)
    parser.add_argument('--reviewer-id', required=True)
    parser.add_argument('--approval-rationale', required=True)
    parser.add_argument('--approval-evidence', required=True)
    parser.add_argument('--validate-only', action='store_true', help='Chỉ đối chiếu toàn bộ gói/candidate, không ghi dữ liệu.')
    args = parser.parse_args()
    session = core.Session(args.batch / core.human.DIRECTORY / core.FOLDER)
    session.open()
    try:
        snapshot = apply_packet(session, args.packet, args.packet_manifest_sha256, args.reviewer_id,
                                args.approval_rationale, args.approval_evidence, args.validate_only)
        if args.validate_only:
            print(json.dumps(snapshot, ensure_ascii=False, indent=2))
            return
        folder = session.export(True, args.reviewer_id, args.approval_rationale)
        result = dict(approved_export=str(folder.relative_to(session.root)), state_sha256=session.expected_hash,
            progress=session.progress(), approval_manifest_sha256=core.human.io.sha256(folder / 'approval_manifest.json'))
        core.human.write_json(snapshot / 'result.json', result)
        print(json.dumps(dict(snapshot=str(snapshot), **result), ensure_ascii=False, indent=2))
    finally:
        session.close()


if __name__ == '__main__':
    main()
