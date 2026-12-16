"""Tổng hợp đề xuất đối soát để duyệt một lần; không ghi quyết định người hay gold."""
import argparse
import copy
import html
import json
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import holdout_adjudication_core as adj

STATUS = 'AI_ASSISTED_ADJUDICATION_PENDING_HUMAN_CONFIRMATION'


def actor_header_suggestion(text):
    """Chỉ gợi ý chủ thể là cụm cơ quan/tổ chức, không lấy nhãn chỉ dẫn trước dấu hai chấm."""
    import re
    match = re.match(r'^(?:\d+(?:\.\d+)*\.\s*)?(?:-\s*)?(?:Giao\s+)?'
        r'((?:UBND|Ủy ban nhân dân|Sở|Phòng|Văn phòng|Thanh tra|Trung tâm|Hội|Ban|Các phòng|Các sở)\b[^:\n]{0,140}):', text, re.I)
    if not match:
        return ''
    value=match[1].strip()
    if re.search(r'\b(?:yêu cầu|đề nghị|tập trung|thực hiện|trong đó)\b', value, re.I):
        return ''
    return value


def check_task(session, task):
    """Kiểm tra mọi trường nguyên văn và tọa độ; không phán quyết ý nghĩa nhãn."""
    unit = session.unit(task['unit_id'])
    if task['document_id'] != unit['document_id']:
        raise ValueError('Task trộn tài liệu hoặc unit.')
    fields = task['fields']
    if not fields['source_text'] or not fields['task_text'] or fields['commune_relevance'] not in {'0', '1'}:
        raise ValueError('Task thiếu nội dung/phạm vi hợp lệ.')
    quote, text = ' '.join(fields['source_text'].split()), ' '.join(unit['unit_text'].split())
    if quote not in text and text not in quote:
        raise ValueError('Trích dẫn không thuộc unit.')
    for field in ['source_text', 'task_text', 'source_actor', 'deadline_raw', 'deliverable']:
        refs = task['evidence'].get(field, [])
        if fields[field] and not refs and field != 'task_text':
            raise ValueError('Trường nguyên văn thiếu span: ' + field)
        parts = []
        for ref in refs:
            segment = session.segments[ref['segment_id']]
            if (segment['document_id'] != unit['document_id'] or ref['segment_id'] not in task['anchor_segment_ids']
                    or ref['coordinate'] != 'raw_segment_text' or ref['source_location'] != segment['source_location']
                    or not 0 <= ref['start'] < ref['end'] <= len(segment['segment_text'])):
                raise ValueError('Span không hợp lệ: ' + field)
            parts.append(segment['segment_text'][ref['start']:ref['end']])
        if refs and '\n'.join(parts) != fields[field]:
            raise ValueError('Span khác giá trị trường: ' + field)


def add_literal(session, task, field, value, segment_ids=None):
    """Chỉ bổ sung chữ xuất hiện đúng một lần trong các segment được chỉ định."""
    if field not in {'source_actor', 'deadline_raw', 'deliverable'} or not value:
        raise ValueError('Chỉ bổ sung trường nguyên văn được hỗ trợ.')
    ids = segment_ids or task['anchor_segment_ids']
    refs = session.evidence(value, ids, task['document_id'])
    task['fields'][field] = value
    task['evidence'][field] = refs
    task['anchor_segment_ids'] = list(dict.fromkeys(task['anchor_segment_ids'] + list(ids)))


