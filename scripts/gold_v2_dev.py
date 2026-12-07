"""Khóa gold v2 từ quyết định DEV đã xác nhận và đánh giá lại nguyên baseline.

Không sửa gold v1, split, luật hoặc các run đã tồn tại. Chỉ đánh giá DEV.
"""
import argparse
import json
import shutil
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import adjudicate_pilot as io
import review_dev_units as review
import unit_detection as baseline
import workflow

ROOT = Path(__file__).resolve().parents[1]
V2 = ROOT/'data/annotations/gold_batch_01_units_approved_v2.csv'
V2_LOCK = V2.with_suffix('.manifest.json')
BASE_RUN = ROOT/'results/unit_detection/rules_dev_20261202_015020_026092'


def build_v2(gold, decisions, splits, approved_by, approved_at):
    """Áp dụng nhãn của người duyệt; tuyệt đối không lấy prediction làm nhãn."""
    if not approved_by.strip():
        raise ValueError('Cần thông tin người xác nhận bản v2.')
    io.validate_unique(gold, review.KEY, 'gold v1')
    io.validate_unique(decisions, review.KEY, 'quyết định review')
    io.validate_unique(splits, 'document_id', 'split')
    by_id = {r[review.KEY]: r for r in gold}
    by_split = {r['document_id']: r['split'] for r in splits}
    decisions_by_id = {r[review.KEY]: r for r in decisions}
    for d in decisions:
        g = by_id.get(d[review.KEY])
        if not g or g['document_id'] != d['document_id'] or by_split.get(d['document_id']) != 'dev':
            raise ValueError('Review chứa unit ngoài gold/dev hoặc sai document_id.')
        if (d['old_task_present'], d['old_commune_relevance']) != (g['task_present'], g['commune_relevance']):
            raise ValueError('Nhãn cũ trong review không khớp gold v1.')
        if d['decision'] not in {'keep', 'change'}:
            raise ValueError('Còn unit chưa chốt hoặc cần ghép/kiểm tra nguồn.')
        checked = dict(d)
        review.decide(checked, d['decision'], (d['new_task_present'], d['new_commune_relevance']),
                      d['reviewer_id'], d['rationale'])
        if not d['updated_utc'] or any(checked[k] != d[k] for k in ('new_task_present', 'new_commune_relevance')):
            raise ValueError('Quyết định review không hợp lệ.')
    rows, changes = [], []
    for source in gold:
        if source['label_status'] != 'approved' or (source['task_present'], source['commune_relevance']) not in review.VALID:
            raise ValueError('Gold v1 chưa hợp lệ.')
        r = dict(source)
        d = decisions_by_id.get(source[review.KEY])
        r.update(gold_version='v2', base_label_origin=source['label_origin'],
                 revision_approved_by=approved_by, revision_approved_at_utc=approved_at,
                 dev_review_decision=d['decision'] if d else '',
                 dev_reviewer_id=d['reviewer_id'] if d else '')
        if d and d['decision'] == 'change':
            r['task_present'], r['commune_relevance'] = d['new_task_present'], d['new_commune_relevance']
            r['label_origin'] = 'human_dev_label_review'
            changes.append(dict(annotation_unit_id=r[review.KEY], document_id=r['document_id'],
                old_task_present=source['task_present'], old_commune_relevance=source['commune_relevance'],
                new_task_present=r['task_present'], new_commune_relevance=r['commune_relevance'],
                reviewer_id=d['reviewer_id'], reviewed_at_utc=d['updated_utc']))
        rows.append(r)
    return rows, changes


def check_v1_sources():
    locked = json.loads(baseline.LOCK.read_text(encoding='utf-8'))
    if io.sha256(baseline.SPLIT) != locked['split_sha256']:
        raise ValueError('Split gốc đã thay đổi.')
    for k, p in locked['source_paths'].items():
        if io.sha256(ROOT/p) != locked['source_hashes'][k]:
            raise ValueError(f'Nguồn/mã baseline v1 thay đổi: {k}')
    return locked


