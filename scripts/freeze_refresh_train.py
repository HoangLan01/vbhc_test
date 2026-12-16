"""Khóa gold TRAIN refresh sau xác nhận người dùng; không sửa gold/split cũ."""
import argparse
import copy
import hashlib
import json
import os
import shutil
import sys
import uuid
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import adjudicate_batch as review
from prepare_research_refresh import REQUIRED

io = review.storage
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BATCH = ROOT / 'data/annotations/research_refresh/20261207_074912_493f94d5'
OUTPUT_DIR = 'approved_train_v1'


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]


def validate_mapping(units, mapping, segments):
    """Kiểm tra đầy đủ từng member, thứ tự, nguồn và hash text; không đổi unit."""
    by_unit = defaultdict(list)
    for row in mapping:
        by_unit[row[review.KEY]].append(row)
    if set(by_unit) != {r[review.KEY] for r in units}:
        raise ValueError('Mapping không phủ đúng tập unit TRAIN.')
    source = {r['segment_id']: r for r in segments}
    owner = set()
    for unit in units:
        rows = sorted(by_unit[unit[review.KEY]], key=lambda r: int(r['member_order']))
        members = unit['member_segment_ids'].split(';')
        if [r['segment_id'] for r in rows] != members:
            raise ValueError('Mapping member hoặc thứ tự khác unit gold.')
        texts = []
        for row in rows:
            key = row['segment_id']
            if key in owner or key not in source:
                raise ValueError('Segment bị dùng lại hoặc thiếu nguồn.')
            owner.add(key)
            segment = source[key]
            if row['document_id'] != unit['document_id'] or segment['document_id'] != unit['document_id']:
                raise ValueError('Mapping chứa tài liệu khác unit.')
            if row['source_location'] != segment['source_location']:
                raise ValueError('Vị trí nguồn trong mapping đã đổi.')
            if hashlib.sha256(segment['segment_text'].encode('utf-8')).hexdigest() != row['segment_text_sha256']:
                raise ValueError('Hash text segment không khớp mapping.')
            texts.append(segment['segment_text'])
        # Bảo toàn các unit gold cũ chỉ khác khoảng trắng đã được ghi nhận trước đó.
        if ' '.join(unit['unit_text'].split()) != ' '.join('\n'.join(texts).split()):
            raise ValueError('Nội dung unit khác nguồn member, không tự sửa nhãn/text.')


def verify_audit(decisions, path, decisions_hash):
    events = [r for r in read_jsonl(path) if r.get('event_type') == 'batch_adjudication.saved']
    last = {r[review.KEY]: r for r in events}
    for row in decisions:
        event = last.get(row[review.KEY], {})
        fields = [review.KEY, 'adjudicator_id', 'resolved_task_present', 'resolved_commune_relevance']
        if any(event.get(k) != row[k] for k in fields) or event.get('utc') != row['updated_utc']:
            raise ValueError('Quyết định không khớp sự kiện lưu của người duyệt.')
    if decisions and (not events or events[-1]['output_sha256'] != decisions_hash):
        raise ValueError('Hash quyết định không khớp sự kiện lưu cuối.')


