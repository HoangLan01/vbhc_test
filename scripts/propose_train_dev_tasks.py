"""Điền đề xuất task TRAIN/DEV từ nguồn bằng luật cục bộ; tuyệt đối chưa là gold."""
import argparse
import copy
import hashlib
import json
import sys
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import task_workbench_core as rules
import holdout_annotation_core as human
from train_task_phobert import load_train_dev
from holdout_guard import assert_development_documents, reserved_documents

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TRAIN = human.DEFAULT_BATCH / 'approved_train_v1'
METHOD = 'source_rules_with_existing_unit_gold_seed_v2'
SCOPE = 'MACHINE_ASSISTED_TRAIN_DEV_UNIT_TASK_DRAFT'


def proposals_for_unit(unit, segments):
    """Không chuyển nhãn unit thành task gold; nhãn phạm vi chỉ là gợi ý yếu."""
    by_id = {s['segment_id']: s for s in segments}
    members = unit['member_segment_ids'].split(';')
    if any(k not in by_id or by_id[k]['document_id'] != unit['document_id'] for k in members):
        raise ValueError('Unit thiếu member nguồn hoặc trộn tài liệu.')
    selected = [by_id[k] for k in members]
    generated = rules.propose(selected)
    if not generated and unit['task_present'] == '1':
        # Unit người đã gán dương mà luật không bắt được: giữ toàn unit để người tách/chốt.
        quote = '\n'.join(s['segment_text'] for s in selected)
        generated = [dict(task_id='TASK_UNIT_CAND_' + hashlib.sha256(unit['annotation_unit_id'].encode()).hexdigest()[:20],
            document_id=unit['document_id'], member_segment_ids=members,
            fields=dict(task_text=quote, source_actor='', actor_role='', deadline_raw='', deadline_iso='', deliverable=''),
            field_evidence={}, flags=['UNIT_GOLD_POSITIVE_SEED_NOT_TASK_GOLD'], confidence='unscored')]
    result = []
    for proposal in generated:
        fields = {k: str(proposal['fields'].get(k, '')).strip() for k in rules.FIELDS}
        quote = fields['task_text']
        if not quote:
            continue
        anchors = proposal['member_segment_ids']
        evidence = {}
        for key in ['task_text', 'source_actor', 'deadline_raw', 'deliverable']:
            if not fields[key]:
                evidence[key] = []
                continue
            if len(anchors) == 1:
                segment = by_id[anchors[0]]
                old = proposal.get('field_evidence', {}).get(key)
                start = old['start'] if old and 'start' in old else segment['segment_text'].find(fields[key])
                while start >= 0 and start < len(segment['segment_text']) and segment['segment_text'][start].isspace():
                    start += 1
                if start < 0 or segment['segment_text'][start:start+len(fields[key])] != fields[key]:
                    raise ValueError('Trường đề xuất không khớp nguyên văn nguồn.')
                evidence[key] = [dict(segment_id=segment['segment_id'], source_location=segment['source_location'],
                    start=start, end=start+len(fields[key]), coordinate='raw_segment_text')]
            elif key == 'task_text':
                joined = '\n'.join(by_id[k]['segment_text'] for k in anchors)
                start, offset = joined.find(fields[key]), 0
                if start < 0:
                    raise ValueError('Seed unit không khớp nguồn nhiều member.')
                end = start + len(fields[key])
                refs = []
                for k in anchors:
                    length = len(by_id[k]['segment_text'])
                    a, b = max(start, offset), min(end, offset + length)
                    if a < b:
                        refs.append(dict(segment_id=k, source_location=by_id[k]['source_location'],
                            start=a-offset, end=b-offset, coordinate='raw_segment_text'))
                    offset += length + 1
                evidence[key] = refs
            else:
                evidence[key] = []
        fields['source_text'] = quote
        evidence['source_text'] = copy.deepcopy(evidence['task_text'])
        fields['deadline_type'] = ('trước ngày' if fields['deadline_raw'].lower().startswith('trước') else
                                   'chậm nhất' if fields['deadline_raw'].lower().startswith('chậm nhất') else '')
        # Chỉ điền gợi ý phạm vi từ unit; nhiều task trong cùng unit có thể khác phạm vi.
        fields['commune_relevance'] = unit['commune_relevance']
        flags = list(proposal.get('flags', [])) + ['MACHINE_DRAFT_NOT_GOLD', 'TASK_SCOPE_FROM_UNIT_WEAK_REQUIRES_REVIEW']
        if unit['task_present'] == '0':
            flags.extend(['CONFLICT_WITH_EXISTING_NEGATIVE_UNIT', 'EXCLUDED_FROM_PRIMARY_REVIEW_BY_EXISTING_UNIT_GOLD'])
        result.append(dict(task_id=proposal['task_id'], unit_id=unit['annotation_unit_id'],
            document_id=unit['document_id'], lifecycle='active' if unit['task_present'] == '1' else 'excluded_by_existing_unit_gold',
            derived_from=[], fields=fields,
            evidence=evidence, anchor_segment_ids=anchors, label_status='machine_suggested',
            reviewer_id='', rationale='', updated_utc='', machine_proposal=True,
            proposal_origin=METHOD, source_unit_task_present=unit['task_present'],
            source_unit_commune_relevance=unit['commune_relevance'], flags=flags))
    return result


