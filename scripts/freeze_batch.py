"""Khóa gold annotation-unit batch 01 theo xác nhận người dùng, không ghi đè."""
import argparse
import json
import shutil
from collections import Counter
from datetime import datetime, timezone

import adjudicate_batch as batch
import adjudicate_pilot as storage


def approve(a, b, context, decisions, approved_by, timestamp):
    if not approved_by.strip():
        raise ValueError('Cần danh tính xác nhận phê duyệt.')
    queue, _ = batch.compare(a, b, context)
    storage.validate_unique(decisions, batch.KEY, 'đối soát')
    by_decision = {r[batch.KEY]: r for r in decisions}
    if set(by_decision) != {r[batch.KEY] for r in queue}:
        raise ValueError('Đối soát không phủ đúng hàng đợi bất đồng/ghi chú.')
    by_b = {r[batch.KEY]: r for r in b}
    output = []
    for source in a:
        row = {f: source[f] for f in batch.IDENTITY}
        decision = by_decision.get(source[batch.KEY])
        other = by_b[source[batch.KEY]]
        if decision:
            expected = [source['task_present'], source['commune_relevance'],
                        other['task_present'], other['commune_relevance']]
            recorded = [decision[f] for f in ['label_a_task', 'label_a_commune',
                                             'label_b_task', 'label_b_commune']]
            if decision['document_id'] != source['document_id'] or expected != recorded:
                raise ValueError('Identity/nhãn nguồn đối soát đã thay đổi.')
            if not decision['updated_utc'].strip():
                raise ValueError('Thiếu thời gian chốt quyết định.')
            batch.resolve(dict(decision), decision['resolved_task_present'],
                          decision['resolved_commune_relevance'],
                          decision['adjudicator_id'], decision['rationale'])
            task, commune = decision['resolved_task_present'], decision['resolved_commune_relevance']
            origin, reviewer = 'human_adjudication', decision['adjudicator_id']
        else:
            task, commune = source['task_present'], source['commune_relevance']
            origin, reviewer = 'independent_AB_agreement', ''
        row.update(task_present=task, commune_relevance=commune,
                   label_origin=origin, annotator_a_id=source['annotator_id'],
                   annotator_b_id=other['annotator_id'], adjudicator_id=reviewer,
                   label_status='approved', research_status='HUMAN_CONFIRMED_BATCH_GOLD',
                   approval_id='gold_batch_01', approved_by=approved_by,
                   approved_at_utc=timestamp)
        output.append(row)
    return output


def main():
    storage.sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--approved-by', required=True)
    args = parser.parse_args()
    root = storage.ROOT
    relative = {
        'a': 'data/annotations/gold_batch_01_annotatorA.csv',
        'b': 'data/annotations/gold_batch_01_annotatorB.csv',
        'context': 'data/annotations/annotation_unit_proposals.csv',
        'decisions': 'data/annotations/gold_batch_01_adjudication.csv',
        'adjudication_manifest': 'data/annotations/gold_batch_01_adjudication.manifest.json',
        'qc': 'results/metrics/gold_batch_01_annotation_qc.csv',
        'mapping': 'data/annotations/annotation_unit_mapping_proposals.csv',
        'documents': 'data/processed/documents_manifest.csv',
        'guide': 'docs/ANNOTATION_GUIDE.md',
    }
    paths = {k: root / p for k, p in relative.items()}
    output = root / 'data/annotations/gold_batch_01_units_approved.csv'
    if output.exists():
        raise ValueError('Bản approved đã tồn tại; không ghi đè.')
    hashes = {k: storage.sha256(p) for k, p in paths.items()}
    locked = json.loads(paths['adjudication_manifest'].read_text(encoding='utf-8'))
    if locked['source_hashes'] != {k: hashes[k] for k in ('a', 'b', 'context')}:
        raise ValueError('Nguồn A/B/context không còn khớp manifest đối soát.')
    read = lambda k: storage.read_csv_rows(paths[k])[1]
    now = datetime.now(timezone.utc)
    rows = approve(read('a'), read('b'), read('context'), read('decisions'),
                   args.approved_by, now.isoformat())
    snapshot = root / 'evidence/batch_freezes' / now.strftime('gold_batch_01_%Y%m%d_%H%M%S_%f')
    snapshot.mkdir(parents=True)
    for key, path in paths.items():
        dest = snapshot / relative[key]
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dest)
        if storage.sha256(dest) != hashes[key] or storage.sha256(path) != hashes[key]:
            raise ValueError('Hash nguồn/backup thay đổi; dừng khóa gold.')
    storage.write_csv_atomic(output, list(rows[0]), rows)
    shutil.copy2(output, snapshot / output.name)
    storage.write_json_atomic(snapshot / 'freeze_manifest.json', {
        'approval_id': 'gold_batch_01', 'approved_by': args.approved_by,
        'approved_at_utc': now.isoformat(), 'unit_count': len(rows),
        'document_count': len({r['document_id'] for r in rows}),
        'label_counts': dict(Counter(r['task_present']+'/'+r['commune_relevance'] for r in rows)),
        'source_files': relative, 'source_hashes': hashes,
        'approved_sha256': storage.sha256(output),
        'approval_basis': 'User explicitly confirmed reviewed draft in conversation on 2026-12-02.',
    })
    print(f'Đã khóa {len(rows)} unit approved; snapshot: {snapshot}')


if __name__ == '__main__':
    main()