def freeze(batch=DEFAULT_BATCH, approved_by='', approval_note='', root=ROOT,
           expected_new=120, expected_old=167):
    """Tạo phiên bản mới có snapshot, chỉ sau khi người dùng đã duyệt bản cụ thể."""
    root, batch = Path(root).resolve(), Path(batch).resolve()
    if not batch.is_relative_to(root / 'data/annotations/research_refresh'):
        raise ValueError('Lô nằm ngoài thư mục research_refresh.')
    if not approved_by.strip() or not approval_note.strip():
        raise ValueError('Cần người phê duyệt và căn cứ xác nhận rõ ràng.')
    destination = batch / OUTPUT_DIR
    if destination.exists():
        raise ValueError('Phiên bản approved đã tồn tại; dùng --check, không ghi đè.')
    sources = {}

    def register(path, expected=None):
        path = (root / path).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise ValueError('Nguồn thiếu hoặc nằm ngoài workspace.')
        digest = io.sha256(path)
        if expected is not None and digest != expected:
            raise ValueError('Nguồn không khớp hash đã khóa: ' + path.name)
        if path in sources and sources[path] != digest:
            raise ValueError('Nguồn thay đổi trong lúc đọc: ' + path.name)
        sources[path] = digest
        return path

    def verify_manifest(meta):
        for key, digest in meta['source_hashes'].items():
            register(meta['source_paths'][key], digest)

    preparation_path = register(batch / 'preparation_manifest.json')
    preparation = read_json(preparation_path)
    verify_manifest(preparation)
    for name, digest in preparation['output_hashes'].items():
        register(batch / name, digest)
    candidate_path = register(batch / 'train_refresh_reviewed_candidate.csv')
    candidate_manifest_path = register(candidate_path.with_suffix('.manifest.json'))
    candidate_manifest = read_json(candidate_manifest_path)
    register(candidate_path, candidate_manifest['candidate_sha256'])
    verify_manifest(candidate_manifest)
    paths, decisions_path, qc_path = review.review_paths(root, batch)
    paths = {k: register(p) for k, p in paths.items()}
    decisions_path, qc_path = register(decisions_path), register(qc_path)
    decisions_manifest = read_json(register(decisions_path.with_suffix('.manifest.json')))
    verify_manifest(decisions_manifest)
    a, b, context = [io.read_csv_rows(p)[1] for p in paths.values()]
    decisions = io.read_csv_rows(decisions_path)[1]
    review.validate_refresh_sources(root, batch, a, b)
    candidate = io.read_csv_rows(candidate_path)[1]
    if candidate != review.build_review_candidate(a, b, context, decisions):
        raise ValueError('Bản nghiệm thu khác tổng hợp từ nhãn/đối soát người đã lưu.')
    verify_audit(decisions, register(decisions_path.with_suffix('.audit.jsonl')), sources[decisions_path])
    if len(candidate) != expected_new:
        raise ValueError('Số unit mới khác phạm vi người dùng xác nhận.')

    old_gold_path = register(preparation['source_paths']['gold'])
    old_manifest = read_json(register(old_gold_path.with_suffix('.manifest.json')))
    register(old_gold_path, old_manifest['approved_sha256'])
    split_path = register(preparation['source_paths']['split'], old_manifest['split_sha256'])
    split_headers, split = io.read_csv_rows(split_path)
    io.validate_unique(split, 'document_id', 'split cũ')
    split_by_doc = {r['document_id']: r for r in split}
    gold_headers, gold = io.read_csv_rows(old_gold_path)
    io.validate_unique(gold, review.KEY, 'gold cũ')
    old = [r for r in gold if split_by_doc[r['document_id']]['split'] == 'train']
    if len(old) != expected_old or any(r['label_status'] != 'approved' for r in old):
        raise ValueError('TRAIN cũ khác số lượng hoặc chưa approved.')
    if {r[review.KEY] for r in old} & {r[review.KEY] for r in candidate}:
        raise ValueError('Unit mới trùng định danh gold TRAIN cũ.')
    original_ids = {r[review.KEY] for r in gold}
    original_members = {s for r in gold for s in r['member_segment_ids'].split(';')}
    if any(r[review.KEY] in original_ids or set(r['member_segment_ids'].split(';')) & original_members for r in candidate):
        raise ValueError('Unit mới trùng ID/member với gold cũ, kể cả DEV/TEST.')

    reservation_path = register(root / 'data/splits/research_refresh_holdout_reservation.json')
    reservation = read_json(reservation_path)
    reserved_ids = {r['document_id'] for r in reservation['reserved_documents']}
    reserved_hashes = {r['file_sha256'] for r in reservation['reserved_documents']}
    used_documents = {r['document_id'] for r in old + candidate}
    if used_documents & reserved_ids or any(split_by_doc.get(k, {}).get('split') != 'train' for k in used_documents):
        raise ValueError('Bộ ghép chứa DEV/TEST hoặc tài liệu giữ riêng holdout.')
    document_path = register(preparation['source_paths']['documents'])
    documents = {r['document_id']: r for r in io.read_csv_rows(document_path)[1]}
    raw_paths = set()
    for key in used_documents:
        doc = documents[key]
        if doc['file_sha256'] in reserved_hashes or any(not doc.get(f, '').strip() for f in REQUIRED):
            raise ValueError('Tài liệu TRAIN thiếu metadata hoặc khớp hash holdout.')
        raw_paths.add(register(root / doc['filename'], doc['file_sha256']))

    old_ids = {r[review.KEY] for r in old}
    old_mapping_path = register(preparation['source_paths']['mapping'])
    mapping_headers, mapping = io.read_csv_rows(old_mapping_path)
    mapping = [r for r in mapping if r[review.KEY] in old_ids]
    new_mapping_path = register(batch / 'train_unit_mapping.csv')
    new_headers, new_mapping = io.read_csv_rows(new_mapping_path)
    if new_headers != mapping_headers:
        raise ValueError('Schema mapping mới khác mapping cũ.')
    mapping += new_mapping
    segments_path = register(preparation['source_paths']['segments'])
    validate_mapping(old + candidate, mapping, io.read_csv_rows(segments_path)[1])

    old_context_path = register(batch / 'train_existing_with_context.jsonl')
    new_context_path = register(batch / 'train_new_context.jsonl')
    old_context, new_context = read_jsonl(old_context_path), read_jsonl(new_context_path)
    for name, records, units in [('cũ', old_context, old), ('mới', new_context, candidate)]:
        io.validate_unique(records, review.KEY, 'context ' + name)
        by_context = {r[review.KEY]: r for r in records}
        if set(by_context) != {r[review.KEY] for r in units}:
            raise ValueError('Context không phủ đúng tập unit ' + name)
        for unit in units:
            ctx = by_context[unit[review.KEY]]
            if (ctx['document_id'], ctx['task_text'], ctx['source_members']) != (
                    unit['document_id'], unit['unit_text'], unit['member_segment_ids'].split(';')):
                raise ValueError('Context khác identity/text/member gold.')
            if ctx.get('group_review_required'):
                raise ValueError('TRAIN cũ còn xung đột nhóm chưa xử lý.')
            if name == 'cũ' and any(ctx.get(k) != unit[k] for k in ['task_present', 'commune_relevance']):
                raise ValueError('Nhãn context TRAIN cũ khác gold approved.')

    now = datetime.now(timezone.utc)
    approval_id = 'train_refresh_' + batch.name + '_v1'
    approved = []
    for row in candidate:
        item = dict(row, label_status='approved', research_status='HUMAN_CONFIRMED_TRAIN_REFRESH_GOLD',
                    approval_id=approval_id, approved_by=approved_by.strip(), approved_at_utc=now.isoformat())
        approved.append(item)
    combined = copy.deepcopy(old) + approved
    io.validate_unique(combined, review.KEY, 'TRAIN ghép')
    unit_by_id = {r[review.KEY]: r for r in combined}
    combined_context = []
    for source in old_context + new_context:
        unit = unit_by_id[source[review.KEY]]
        item = copy.deepcopy(source)
        item.update(task_present=unit['task_present'], commune_relevance=unit['commune_relevance'],
                    label_status='approved', split='train', source_gold_approval_id=unit['approval_id'],
                    source_component='existing_train_gold' if unit[review.KEY] in old_ids else 'train_refresh_approved')
        combined_context.append(item)
    combined_headers = list(dict.fromkeys(gold_headers + list(approved[0])))
    train_split = [r for r in split if r['document_id'] in used_documents]
    source_paths = {str(p.relative_to(root)): digest for p, digest in sources.items()}
    snapshot = root / 'evidence/batch_freezes' / (approval_id + now.strftime('_%Y%m%d_%H%M%S_%f'))
    staged = batch / ('.' + OUTPUT_DIR + '_' + uuid.uuid4().hex + '.tmp')
    if staged.resolve().parent != batch or destination.resolve().parent != batch:
        raise ValueError('Đường dẫn ghi/đổi tên nằm ngoài lô được phép.')
    lock = io.acquire_lock(destination)
    try:
        if destination.exists():
            raise ValueError('Phiên bản approved vừa được tạo ở nơi khác; không ghi đè.')
        staged.mkdir(exist_ok=False)
        snapshot.mkdir(parents=True, exist_ok=False)
        # Snapshot tập trung vào nhãn, ngữ cảnh, quyết định và khóa nguồn liên quan.
        copied_sources = {}
        for path, digest in sources.items():
            if path in raw_paths or path in {segments_path, old_mapping_path} or path.name == 'annotation_unit_proposals.csv':
                continue
            target = snapshot / 'sources' / path.relative_to(root)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
            if io.sha256(target) != digest:
                raise ValueError('Snapshot nguồn không khớp hash.')
            copied_sources[str(path.relative_to(root))] = str(target.relative_to(root))
        runner_copy = snapshot / 'freeze_refresh_train.py'
        shutil.copy2(Path(__file__), runner_copy)
        io.write_csv_atomic(staged / 'train_refresh_units_approved.csv', list(approved[0]), approved)
        io.write_csv_atomic(staged / 'train_combined_units_approved.csv', combined_headers, combined)
        io.write_csv_atomic(staged / 'train_combined_mapping.csv', mapping_headers, mapping)
        io.write_csv_atomic(staged / 'train_combined_split.csv', split_headers, train_split)
        with (staged / 'train_combined_approved_with_context.jsonl').open('x', encoding='utf-8') as stream:
            for row in combined_context:
                stream.write(json.dumps(row, ensure_ascii=False) + '\n')
        output_hashes = {p.name: io.sha256(p) for p in staged.iterdir() if p.is_file()}
        for name, digest in output_hashes.items():
            shutil.copy2(staged / name, snapshot / name)
            if io.sha256(snapshot / name) != digest:
                raise ValueError('Snapshot đầu ra không khớp hash.')
        if any(io.sha256(path) != digest for path, digest in sources.items()):
            raise ValueError('Nguồn thay đổi trong lúc snapshot; chưa công bố bản approved.')
        manifest = dict(approval_id=approval_id, approved_by=approved_by.strip(), approval_basis=approval_note.strip(),
            approved_at_utc=now.isoformat(), new_unit_count=len(approved), reused_unit_count=len(old),
            combined_unit_count=len(combined), document_count=len(used_documents),
            new_label_counts=dict(Counter(r['task_present'] + '/' + r['commune_relevance'] for r in approved)),
            combined_label_counts=dict(Counter(r['task_present'] + '/' + r['commune_relevance'] for r in combined)),
            new_label_origins=dict(Counter(r['label_origin'] for r in approved)), approved=True,
            training_permitted=True, scope='TRAIN labels for unit task detection and commune relevance only',
            training_executed=False, old_gold_and_split_modified=False, holdout_modified=False,
            source_hashes=source_paths, copied_sources=copied_sources, raw_sources_hashed_not_copied=True,
            output_hashes=output_hashes, snapshot=str(snapshot.relative_to(root)),
            code_sha256=io.sha256(Path(__file__)))
        io.write_json_atomic(staged / 'approval_manifest.json', manifest)
        io.write_json_atomic(snapshot / 'freeze_manifest.json', manifest)
        # Chỉ công bố thư mục cuối sau khi mọi đầu ra và snapshot đã kiểm tra xong.
        os.replace(staged, destination)
    finally:
        io.release_lock(lock)
    return destination, manifest


