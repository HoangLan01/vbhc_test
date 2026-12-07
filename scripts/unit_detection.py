"""Chia tập theo nhóm tài liệu và chạy baseline luật E1/E2 trên unit gold.

Chỉ chạy DEV trong công cụ này. Giữ TEST cho giai đoạn khóa phương pháp.
"""
import argparse
import json
import math
import random
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import adjudicate_pilot as io
import workflow


ROOT = Path(__file__).resolve().parents[1]
SOURCES = {
    'gold': 'data/annotations/gold_batch_01_units_approved.csv',
    'documents': 'data/processed/documents_manifest.csv',
    'pilot': 'data/annotations/pilot_units_approved.csv',
    'family_candidates': 'results/quality/family_candidate_pairs.csv',
    'mapping': 'data/annotations/annotation_unit_mapping_proposals.csv',
    'rules': 'scripts/workflow.py',
    'runner': 'scripts/unit_detection.py',
}
SPLIT = ROOT / 'data/splits/batch_01_unit_split.csv'
LOCK = ROOT / 'data/splits/batch_01_unit_split.manifest.json'


def read(path):
    return io.read_csv_rows(path)[1]


def make_split(documents, gold, pilot, pairs, seed=42):
    """Chia không nhìn nhãn; giữ transitive family/hash/gợi ý trùng cùng tập."""
    io.validate_unique(documents, 'document_id', 'manifest')
    io.validate_unique(gold, 'annotation_unit_id', 'gold')
    by_doc = {r['document_id']: r for r in documents}
    selected = {r['document_id'] for r in gold}
    if not selected or not selected.issubset(by_doc):
        raise ValueError('Gold rỗng hoặc có tài liệu ngoài manifest.')
    for r in gold:
        if r['label_status'] != 'approved' or (r['task_present'], r['commune_relevance']) not in {
            ('0', '0'), ('1', '0'), ('1', '1')
        }:
            raise ValueError('Gold chưa approved hoặc nhãn không hợp lệ.')
    for doc_id in selected:
        if not by_doc[doc_id].get('family_id', '').strip():
            raise ValueError('Tài liệu được chọn còn thiếu family_id.')
    parent = {k: k for k in by_doc}

    def find(k):
        while k != parent[k]:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    def union(a, b):
        if a not in parent or b not in parent:
            raise ValueError('Cặp family chứa tài liệu ngoài manifest.')
        x, y = sorted([find(a), find(b)])
        parent[y] = x

    for field in ('family_id', 'file_sha256'):
        first = {}
        for r in documents:
            value = r.get(field, '').strip()
            if value:
                if value in first:
                    union(first[value], r['document_id'])
                first[value] = r['document_id']
    for r in pairs:
        union(r['document_id_a'], r['document_id_b'])
    pilot_docs = {r['document_id'] for r in pilot}
    if not pilot_docs.issubset(by_doc):
        raise ValueError('Tài liệu pilot không có trong manifest.')
    pilot_groups = {find(k) for k in pilot_docs}
    groups = sorted({find(k) for k in selected})
    available = [g for g in groups if g not in pilot_groups]
    if len(available) < 3:
        raise ValueError('Không đủ nhóm độc lập ngoài pilot để chia train/dev/test.')
    random.Random(seed).shuffle(available)
    count = max(1, math.ceil(len(groups) * .15))
    count = min(count, (len(available)-1)//2)
    dev, test = set(available[:count]), set(available[count:2*count])
    rows = []
    for k in sorted(selected):
        group = find(k)
        split = 'dev' if group in dev else 'test' if group in test else 'train'
        rows.append(dict(document_id=k, family_id=by_doc[k]['family_id'],
                         split_group_id=group, split=split,
                         pilot_exposed_group='1' if group in pilot_groups else '0'))
    return rows


def metric(gold, pred):
    tp = sum(g == '1' and p == '1' for g, p in zip(gold, pred))
    fp = sum(g == '0' and p == '1' for g, p in zip(gold, pred))
    fn = sum(g == '1' and p == '0' for g, p in zip(gold, pred))
    tn = sum(g == '0' and p == '0' for g, p in zip(gold, pred))
    return dict(n=len(gold), tp=tp, fp=fp, fn=fn, tn=tn,
                precision=tp/(tp+fp) if tp+fp else 0,
                recall=tp/(tp+fn) if tp+fn else 0,
                f1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0,
                positive_support=tp+fn, zero_division_policy='0')


def prepare(seed):
    if SPLIT.exists() or LOCK.exists():
        raise ValueError('Split/manifest đã có; không ghi đè hoặc chọn lại seed.')
    hashes = {k: io.sha256(ROOT / p) for k, p in SOURCES.items()}
    gold = read(ROOT / SOURCES['gold'])
    freezes = list((ROOT/'evidence/batch_freezes').glob('*/freeze_manifest.json'))
    if not any(json.loads(p.read_text(encoding='utf-8')).get('approved_sha256') == hashes['gold'] for p in freezes):
        raise ValueError('Gold không khớp snapshot approved.')
    documents = read(ROOT / SOURCES['documents'])
    selected = {r['document_id'] for r in gold}
    for r in documents:
        if r['document_id'] in selected:
            source = (ROOT/r['filename']).resolve()
            if not source.is_relative_to(ROOT) or not source.is_file() or io.sha256(source) != r['file_sha256']:
                raise ValueError('Tài liệu gold thiếu nguồn hoặc sai SHA-256.')
    rows = make_split(documents, gold, read(ROOT/SOURCES['pilot']),
                      read(ROOT/SOURCES['family_candidates']), seed)
    mapping = {r['segment_id']: r for r in read(ROOT/SOURCES['mapping'])}
    for r in gold:
        for member in r['member_segment_ids'].split(';'):
            mapped = mapping.get(member)
            if not mapped or any(mapped[f] != r[f] for f in ('document_id', 'annotation_unit_id')):
                raise ValueError('Mapping gold về segment không hợp lệ.')
    io.write_csv_atomic(SPLIT, list(rows[0]), rows)
    io.write_json_atomic(LOCK, dict(created_utc=datetime.now(timezone.utc).isoformat(),
        seed=seed, source_paths=SOURCES, source_hashes=hashes,
        split_sha256=io.sha256(SPLIT), test_evaluated=False,
        grouping_policy='family + exact hash + conservative candidate pairs; pilot groups train only',
        evaluation_scope='sampled annotation units; E2 oracle gold task; no end-to-end claims'))
    print(f'Đã khóa split cho {len(rows)} văn bản.')


def run_dev():
    locked = json.loads(LOCK.read_text(encoding='utf-8'))
    if io.sha256(SPLIT) != locked['split_sha256']:
        raise ValueError('Split đã thay đổi.')
    for key, path in locked['source_paths'].items():
        if io.sha256(ROOT/path) != locked['source_hashes'][key]:
            raise ValueError(f'Nguồn/mã đã thay đổi: {key}; cần một run phiên bản riêng.')
    splits = {r['document_id']: r['split'] for r in read(SPLIT)}
    chosen = [r for r in read(ROOT/SOURCES['gold']) if splits[r['document_id']] == 'dev']
    if not chosen:
        raise ValueError('DEV rỗng.')
    run = ROOT/'results/unit_detection'/datetime.now(timezone.utc).strftime('rules_dev_%Y%m%d_%H%M%S_%f')
    run.mkdir(parents=True)
    predictions = []
    for r in chosen:
        text = workflow.normalized(r['unit_text'])
        predictions.append(dict(annotation_unit_id=r['annotation_unit_id'], document_id=r['document_id'],
            gold_task_present=r['task_present'], gold_commune_relevance=r['commune_relevance'],
            pred_task_present=str(int(bool(workflow.TASK_RX.search(text)))),
            pred_commune_relevance=str(int(bool(workflow.COMMUNE_RX.search(text))))))
    metrics = []
    for task, field, subset in [
        ('E1_unit_task_detection', 'task_present', predictions),
        ('E2_commune_oracle_gold_task', 'commune_relevance',
         [r for r in predictions if r['gold_task_present'] == '1']),
    ]:
        values = metric([r['gold_'+field] for r in subset], [r['pred_'+field] for r in subset])
        metrics.append(dict(task=task, split='dev', **values))
    io.write_csv_atomic(run/'predictions.csv', list(predictions[0]), predictions)
    io.write_csv_atomic(run/'metrics.csv', list(metrics[0]), metrics)
    errors = [r for r in predictions if r['gold_task_present'] != r['pred_task_present'] or
              (r['gold_task_present'] == '1' and r['gold_commune_relevance'] != r['pred_commune_relevance'])]
    io.write_csv_atomic(run/'errors.csv', list(predictions[0]), errors)
    io.write_json_atomic(run/'run_manifest.json', dict(
        split_manifest_sha256=io.sha256(LOCK), source_hashes=locked['source_hashes'],
        method='existing workflow TASK_RX/COMMUNE_RX on current unit text only',
        training='none', scope='DEV only; E2 oracle; sampled units',
        output_hashes={p.name: io.sha256(p) for p in run.glob('*.csv')}))
    print(json.dumps(metrics, ensure_ascii=False, indent=2))
    print(f'Run: {run}')


if __name__ == '__main__':
    workflow.configure_utf8_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['prepare', 'run-dev'])
    parser.add_argument('--seed', type=int, default=42)
    args = parser.parse_args()
    if args.command == 'prepare':
        prepare(args.seed)
    else:
        run_dev()