class TrainDevSession(human.Session):
    allowed_root = 'data/annotations/task_proposals_train_dev'
    allowed_folder = 'review_workbench'

    def __init__(self, path, role='A', root=ROOT):
        super().__init__(path, role, root)
        if self.manifest.get('scope') != SCOPE:
            raise ValueError('Không phải lô đề xuất TRAIN/DEV đã khai báo.')
        batch_manifest = human.read_json(self.path.parent / 'batch_manifest.json')
        completion = human.read_json(self.path.parent / 'completion.json')
        if (completion['status'] != 'complete' or completion['batch_manifest_sha256'] != human.io.sha256(self.path.parent / 'batch_manifest.json')
                or batch_manifest['workbench_manifest_sha256'] != self.manifest_hash):
            raise ValueError('Lô đề xuất chưa hoàn tất hoặc manifest đã đổi.')
        if any(human.io.sha256(self.path.parent / n) != h for n,h in batch_manifest['machine_output_hashes'].items()):
            raise ValueError('Đề xuất gốc của máy đã bị sửa; không mở phiên để ghi đè.')
        splits = {r['document_id']: r['split'] for r in human.io.read_csv_rows(
            self.root / 'data/splits/batch_01_unit_split.csv', True)[1]}
        reserved = reserved_documents(self.root / 'data/splits/research_refresh_holdout_reservation.json')
        forbidden_hashes = {r['file_sha256'] for r in reserved}
        assert_development_documents(self.documents, self.root)
        if any(splits.get(k) not in {'train', 'dev'} or d['file_sha256'] in forbidden_hashes for k, d in self.documents.items()):
            raise ValueError('Lô có TEST hoặc nguồn giữ riêng holdout.')

    def progress(self):
        result = super().progress()
        result.update(machine_predictions_used=True, scope=SCOPE,
                      pending_machine_tasks=sum(t['label_status'] == 'machine_suggested' for t in self.tasks()))
        return result

    def mark_document(self, *args):
        raise ValueError('Lô này chỉ có các unit đã lấy mẫu, chưa được coi là gold đủ toàn văn/E5.')