def build(session, specification, destination):
    """Giữ quyết định người đã có, chỉ điền phần còn thiếu vào gói riêng bất biến."""
    destination = Path(destination).resolve()
    if not destination.is_relative_to(session.path / 'review_packets'):
        raise ValueError('Chỉ xuất gói trong review_packets của phiên đối soát.')
    if destination.exists():
        raise ValueError('Không ghi đè gói đã có.')
    if specification.get('source_state_sha256') != session.expected_hash:
        raise ValueError('Đề xuất khác revision hiện hành; giữ nguyên quyết định mới của người.')
    proposals = specification.get('proposals', [])
    by_id = {p['unit_id']: p for p in proposals}
    if len(by_id) != len(proposals):
        raise ValueError('Trùng unit trong đề xuất.')
    required = {k for k, v in session.comparison.items() if v['reason'] and k not in session.state['decisions']}
    if set(by_id) != required:
        raise ValueError('Đề xuất phải khớp đúng các mục bắt buộc chưa được người chốt.')
    units, tasks, reviews, field_suggestions = [], [], [], []
    cards = []
    for unit in session.active_units():
        key = unit['annotation_unit_id']
        decision = session.state['decisions'].get(key)
        proposal = by_id.get(key)
        if decision:
            label = copy.deepcopy(session.state['labels']['A'][key])
            chosen = copy.deepcopy(session.tasks(key))
            origin, rationale = 'saved_human_decision', decision['rationale']
            flags = []
        elif proposal:
            if proposal.get('selected_side') not in {'A', 'B'} or not proposal.get('rationale', '').strip():
                raise ValueError('Cần chọn A/B và lý do có nguồn.')
            label = copy.deepcopy(session.independent['labels'][proposal['selected_side']][key])
            chosen = session.original_tasks(key, proposal['selected_side'])
            origin, rationale = 'agent_source_review_proposal', proposal['rationale']
            flags = proposal.get('flags', [])
            if 'commune_relevance' in proposal:
                if proposal['commune_relevance'] not in {'0', '1'} or not chosen:
                    raise ValueError('Phạm vi gợi ý không hợp lệ.')
                for task in chosen:
                    task['fields']['commune_relevance'] = proposal['commune_relevance']
                label['commune_relevance'] = proposal['commune_relevance']
            # Không giả reviewer người hoặc tái dùng trạng thái đã duyệt của bên được chọn.
            label.update(annotator_id='', label_status='machine_proposed', notes=rationale,
                         task_inventory_complete=False)
            for task in chosen:
                task.update(reviewer_id='', rationale=rationale, label_status='machine_proposed',
                            machine_proposal=True, proposal_origin=origin)
        else:
            label = copy.deepcopy(session.state['labels']['A'][key])
            chosen = copy.deepcopy(session.tasks(key))
            origin, rationale, flags = 'independent_AB_agreement_reused_draft', 'Tái dùng đồng thuận A/B, chưa chứng nhận đủ trường.', []
        for task in chosen:
            for patch in (proposal or {}).get('field_patches', []):
                if patch.get('task_id', task['task_id']) == task['task_id']:
                    add_literal(session, task, patch['field'], patch['value'], patch.get('segment_ids'))
            check_task(session, task)
            # Gợi ý trường chỉ từ chữ nguồn của task, không sửa trường người đã chốt.
            suggestions = []
            if not decision:
                text = task['fields']['source_text']
                import re
                actor = actor_header_suggestion(text)
                if actor and not task['fields']['source_actor']:
                    suggestions.append(('source_actor', actor))
                deadline = re.search(r'(?:trước ngày|chậm nhất(?: vào ngày)?)\s+\d{1,2}/\d{1,2}/\d{4}', text, re.I)
                if deadline and not task['fields']['deadline_raw']:
                    suggestions.append(('deadline_raw', deadline[0]))
            for field, value in suggestions:
                probe = copy.deepcopy(task)
                try:
                    add_literal(session, probe, field, value)
                except ValueError:
                    continue
                field_suggestions.append(dict(task_id=task['task_id'], unit_id=key, field=field, proposed_value=value,
                    evidence=probe['evidence'][field], reviewer_id='', status=STATUS))
            tasks.append(dict(task_id=task['task_id'], annotation_unit_id=key, document_id=unit['document_id'],
                **task['fields'], evidence_json=json.dumps(task['evidence'], ensure_ascii=False),
                anchor_segment_ids=';'.join(task['anchor_segment_ids']), provenance=origin,
                reviewer_id=task.get('reviewer_id', '') if decision else '',
                label_status='reviewed_draft' if decision else 'machine_proposed' if proposal else 'agreement_reused_draft',
                gold_unit='', routing_as_of='', evidence_unit='', research_status='CANDIDATE_NOT_GOLD'))
        expected = ('1', str(int(any(t['fields']['commune_relevance'] == '1' for t in chosen)))) if chosen else ('0', '0')
        if (label['task_present'], label['commune_relevance']) != expected:
            raise ValueError('Nhãn và task đề xuất mâu thuẫn.')
        units.append(dict(unit, task_present=label['task_present'], commune_relevance=label['commune_relevance'],
            annotator_id=label.get('annotator_id', '') if decision else '', provenance=origin,
            label_status='reviewed_draft' if decision else 'machine_proposed' if proposal else 'agreement_reused_draft',
            research_status='CANDIDATE_NOT_GOLD'))
        if proposal or decision:
            reviews.append(dict(annotation_unit_id=key, document_id=unit['document_id'], provenance=origin,
                selected_side=(proposal or {}).get('selected_side', decision.get('selected_origin', '') if decision else ''),
                proposed_label='/'.join(expected), rationale=rationale, flags=';'.join(flags),
                reviewer_id=decision['reviewer_id'] if decision else '',
                human_confirmation='already_saved' if decision else 'pending'))
        if proposal:
            context = []
            same = session.active_units(unit['document_id'])
            pos = next(i for i, u in enumerate(same) if u['annotation_unit_id'] == key)
            for u in same[max(0, pos-1):pos+2]:
                context.append(u['unit_text'])
            cards.append(dict(unit_id=key, document_id=unit['document_id'], location=unit['source_locations'],
                text=unit['unit_text'], context=context, label='/'.join(expected), rationale=rationale,
                flags=flags, selected_side=proposal['selected_side']))
    session.check_sources()
    if adj.human.io.sha256(session.state_path) != session.expected_hash:
        raise ValueError('Người đang lưu quyết định mới; tạo lại gói theo revision mới.')
    destination.mkdir(parents=True)
    for name, rows in [('units_candidate.csv', units), ('tasks_candidate.csv', tasks), ('review_summary.csv', reviews)]:
        empty_headers = {
            'tasks_candidate.csv': ['task_id', 'annotation_unit_id', 'document_id', *adj.human.FIELDS,
                'evidence_json', 'anchor_segment_ids', 'provenance', 'reviewer_id', 'label_status',
                'gold_unit', 'routing_as_of', 'evidence_unit', 'research_status'],
            'review_summary.csv': ['annotation_unit_id', 'document_id', 'provenance', 'selected_side',
                'proposed_label', 'rationale', 'flags', 'reviewer_id', 'human_confirmation']}
        adj.human.io.write_csv_atomic(destination / name, list(rows[0]) if rows else empty_headers[name], rows)
    adj.human.write_json(destination / 'field_suggestions.json', field_suggestions)
    adj.human.write_json(destination / 'proposal_specification.json', specification)
    # Snapshot giúp duyệt gói cụ thể, không lệ thuộc cửa sổ đang mở.
    adj.human.write_json(destination / 'human_state_at_packet.json', session.state)
    counts = Counter(u['task_present'] + '/' + u['commune_relevance'] for u in units)
    manifest = dict(created_utc=adj.human.now(), status=STATUS, source_state_sha256=session.expected_hash,
        source_manifest_sha256=session.manifest_hash, source_revision=session.state['revision'],
        source_bindings=session.manifest['source_bindings'],
        saved_human_decisions=len(session.state['decisions']), machine_proposals=len(proposals),
        units=len(units), tasks=len(tasks), proposed_label_distribution=dict(counts),
        items_with_flags=sum(bool(c['flags']) for c in cards), field_suggestions=len(field_suggestions),
        independent_AB_preserved=True, adjudication_state_preserved=True,
        annotation_protocol='independent_human_AB_then_agent_assisted_adjudication_pending_human_confirmation',
        human_confirmation=False, gold_approved=False, document_coverage_confirmed=False,
        external_service_called=False, evaluation_run=False)
    render_report(destination / 'review.html', cards, manifest)
    manifest['outputs'] = {p.name: adj.human.io.sha256(p) for p in destination.iterdir() if p.is_file()}
    adj.human.write_json(destination / 'packet_manifest.json', manifest)
    return manifest


