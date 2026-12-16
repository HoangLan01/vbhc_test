"""Đồng bộ metadata đã duyệt và chuẩn bị A/B holdout trống; không chạy mô hình."""
import argparse
import copy
import json
import os
import shutil
import sqlite3
import sys
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import annotate_units as annotation
import review_manifest_metadata as metadata
from review_holdout_metadata import normalize_date
from review_near_duplicates import PairSession, is_reviewed
from prepare_research_refresh import build_groups
from freeze_refresh_train import validate_mapping

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BATCH = ROOT / 'data/annotations/research_refresh/20261207_074912_493f94d5'
DIRECTORY = 'holdout_labels_v1'
CONTEXT_FIELDS = annotation.CONTEXT_COLUMNS
FORM_FIELDS = annotation.REQUIRED_COLUMNS


def json_read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def json_write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def safe_batch(root, batch):
    root, batch = Path(root).resolve(), Path(batch).resolve()
    if not batch.is_relative_to(root / 'data/annotations/research_refresh'):
        raise ValueError('Lô nằm ngoài research_refresh.')
    return root, batch


def exposure_metadata(root, register):
    """Chỉ đọc identity/hash đã phân tích, không nạp text, nhãn hoặc model."""
    digests = set()
    database = root / 'data/operational/operations.sqlite3'
    if database.is_file():
        register(database)
        with sqlite3.connect(database.resolve().as_uri() + '?mode=ro', uri=True) as connection:
            tables = {r[0] for r in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if {'documents', 'analyses'} <= tables:
                digests.update(r[0] for r in connection.execute(
                    'SELECT DISTINCT d.source_sha256 FROM documents d JOIN analyses a ON a.document_id=d.id'))
    for path in (root / 'data/annotations/task_workbench').glob('*/session_manifest.json'):
        digests.add(json_read(register(path))['source_sha256'])
    return [dict(document_id='EXPOSURE_' + d[:24], file_sha256=d, family_id='') for d in sorted(digests)]


def plan(batch=DEFAULT_BATCH, root=ROOT):
    root, batch = safe_batch(root, batch)
    inputs = {}

    def register(path, expected=None):
        path = (root / path).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise ValueError('Nguồn thiếu hoặc ngoài workspace.')
        digest = metadata.sha256(path)
        if expected is not None and digest != expected:
            raise ValueError('Nguồn không khớp snapshot: ' + path.name)
        if path in inputs and inputs[path] != digest:
            raise ValueError('Nguồn đổi trong lúc đọc: ' + path.name)
        inputs[path] = digest
        return path

    def read(path):
        return metadata.read_csv_rows(register(path), required=True)

    preparation = json_read(register(batch / 'preparation_manifest.json'))
    for key, digest in preparation['source_hashes'].items():
        register(preparation['source_paths'][key], digest)
    for name, digest in preparation['output_hashes'].items():
        register(batch / name, digest)
    reservation_path = register(root / 'data/splits/research_refresh_holdout_reservation.json')
    reservation = json_read(reservation_path)
    if (root / reservation['batch']).resolve() != batch:
        raise ValueError('Lô không khớp reservation hiện hành.')
    reserved = {r['document_id']: r for r in reservation['reserved_documents']}
    if not reserved or len(reserved) != len(reservation['reserved_documents']):
        raise ValueError('Danh sách holdout rỗng hoặc trùng ID.')
    manifest_path = root / 'data/processed/documents_manifest.csv'
    global_review_path = root / 'data/annotations/manifest_metadata_review.csv'
    manifest_headers, documents = read(manifest_path)
    review_headers, global_review = read(global_review_path)
    metadata.validate_review_identity(documents, global_review)
    approved_path = batch / 'holdout_metadata_gui_recovered.csv'
    _, approved = read(approved_path)
    if len(approved) != len(reserved) or {r['document_id'] for r in approved} != set(reserved):
        raise ValueError('Biểu metadata không đúng tập holdout giữ riêng.')
    by_document = {r['document_id']: r for r in documents}
    approved_by_id = {r['document_id']: r for r in approved}
    for row in approved:
        key = row['document_id']
        metadata.validate_form_values(row, approving=True)
        if row['review_status'] != 'approved' or normalize_date(row['doc_date']) != row['doc_date']:
            raise ValueError('Metadata chưa approved hoặc ngày chưa hợp lệ.')
        if any(row[k] != by_document[key][k] for k in ['filename', 'file_sha256']):
            raise ValueError('Metadata đã đổi identity/hash nguồn.')
        if row['file_sha256'] != reserved[key]['file_sha256']:
            raise ValueError('Metadata không khớp hash reservation.')
        register(root / row['filename'], row['file_sha256'])
    updated_documents = copy.deepcopy(documents)
    updated_review = copy.deepcopy(global_review)
    changed_fields = Counter()
    for row in updated_documents:
        source = approved_by_id.get(row['document_id'])
        if source is not None:
            for field in metadata.EDITABLE_FIELDS:
                value = source[field].strip()
                changed_fields[field] += int(row[field] != value)
                row[field] = value
    for row in updated_review:
        source = approved_by_id.get(row['document_id'])
        if source is not None:
            for field in [*metadata.EDITABLE_FIELDS, 'reviewer_id', 'review_status', 'review_notes', 'research_status']:
                row[field] = source[field]

    split_path = root / 'data/splits/batch_01_unit_split.csv'
    _, split = read(split_path)
    if set(reserved) & {r['document_id'] for r in split}:
        raise ValueError('Holdout chứa tài liệu thuộc split cũ.')
    pair_session = PairSession(batch, root)
    for path in pair_session.dependencies:
        register(path)
    register(pair_session.path)
    holdout_pairs = [r for r in pair_session.rows if any(r['document_id_' + s] in reserved for s in ['a', 'b'])]
    if any(not is_reviewed(r) for r in holdout_pairs):
        raise ValueError('Còn cặp gần trùng liên quan holdout chưa được người duyệt chốt.')
    pair_audit = register(batch / 'near_duplicate_audit.jsonl')
    pair_events = [json.loads(s) for s in pair_audit.read_text(encoding='utf-8').splitlines() if s.strip()]
    latest = {e['pair_id']: e for e in pair_events if e.get('phase') == 'committed'}
    for row in holdout_pairs:
        event = latest.get(row['pair_id'], {})
        if (event.get('action') != 'finalize_pair' or not event.get('source_checked')
                or any(event.get(k) != row[k] for k in ['decision', 'reviewer_id'])):
            raise ValueError('Quyết định gần trùng không khớp nhật ký người duyệt.')
    # Cặp chưa duyệt ngoài holdout vẫn được giữ như cạnh bảo thủ, không xóa hay duyệt thay.
    _, prior_pairs = read(root / preparation['source_paths']['family_pairs'])
    pair_fields = ['document_id_a', 'document_id_b', 'review_status']
    pairs = prior_pairs + [{k: r[k] for k in pair_fields} for r in pair_session.rows]
    extra = exposure_metadata(root, register)
    _, pilot = read(root / preparation['source_paths']['pilot'])
    groups, group_by_doc = build_groups(updated_documents + extra, split, pairs,
        {r['document_id'] for r in pilot} | {r['document_id'] for r in extra})
    reserved_groups = {group_by_doc[key] for key in reserved}
    if reserved_groups != {r['proposed_group_id'] for r in reserved.values()}:
        raise ValueError('Nhóm đã duyệt khác reservation ban đầu; cần kiểm tra, không tự chọn lại.')
    for group_id in reserved_groups:
        group = groups[group_id]
        if group['exposed'] or group['legacy_splits'] or set(group['members']) - set(reserved):
            raise ValueError('Nhóm holdout nối sang dữ liệu đã dùng hoặc bị tách nhóm.')
        if len({approved_by_id[k]['family_id'] for k in group['members']}) != 1:
            raise ValueError('Family đã duyệt không thống nhất trong nhóm holdout.')
    if len({r['family_id'] for r in approved}) != len(reserved_groups):
        raise ValueError('Một family liên kết nhiều nhóm holdout dự kiến.')

    _, all_units = read(root / preparation['source_paths']['units'])
    units = [r for r in all_units if r['document_id'] in reserved]
    _, all_segments = read(root / preparation['source_paths']['segments'])
    segments = [r for r in all_segments if r['document_id'] in reserved]
    mapping_headers, all_mapping = read(root / preparation['source_paths']['mapping'])
    mapping = [r for r in all_mapping if r['document_id'] in reserved]
    annotation.validate_context(CONTEXT_FIELDS, units)
    if {r['document_id'] for r in units} != set(reserved):
        raise ValueError('Một tài liệu holdout chưa có unit nguồn để rà soát.')
    validate_mapping(units, mapping, segments)
    if {r['segment_id'] for r in mapping} != {r['segment_id'] for r in segments} or len(mapping) != len(segments):
        raise ValueError('Mapping không phủ đủ segment holdout đúng một lần.')
    if any(r.get(k, '').strip() for r in units for k in ['task_present', 'commune_relevance', 'label_status']):
        raise ValueError('Unit holdout đã có nhãn từ trước; kiểm tra riêng trước khi chuẩn bị.')
    form = [{k: r[k] if k in CONTEXT_FIELDS else '' for k in FORM_FIELDS} for r in units]
    context = [{k: r[k] for k in CONTEXT_FIELDS} for r in units]
    qc_fields = ['annotation_unit_id', 'document_id', 'source_locations', 'member_segment_ids',
                 'flags', 'review_status', 'reviewer_id', 'notes']
    qc = [dict(**{k: r[k] for k in qc_fields[:5]}, review_status='needs_review', reviewer_id='', notes='')
          for r in units if r.get('proposal_status') == 'needs_segmentation_review']
    counts = Counter(r['document_id'] for r in units)
    qc_counts = Counter(r['document_id'] for r in qc)
    doc_fields = ['document_id', 'family_id', 'proposed_group_id', 'split', 'filename', 'file_sha256',
                  'unit_count', 'segmentation_review_count', 'all_source_pages_checked',
                  'all_units_reviewed', 'reviewer_id', 'review_status', 'notes']
    doc_review = [dict(document_id=r['document_id'], family_id=r['family_id'],
        proposed_group_id=group_by_doc[r['document_id']], split='holdout', filename=r['filename'],
        file_sha256=r['file_sha256'], unit_count=counts[r['document_id']],
        segmentation_review_count=qc_counts[r['document_id']], all_source_pages_checked='',
        all_units_reviewed='', reviewer_id='', review_status='needs_review', notes='') for r in approved]
    split_fields = ['document_id', 'family_id', 'split_group_id', 'split']
    holdout_split = [dict(document_id=r['document_id'], family_id=r['family_id'],
        split_group_id=group_by_doc[r['document_id']], split='holdout') for r in approved]
    specs = {
        'holdout_annotatorA.csv': (FORM_FIELDS, form), 'holdout_annotatorB.csv': (FORM_FIELDS, form),
        'holdout_context_units.csv': (CONTEXT_FIELDS, context), 'holdout_unit_mapping.csv': (mapping_headers, mapping),
        'holdout_split.csv': (split_fields, holdout_split),
        'holdout_segmentation_review.csv': (qc_fields, qc), 'holdout_document_review.csv': (doc_fields, doc_review),
    }
    summary = dict(documents=len(reserved), groups=len(reserved_groups), units=len(units),
        segments=len(segments), mapping_rows=len(mapping), segmentation_review_units=len(qc),
        reviewed_holdout_pairs=len(holdout_pairs), pending_pairs_outside_holdout=sum(not is_reviewed(r)
            for r in pair_session.rows if r not in holdout_pairs), selection='all_existing_units_in_reserved_documents',
        model_run=False, labels_prefilled=False, holdout_gold_ready=False)
    if any(metadata.sha256(p) != h for p, h in inputs.items()):
        raise ValueError('Nguồn đã đổi trong lúc chuẩn bị; chạy lại kiểm tra.')
    return dict(root=root, batch=batch, inputs=inputs, specs=specs, summary=summary,
        manifest_path=manifest_path, manifest_headers=manifest_headers, manifest_rows=updated_documents,
        global_review_path=global_review_path, review_headers=review_headers, review_rows=updated_review,
        approved_path=approved_path, reservation_path=reservation_path, document_ids=sorted(reserved),
        changed_fields=dict(changed_fields))


def prepare(batch=DEFAULT_BATCH, root=ROOT):
    root, batch = safe_batch(root, batch)
    final = batch / DIRECTORY
    if final.exists():
        raise ValueError('Bộ holdout đã tồn tại; dùng --check, không ghi đè hoặc chọn lại.')
    data = plan(batch, root)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f') + '_' + uuid.uuid4().hex[:6]
    evidence = root / 'evidence/holdout_preparation' / stamp
    staged = batch / ('.' + DIRECTORY + '_' + stamp + '.tmp')
    if staged.resolve().parent != batch or final.resolve().parent != batch:
        raise ValueError('Đường dẫn ghi/đổi tên nằm ngoài lô được phép.')
    locks = []
    written = []
    try:
        for path in sorted([final, data['manifest_path'], data['global_review_path']]):
            locks.append(metadata.acquire_lock(path))
        if final.exists() or any(metadata.sha256(p) != h for p, h in data['inputs'].items()):
            raise ValueError('Nguồn hoặc đầu ra đã đổi; không ghi đè.')
        evidence.mkdir(parents=True, exist_ok=False)
        staged.mkdir(exist_ok=False)
        backups = {}
        for name, path in [('manifest_before.csv', data['manifest_path']),
                           ('metadata_review_before.csv', data['global_review_path']),
                           ('holdout_metadata_approved.csv', data['approved_path']),
                           ('reservation.json', data['reservation_path'])]:
            target = evidence / name
            shutil.copy2(path, target)
            if metadata.sha256(target) != data['inputs'][path]:
                raise ValueError('Backup không khớp nguồn trước khi đồng bộ.')
            backups[path] = target
        shutil.copy2(batch / 'near_duplicate_decisions.csv', evidence / 'near_duplicate_decisions.csv')
        shutil.copy2(Path(__file__), evidence / 'prepare_holdout_labels.py')
        for name, (headers, rows) in data['specs'].items():
            metadata.write_csv_atomic(staged / name, headers, rows)
        metadata.write_csv_atomic(evidence / 'manifest_after.csv', data['manifest_headers'], data['manifest_rows'])
        metadata.write_csv_atomic(evidence / 'metadata_review_after.csv', data['review_headers'], data['review_rows'])
        receipt = dict(status='applied', applied_at_utc=datetime.now(timezone.utc).isoformat(),
            document_ids=data['document_ids'], changed_fields=data['changed_fields'],
            before_manifest_copy=str((evidence / 'manifest_before.csv').relative_to(root)),
            before_manifest_sha256=data['inputs'][data['manifest_path']],
            after_manifest_copy=str((evidence / 'manifest_after.csv').relative_to(root)),
            after_manifest_sha256=metadata.sha256(evidence / 'manifest_after.csv'),
            before_global_review_sha256=data['inputs'][data['global_review_path']],
            after_global_review_sha256=metadata.sha256(evidence / 'metadata_review_after.csv'),
            approved_metadata_copy=str((evidence / 'holdout_metadata_approved.csv').relative_to(root)),
            approved_metadata_sha256=data['inputs'][data['approved_path']],
            reservation_sha256=data['inputs'][data['reservation_path']],
            metadata_only=True, old_gold_split_and_training_modified=False)
        json_write(staged / 'metadata_sync_manifest.json', receipt)
        initial_hashes = {p.name: metadata.sha256(p) for p in staged.iterdir() if p.is_file()}
        immutable = ['holdout_context_units.csv', 'holdout_unit_mapping.csv', 'holdout_split.csv', 'metadata_sync_manifest.json']
        prep = dict(**data['summary'], created_at_utc=datetime.now(timezone.utc).isoformat(),
            research_status='HELDOUT_DOCUMENTS_LOCKED_LABELS_AND_SEGMENTATION_PENDING_NOT_GOLD',
            source_hashes={str(p.relative_to(root)): h for p, h in data['inputs'].items()},
            initial_output_hashes=initial_hashes,
            immutable_output_hashes={n: initial_hashes[n] for n in immutable},
            mutable_outputs=['holdout_annotatorA.csv', 'holdout_annotatorB.csv',
                             'holdout_segmentation_review.csv', 'holdout_document_review.csv'],
            evidence=str(evidence.relative_to(root)), code_sha256=metadata.sha256(Path(__file__)))
        json_write(staged / 'preparation_manifest.json', prep)
        for path in staged.iterdir():
            shutil.copy2(path, evidence / path.name)
        if metadata.sha256(staged / 'holdout_annotatorA.csv') != metadata.sha256(staged / 'holdout_annotatorB.csv'):
            raise ValueError('Hai biểu A/B không cùng tập nhãn trống.')
        audit = evidence / 'metadata_sync_audit.jsonl'
        metadata.append_audit(audit, dict(phase='before_write', document_ids=data['document_ids'],
            before_manifest_sha256=receipt['before_manifest_sha256'], after_manifest_sha256=receipt['after_manifest_sha256']))
        if any(metadata.sha256(p) != h for p, h in data['inputs'].items()):
            raise ValueError('Nguồn đã đổi trước khi ghi; chưa áp dụng metadata.')
        for path, headers, rows in [(data['manifest_path'], data['manifest_headers'], data['manifest_rows']),
                                    (data['global_review_path'], data['review_headers'], data['review_rows'])]:
            metadata.write_csv_atomic(path, headers, rows)
            written.append(path)
        if (metadata.sha256(data['manifest_path']) != receipt['after_manifest_sha256']
                or metadata.sha256(data['global_review_path']) != receipt['after_global_review_sha256']):
            raise ValueError('Đầu ra metadata khác bản đã chuẩn bị.')
        for path, digest in data['inputs'].items():
            if path not in written and metadata.sha256(path) != digest:
                raise ValueError('Nguồn khác đã đổi trong lúc áp dụng; khôi phục metadata.')
        os.replace(staged, final)
        metadata.append_audit(audit, dict(phase='committed', output=str(final.relative_to(root)),
            after_manifest_sha256=receipt['after_manifest_sha256'], after_global_review_sha256=receipt['after_global_review_sha256']))
    except Exception:
        # Bản sao trước thay đổi được giữ lại; chỉ khôi phục những file vừa ghi.
        if not final.exists():
            for path in reversed(written):
                restore = path.with_name('.' + path.name + '.' + stamp + '.restore')
                shutil.copy2(backups[path], restore)
                os.replace(restore, path)
        raise
    finally:
        for lock in reversed(locks):
            metadata.release_lock(lock)
    return check(batch, root)


def check(batch=DEFAULT_BATCH, root=ROOT):
    root, batch = safe_batch(root, batch)
    output = batch / DIRECTORY
    prep = json_read(output / 'preparation_manifest.json')
    receipt = json_read(output / 'metadata_sync_manifest.json')
    if not metadata.verified_reserved_metadata_update(root, receipt['before_manifest_sha256']):
        raise ValueError('Metadata hiện hành không khớp chuyển tiếp holdout đã duyệt.')
    evidence = (root / prep['evidence']).resolve()
    if not evidence.is_relative_to(root / 'evidence/holdout_preparation'):
        raise ValueError('Đường dẫn evidence ngoài thư mục cho phép.')
    for name, digest in prep['immutable_output_hashes'].items():
        if Path(name).name != name or metadata.sha256(output / name) != digest or metadata.sha256(evidence / name) != digest:
            raise ValueError('Nguồn/partition holdout đã bị thay đổi.')
    _, context = metadata.read_csv_rows(output / 'holdout_context_units.csv', required=True)
    by_unit = {r['annotation_unit_id']: r for r in context}
    progress = {}
    for letter in ['A', 'B']:
        path = output / ('holdout_annotator' + letter + '.csv')
        headers, rows = metadata.read_csv_rows(path, required=True)
        annotation.validate_form(path, headers, rows)
        if {r['annotation_unit_id'] for r in rows} != set(by_unit) or any(
                any(r[k] != by_unit[r['annotation_unit_id']][k] for k in CONTEXT_FIELDS) for r in rows):
            raise ValueError('Biểu A/B đã đổi unit/text/mapping nguồn.')
        progress[letter] = sum(annotation.is_complete(r) for r in rows)
    return dict(status='passed', output=str(output.relative_to(root)), documents=prep['documents'],
        groups=prep['groups'], units=prep['units'], mapping_rows=prep['mapping_rows'],
        segmentation_review_units=prep['segmentation_review_units'], metadata_applied=prep['documents'],
        annotation_progress=progress, labels_gold_ready=False, model_run=False)


def main():
    for stream in [sys.stdout, sys.stderr]:
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch', type=Path, default=DEFAULT_BATCH)
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--prepare', action='store_true', help='Có backup; đồng bộ 24 metadata và tạo bộ A/B mới.')
    action.add_argument('--check', action='store_true', help='Kiểm tra bộ đã chuẩn bị; không ghi file.')
    args = parser.parse_args()
    if args.prepare:
        result = prepare(args.batch)
    elif args.check:
        result = check(args.batch)
    else:
        result = check(args.batch) if (args.batch / DIRECTORY).exists() else plan(args.batch)['summary']
    print(json.dumps(result, ensure_ascii=True, indent=2))


if __name__ == '__main__':
    main()