def prepare(approved_train=DEFAULT_TRAIN, root=ROOT):
    root = Path(root).resolve()
    approved_train = (root / approved_train).resolve()
    data, loader_hashes = load_train_dev(root, approved_train)
    units = [dict(r, source_split=partition) for partition, rows in data.items() for r in rows]
    documents_path = root / 'data/processed/documents_manifest.csv'
    segments_path = root / 'data/processed/candidate_segments.csv'
    split_path = root / 'data/splits/batch_01_unit_split.csv'
    reservation_path = root / 'data/splits/research_refresh_holdout_reservation.json'
    inputs = [documents_path, segments_path, split_path, reservation_path,
        root / 'data/annotations/gold_batch_01_units_approved_v2.csv',
        root / 'data/annotations/gold_batch_01_units_approved_v2.manifest.json',
        approved_train / 'approval_manifest.json', approved_train / 'train_combined_units_approved.csv']
    bindings = {str(p.relative_to(root)): human.io.sha256(p) for p in inputs}
    selected_docs = {u['document_id'] for u in units}
    assert_development_documents(selected_docs, root)
    reserved_hashes = {r['file_sha256'] for r in reserved_documents(reservation_path)}
    docs = [d for d in human.io.read_csv_rows(documents_path, True)[1] if d['document_id'] in selected_docs]
    split_map = {r['document_id']: r['split'] for r in human.io.read_csv_rows(split_path, True)[1]}
    for doc in docs:
        if split_map.get(doc['document_id']) not in {'train', 'dev'} or doc['file_sha256'] in reserved_hashes:
            raise ValueError('Phạm vi nguồn ngoài TRAIN/DEV hoặc khớp holdout.')
        raw = (root / doc['filename']).resolve()
        if not raw.is_relative_to(root) or human.io.sha256(raw) != doc['file_sha256']:
            raise ValueError('Nguồn gốc thiếu hoặc sai hash.')
        bindings[str(raw.relative_to(root))] = doc['file_sha256']
        doc['split'] = split_map[doc['document_id']]
    if {d['document_id'] for d in docs} != selected_docs:
        raise ValueError('Thiếu tài liệu trong manifest.')
    segments = [s for s in human.io.read_csv_rows(segments_path, True)[1] if s['document_id'] in selected_docs]
    by_segment = {s['segment_id']: s for s in segments}
    tasks, coverage, source_units = [], [], []
    state = dict(version=1, revision=0, units={}, qc={}, labels={'A': {}, 'B': {}},
                 tasks={'A': [], 'B': []}, document_checks={'A': {}, 'B': {}})
    for unit in units:
        generated = proposals_for_unit(unit, [by_segment[k] for k in unit['member_segment_ids'].split(';')])
        tasks.extend(generated)
        key = unit['annotation_unit_id']
        state['units'][key] = dict(unit_id=key, lifecycle='active', parents=[],
            ranges=[dict(source_unit_id=key, start=0, end=len(unit['unit_text']))])
        source_units.append(dict(**{k: unit[k] for k in human.annotation.CONTEXT_COLUMNS},
            source_split=unit['source_split'], source_unit_task_present=unit['task_present'],
            source_unit_commune_relevance=unit['commune_relevance']))
        coverage.append(dict(annotation_unit_id=key, document_id=unit['document_id'], split=unit['source_split'],
            existing_task_present=unit['task_present'], existing_commune_relevance=unit['commune_relevance'],
            proposals=len(generated), seeded_from_positive_unit=int(any('UNIT_GOLD_POSITIVE_SEED_NOT_TASK_GOLD' in t['flags'] for t in generated)),
            has_rule_gold_conflict=int(unit['task_present'] == '0' and bool(generated))))
        if unit['task_present'] == '0':
            # Tái dùng nhãn âm người đã phê duyệt, không mạo danh một lần review task mới.
            state['labels']['A'][key] = dict(task_present='0', commune_relevance='0', label_status='draft',
                annotator_id=unit.get('approved_by', ''), notes='Tái dùng nhãn unit âm đã approved; đề xuất luật mâu thuẫn giữ riêng để audit, chưa là gold toàn văn.',
                task_inventory_complete=True, source='existing_approved_negative_unit',
                source_approval_id=unit.get('approval_id', ''))
    if len({t['task_id'] for t in tasks}) != len(tasks):
        raise ValueError('Task candidate trùng ID; cần kiểm tra mapping unit.')
    state['tasks']['A'] = tasks
    stamp = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f') + '_' + uuid.uuid4().hex[:6]
    destination = root / 'data/annotations/task_proposals_train_dev' / stamp
    destination.mkdir(parents=True, exist_ok=False)
    workbench = destination / 'review_workbench'
    workbench.mkdir()
    human.io.write_csv_atomic(workbench / 'source_units.csv', list(source_units[0]), source_units)
    human.io.write_csv_atomic(workbench / 'source_segments.csv', list(segments[0]), segments)
    human.io.write_csv_atomic(workbench / 'source_documents.csv', list(docs[0]), docs)
    human.write_json(workbench / 'state.json', state)
    human.write_json(destination / 'machine_proposals.json', dict(method=METHOD, tasks=tasks,
        gold=False, reviewer_id='', scope=SCOPE))
    flat = []
    for t in tasks:
        flat.append(dict(task_id=t['task_id'], annotation_unit_id=t['unit_id'], document_id=t['document_id'],
            split=split_map[t['document_id']], **t['fields'], evidence_json=json.dumps(t['evidence'], ensure_ascii=False),
            source_unit_task_present=t['source_unit_task_present'], source_unit_commune_relevance=t['source_unit_commune_relevance'],
            flags=';'.join(t['flags']), lifecycle=t['lifecycle'], proposal_method=METHOD, label_status='machine_suggested',
            reviewer_id='', approved='0', gold_unit=''))
    headers = list(flat[0]) if flat else ['task_id','annotation_unit_id','document_id','split',*human.FIELDS,
        'evidence_json','source_unit_task_present','source_unit_commune_relevance','flags','lifecycle','proposal_method',
        'label_status','reviewer_id','approved','gold_unit']
    human.io.write_csv_atomic(destination / 'machine_proposals.csv', headers, flat)
    human.io.write_csv_atomic(destination / 'primary_task_proposals.csv', headers, [r for r in flat if r['lifecycle'] == 'active'])
    human.io.write_csv_atomic(destination / 'rule_gold_conflicts.csv', headers, [r for r in flat if r['lifecycle'] != 'active'])
    human.io.write_csv_atomic(destination / 'unit_coverage.csv', list(coverage[0]), coverage)
    manifest = dict(scope=SCOPE, created_utc=human.now(), proposal_method=METHOD,
        counts={k:len(v) for k,v in data.items()}, documents=len(docs), units=len(units),
        positive_units=sum(u['task_present'] == '1' for u in units), proposals=len(tasks),
        primary_review_proposals=sum(t['lifecycle'] == 'active' for t in tasks),
        excluded_rule_conflicts=sum(t['lifecycle'] != 'active' for t in tasks),
        proposals_by_split=dict(Counter(split_map[t['document_id']] for t in tasks)),
        reused_existing_negative_units=len(state['labels']['A']),
        conflict_units=sum(x['has_rule_gold_conflict'] for x in coverage),
        positive_units_seeded=sum(x['seeded_from_positive_unit'] for x in coverage),
        field_filled_counts={k:sum(bool(t['fields'][k]) for t in tasks) for k in human.FIELDS},
        human_reviewed_tasks=0, gold_approved=False, full_document_gold=False,
        holdout_accessed=False, machine_predictions_used=True, external_api_used=False,
        loader_source_hashes=loader_hashes, source_bindings=bindings,
        immutable_hashes={n:human.io.sha256(workbench / n) for n in ['source_units.csv','source_segments.csv','source_documents.csv']},
        initial_state_sha256=human.io.sha256(workbench / 'state.json'),
        original_units=len(units), flagged_units=0, code_sha256=human.io.sha256(Path(__file__)))
    human.write_json(workbench / 'manifest.json', manifest)
    human.write_json(destination / 'batch_manifest.json', dict(manifest,
        machine_output_hashes={n:human.io.sha256(destination / n) for n in ['machine_proposals.json','machine_proposals.csv',
            'primary_task_proposals.csv','rule_gold_conflicts.csv','unit_coverage.csv']},
        workbench_manifest_sha256=human.io.sha256(workbench / 'manifest.json')))
    if any(human.io.sha256(root / p) != h for p, h in bindings.items()):
        raise ValueError('Nguồn đổi trong lúc tạo đề xuất; không nghiệm thu lô.')
    human.write_json(destination / 'completion.json', dict(status='complete',
        batch_manifest_sha256=human.io.sha256(destination / 'batch_manifest.json'),
        holdout_accessed=False, gold_approved=False))
    return destination, manifest