def render_report(path, cards, manifest):
    e = lambda value: html.escape(str(value))
    policies = {
        'fragment_boundary_policy': 'Câu bị chia đoạn/trang: phân biệt mảnh nối câu với nhiệm vụ độc lập.',
        'external_actor_scope_policy': 'Hội/doanh nghiệp được nêu không mặc nhiên là cơ quan thuộc UBND.',
        'project_owner_scope_policy': 'Không tự đồng nhất mọi chủ đầu tư dự án với UBND cấp xã.',
        'shared_ward_responsibility_policy': 'Tính vai trò phối hợp/phê duyệt được giao rõ cho UBND cấp xã.',
        'accountability_statement_policy': 'Phân biệt nguyên tắc chịu trách nhiệm với hành động thực hiện cụ thể.',
        'reported_standing_duties_policy': 'Đề xuất không tính đoạn báo cáo thuật lại chức năng/phân công đã ban hành là giao việc mới.'}
    counts = Counter(flag for card in cards for flag in card['flags'])
    policy_text = '<section><h2>Các lựa chọn quy tắc trong bản đề xuất</h2><ul>' + ''.join(
        f'<li><b>{count} mục:</b> {e(policies.get(flag, flag))}</li>' for flag, count in counts.items()) + '</ul></section>'
    body = []
    for i, card in enumerate(cards, 1):
        flags = ' · '.join(card['flags']) or 'Có căn cứ trực tiếp trong nguồn'
        body.append(f'<article><h2>{i}. {e(card["unit_id"])} <b>{e(card["label"])}</b></h2>'
                    f'<p>{e(card["document_id"])} · {e(card["location"])} · Chọn {e(card["selected_side"])}</p>'
                    f'<blockquote>{e(card["text"])}</blockquote><p>{e(card["rationale"])}</p>'
                    f'<p class="flag">{e(flags)}</p><details><summary>Ngữ cảnh</summary><pre>{e(chr(10).join(card["context"]))}</pre></details></article>')
    path.write_text('<!doctype html><html lang="vi"><meta charset="utf-8"><title>Gói đề xuất đối soát holdout</title>'
        '<style>body{font:16px/1.6 system-ui;max-width:1050px;margin:35px auto;padding:0 24px;background:#f5f7fb;color:#182337}'
        'article{background:white;padding:20px 25px;margin:18px 0;border:1px solid #dce2ec;border-radius:10px}h2{font-size:18px}'
        'h2 b{float:right;color:#075f50}blockquote{margin:15px 0;padding:12px;border-left:4px solid #889bbb;background:#f5f7fa}'
        'pre{white-space:pre-wrap}.flag{color:#765119}header{position:relative;background:#e8f1fb;padding:22px;border-radius:10px}</style>'
        f'<header><h1>Đề xuất đối soát — chờ người xác nhận</h1><p>Giữ {manifest["saved_human_decisions"]} quyết định đã lưu; '
        f'đề xuất {manifest["machine_proposals"]} mục còn lại. Có {manifest["items_with_flags"]} mục cần chú ý quy tắc/ngữ cảnh.</p>'
        '<p>Đây là bản máy đề xuất sau A/B. Chưa phê duyệt gold, chưa xác nhận đủ trang PDF và chưa tính kết quả mô hình. '
        'Các trường gợi ý có span riêng. Quyết định người đã lưu và nhãn A/B giữ nguyên.</p>'
        '<p><a href="review_summary.csv">Bảng 42 mục</a> · <a href="units_candidate.csv">Nhãn đoạn đề xuất</a> · '
        '<a href="tasks_candidate.csv">Nhiệm vụ đề xuất</a> · <a href="field_suggestions.json">Gợi ý trường</a></p></header>'
        + policy_text + ''.join(body) + '</html>', encoding='utf-8')