def check(batch=DEFAULT_BATCH, root=ROOT):
    root, batch = Path(root).resolve(), Path(batch).resolve()
    if not batch.is_relative_to(root / 'data/annotations/research_refresh'):
        raise ValueError('Lô nằm ngoài research_refresh.')
    output = batch / OUTPUT_DIR
    manifest = read_json(output / 'approval_manifest.json')
    snapshot = (root / manifest['snapshot']).resolve()
    if not snapshot.is_relative_to(root / 'evidence/batch_freezes'):
        raise ValueError('Snapshot nằm ngoài thư mục chứng cứ.')
    if read_json(snapshot / 'freeze_manifest.json') != manifest:
        raise ValueError('Manifest snapshot không khớp bản approved.')
    for name, digest in manifest['output_hashes'].items():
        if Path(name).name != name or io.sha256(output / name) != digest or io.sha256(snapshot / name) != digest:
            raise ValueError('Đầu ra approved hoặc snapshot đã đổi.')
    for source, copied in manifest['copied_sources'].items():
        path = (root / copied).resolve()
        if not path.is_relative_to(snapshot) or io.sha256(path) != manifest['source_hashes'][source]:
            raise ValueError('Nguồn trong snapshot đã đổi.')
    if io.sha256(snapshot / 'freeze_refresh_train.py') != manifest['code_sha256']:
        raise ValueError('Snapshot mã khóa gold đã đổi.')
    changed = [p for p, digest in manifest['source_hashes'].items()
               if not (root / p).is_file() or io.sha256(root / p) != digest]
    allowed = []
    from review_manifest_metadata import verified_reserved_metadata_update
    for name in changed:
        if ((root / name).resolve() == root / 'data/processed/documents_manifest.csv'
                and verified_reserved_metadata_update(root, manifest['source_hashes'][name])):
            allowed.append(name)
    return dict(status='passed', new_approved=manifest['new_unit_count'], reused_approved=manifest['reused_unit_count'],
                total_approved=manifest['combined_unit_count'], current_sources_changed=len(changed),
                verified_reserved_metadata_updates=len(allowed), unsafe_source_changes=len(changed) - len(allowed),
                output=str(output.relative_to(root)), training_executed=False)


def main():
    for stream in [sys.stdout, sys.stderr]:
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch', type=Path, default=DEFAULT_BATCH)
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--approved-by', default='')
    parser.add_argument('--approval-note', default='')
    args = parser.parse_args()
    if args.check:
        result = check(args.batch)
    else:
        output, manifest = freeze(args.batch, args.approved_by, args.approval_note)
        result = dict(output=str(output.relative_to(ROOT)), new_approved=manifest['new_unit_count'],
                      reused_approved=manifest['reused_unit_count'], total_approved=manifest['combined_unit_count'],
                      label_counts=manifest['combined_label_counts'], snapshot=manifest['snapshot'], training_executed=False)
    print(json.dumps(result, ensure_ascii=True, indent=2))


if __name__ == '__main__':
    main()