def main():
    for stream in [sys.stdout, sys.stderr]:
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--approved-train', type=Path, default=DEFAULT_TRAIN)
    p.add_argument('--review-batch', type=Path)
    p.add_argument('--reviewer-id', default='')
    p.add_argument('--check', action='store_true')
    args = p.parse_args()
    if args.check and args.review_batch is None:
        p.error('--check cần --review-batch; không tạo lô khi chỉ muốn kiểm tra.')
    if args.review_batch:
        session = TrainDevSession(args.review_batch / 'review_workbench')
        if args.check:
            print(json.dumps(session.progress(), ensure_ascii=True, indent=2))
            return
        session.open()
        try:
            import tkinter as tk
            from holdout_workbench import Workbench
            window = tk.Tk()
            Workbench(window, session, args.reviewer_id)
            window.mainloop()
        finally:
            session.close()
    else:
        destination, manifest = prepare(args.approved_train)
        print(json.dumps(dict(output=str(destination.relative_to(ROOT)),
            **{k:manifest[k] for k in ['counts','positive_units','proposals','primary_review_proposals','excluded_rule_conflicts','proposals_by_split',
                'reused_existing_negative_units','conflict_units','positive_units_seeded','field_filled_counts',
                'human_reviewed_tasks','gold_approved','holdout_accessed','external_api_used']}), ensure_ascii=True, indent=2))


if __name__ == '__main__':
    main()