def accept_unit_labels(session, packet, reviewer, rationale):
    """Chỉ gọi sau khi người duyệt chấp nhận gói cụ thể; không duyệt task/E5."""
    packet = Path(packet).resolve()
    if not packet.is_relative_to(session.path / 'review_packets'):
        raise ValueError('Gói không thuộc phiên này.')
    manifest = adj.human.read_json(packet / 'packet_manifest.json')
    if not reviewer.strip() or not rationale.strip():
        raise ValueError('Cần mã người thực sự nghiệm thu và lý do xác nhận gói.')
    if manifest['source_state_sha256'] != session.expected_hash:
        raise ValueError('Người đã sửa thêm quyết định; phải cập nhật gói trước khi nghiệm thu.')
    for name, digest in manifest['outputs'].items():
        if Path(name).name != name or adj.human.io.sha256(packet / name) != digest:
            raise ValueError('Gói đã đổi sau khi xuất; không phê duyệt.')
    session.check_sources()
    if adj.human.io.sha256(session.state_path) != session.expected_hash:
        raise ValueError('Có quyết định người mới trong lúc đọc; phải cập nhật gói.')
    rows = adj.human.io.read_csv_rows(packet / 'units_candidate.csv', True)[1]
    if len(rows) != len(session.active_units()) or len({r['annotation_unit_id'] for r in rows}) != len(rows):
        raise ValueError('Bộ unit thiếu hoặc trùng ID.')
    for row in rows:
        if (row['task_present'], row['commune_relevance']) not in {('0', '0'), ('1', '0'), ('1', '1')}:
            raise ValueError('Nhãn không hợp lệ.')
        row.update(approved_by=reviewer.strip(), label_status='approved',
                   research_status='HUMAN_ACCEPTED_UNIT_LABELS_NOT_TASK_GOLD')
    target = packet / 'accepted_unit_labels'
    lock = adj.human.io.acquire_lock(target)
    try:
        if target.exists():
            raise ValueError('Gói đã được nghiệm thu; không ghi đè.')
        stage = packet / ('.accepting_' + uuid.uuid4().hex + '.tmp')
        stage.mkdir()
        adj.human.io.write_csv_atomic(stage / 'units_approved.csv', list(rows[0]), rows)
        adj.human.write_json(stage / 'approval_manifest.json', dict(approved_utc=adj.human.now(),
            reviewer_id=reviewer.strip(), rationale=rationale.strip(),
            packet_manifest_sha256=adj.human.io.sha256(packet / 'packet_manifest.json'),
            units_sha256=adj.human.io.sha256(stage / 'units_approved.csv'),
            source_state_sha256=session.expected_hash, scope='UNIT_LABELS_ONLY',
            annotation_protocol=manifest['annotation_protocol'],
            tasks_approved=False, routing_approved=False, document_coverage_confirmed=False,
            evaluation_run=False))
        if adj.human.io.sha256(session.state_path) != session.expected_hash:
            raise ValueError('Quyết định người vừa đổi; chưa phát hành bản approved.')
        stage.rename(target)
    finally:
        adj.human.io.release_lock(lock)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch', type=Path, default=adj.human.DEFAULT_BATCH)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--specification', type=Path)
    mode.add_argument('--accept-unit-labels', type=Path, metavar='PACKET',
                      help='Chỉ dùng sau khi người có thẩm quyền đã duyệt gói được chỉ rõ.')
    parser.add_argument('--reviewer-id', default='')
    parser.add_argument('--approval-rationale', default='')
    args = parser.parse_args()
    session = adj.Session(args.batch / adj.human.DIRECTORY / adj.FOLDER)
    if args.accept_unit_labels:
        print(accept_unit_labels(session, args.accept_unit_labels, args.reviewer_id, args.approval_rationale))
        return
    specification = adj.human.read_json(args.specification)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f')
    target = session.path / 'review_packets' / stamp
    manifest = build(session, specification, target)
    print(json.dumps(dict(path=str(target), **{k: manifest[k] for k in
                     ['saved_human_decisions', 'machine_proposals', 'items_with_flags', 'units', 'tasks', 'field_suggestions']}), indent=2))


if __name__ == '__main__':
    main()