def freeze(approved_by):
    check_v1_sources()
    if V2.exists() or V2_LOCK.exists():
        raise ValueError('Gold v2 hoặc manifest đã tồn tại; không ghi đè.')
    lock = io.acquire_lock(review.OUTPUT)
    try:
        data, decisions, _ = review.load()
        if not review.OUTPUT.is_file():
            raise ValueError('Chưa có quyết định review được lưu.')
        paths = {k: ROOT/p for k, p in review.SOURCES.items()}
        paths.update(review=review.OUTPUT, review_manifest=review.OUTPUT.with_suffix('.manifest.json'),
                     split_manifest=baseline.LOCK, runner=Path(__file__).resolve())
        hashes = {k: io.sha256(p) for k, p in paths.items()}
        now = datetime.now(timezone.utc)
        rows, changes = build_v2(data['gold'], decisions, data['split'], approved_by, now.isoformat())
        snapshot = ROOT/'evidence/batch_freezes'/now.strftime('gold_batch_01_v2_%Y%m%d_%H%M%S_%f')
        snapshot.mkdir(parents=True)
        for k, p in paths.items():
            dest = snapshot/p.relative_to(ROOT)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, dest)
            if io.sha256(dest) != hashes[k] or io.sha256(p) != hashes[k]:
                raise ValueError('Nguồn hoặc bản sao thay đổi trong khi khóa v2.')
        io.write_csv_atomic(V2, list(rows[0]), rows)
        shutil.copy2(V2, snapshot/V2.name)
        change_path = snapshot/'label_changes.csv'
        headers = ['annotation_unit_id', 'document_id', 'old_task_present', 'old_commune_relevance',
                   'new_task_present', 'new_commune_relevance', 'reviewer_id', 'reviewed_at_utc']
        io.write_csv_atomic(change_path, headers, changes)
        payload = dict(gold_version='v2', unit_count=len(rows), reviewed_units=len(decisions),
            changed_units=len(changes), approved_by=approved_by, approved_at_utc=now.isoformat(),
            approved_sha256=io.sha256(V2), source_hashes=hashes,
            source_paths={k: str(p.relative_to(ROOT)) for k, p in paths.items()},
            snapshot=str(snapshot.relative_to(ROOT)), split_sha256=io.sha256(baseline.SPLIT),
            label_counts=dict(Counter(r['task_present']+'/'+r['commune_relevance'] for r in rows)),
            approval_basis='User confirmed saved DEV decisions for gold v2 in conversation.',
            scope='DEV label correction; no rule changes; no test evaluation')
        io.write_json_atomic(V2_LOCK, payload)
        io.write_json_atomic(snapshot/'freeze_manifest.json', payload)
        print(f'Đã tạo v2: {len(rows)} unit; thay {len(changes)} nhãn. Snapshot: {snapshot}')
    finally:
        io.release_lock(lock)


def evaluate_predictions(gold, previous, predictor):
    """Chạy lại prediction, đối chiếu bất biến; chỉ thay gold trong đánh giá."""
    io.validate_unique(previous, review.KEY, 'prediction v1')
    by_prev = {r[review.KEY]: r for r in previous}
    if set(by_prev) != {r[review.KEY] for r in gold}:
        raise ValueError('Tập unit dev v1/v2 khác nhau.')
    result = []
    for g in gold:
        task, commune = predictor(g['unit_text'])
        p = by_prev[g[review.KEY]]
        if g['document_id'] != p['document_id'] or (task, commune) != (p['pred_task_present'], p['pred_commune_relevance']):
            raise ValueError('Prediction thay đổi; không còn là phép đo riêng ảnh hưởng sửa nhãn.')
        result.append(dict(annotation_unit_id=g[review.KEY], document_id=g['document_id'],
            gold_task_present=g['task_present'], gold_commune_relevance=g['commune_relevance'],
            pred_task_present=task, pred_commune_relevance=commune))
    return result


def run_dev():
    locked = check_v1_sources()
    v2_lock = json.loads(V2_LOCK.read_text(encoding='utf-8'))
    if io.sha256(V2) != v2_lock['approved_sha256'] or io.sha256(baseline.SPLIT) != v2_lock['split_sha256']:
        raise ValueError('Gold v2 hoặc split không còn khớp hash.')
    for k, p in v2_lock['source_paths'].items():
        if io.sha256(ROOT/p) != v2_lock['source_hashes'][k]:
            raise ValueError(f'Nguồn v2 thay đổi: {k}')
    old_manifest = json.loads((BASE_RUN/'run_manifest.json').read_text(encoding='utf-8'))
    for name, h in old_manifest['output_hashes'].items():
        if io.sha256(BASE_RUN/name) != h:
            raise ValueError('Đầu ra baseline v1 đã thay đổi.')
    splits = {r['document_id']: r['split'] for r in baseline.read(baseline.SPLIT)}
    gold = [r for r in baseline.read(V2) if splits[r['document_id']] == 'dev']
    def predictor(text):
        text = workflow.normalized(text)
        return str(int(bool(workflow.TASK_RX.search(text)))), str(int(bool(workflow.COMMUNE_RX.search(text))))
    predictions = evaluate_predictions(gold, baseline.read(BASE_RUN/'predictions.csv'), predictor)
    metrics = []
    for task, field, subset in [
        ('E1_unit_task_detection', 'task_present', predictions),
        ('E2_commune_oracle_gold_task', 'commune_relevance',
         [r for r in predictions if r['gold_task_present'] == '1']),
    ]:
        values = baseline.metric([r['gold_'+field] for r in subset], [r['pred_'+field] for r in subset])
        metrics.append(dict(task=task, split='dev', **values))
    output = ROOT/'results/unit_detection'/datetime.now(timezone.utc).strftime('rules_gold_v2_dev_%Y%m%d_%H%M%S_%f')
    output.mkdir(parents=True)
    io.write_csv_atomic(output/'predictions.csv', list(predictions[0]), predictions)
    io.write_csv_atomic(output/'metrics.csv', list(metrics[0]), metrics)
    errors = [r for r in predictions if r['gold_task_present'] != r['pred_task_present'] or
              (r['gold_task_present'] == '1' and r['gold_commune_relevance'] != r['pred_commune_relevance'])]
    io.write_csv_atomic(output/'errors.csv', list(predictions[0]), errors)
    old_metrics = {r['task']: r for r in baseline.read(BASE_RUN/'metrics.csv')}
    comparison = [dict(task=r['task'], v1_n=old_metrics[r['task']]['n'], v2_n=r['n'],
        v1_f1=old_metrics[r['task']]['f1'], v2_f1=r['f1'],
        note='Same predictions and split; gold labels changed; not model improvement') for r in metrics]
    io.write_csv_atomic(output/'comparison.csv', list(comparison[0]), comparison)
    io.write_json_atomic(output/'run_manifest.json', dict(
        gold_version='v2', gold_sha256=io.sha256(V2), gold_manifest_sha256=io.sha256(V2_LOCK),
        split_sha256=io.sha256(baseline.SPLIT), split_manifest_sha256=io.sha256(baseline.LOCK),
        rules_sha256=locked['source_hashes']['rules'], runner_sha256=io.sha256(Path(__file__)),
        base_run=str(BASE_RUN.relative_to(ROOT)), base_run_manifest_sha256=io.sha256(BASE_RUN/'run_manifest.json'),
        prediction_invariance_verified=True, training='none', scope='DEV only; E2 oracle',
        output_hashes={p.name: io.sha256(p) for p in output.glob('*.csv')}))
    print(json.dumps(metrics, ensure_ascii=False, indent=2))
    print(f'Run v2: {output}')


if __name__ == '__main__':
    workflow.configure_utf8_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['freeze', 'run-dev'])
    parser.add_argument('--approved-by', default='')
    args = parser.parse_args()
    if args.command == 'freeze':
        freeze(args.approved_by)
    else:
        run_dev()
