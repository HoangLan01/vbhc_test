"""Cross-validation theo nhóm tài liệu cho E1/E2 trên TRAIN+DEV; không đọc TEST/holdout.

Mục tiêu: thay việc chọn epoch/ngưỡng trên 36 unit DEV bằng dự đoán out-of-fold
(OOF) trên toàn bộ 323 unit phát triển, chia fold theo `split_group_id` để
không rò rỉ tài liệu gần trùng giữa phần học và phần đo.

Các lệnh:
  check  : kiểm tra dữ liệu, in phân bố fold; không nạp model.
  cv     : chạy lưới cấu hình x fold x epoch, lưu xác suất OOF và selection.json.
  final  : huấn luyện trên toàn bộ TRAIN+DEV với cấu hình đã chọn từ một run cv.

Tiêu chí chọn được cố định trước khi chạy (không đổi sau khi xem kết quả):
  - Ngưỡng E1 (p_task) chọn trên OOF để tối đa F1 E1.
  - Ngưỡng E2 (p_commune|task) chọn trên OOF các unit gold có nhiệm vụ để tối đa
    macro-F1 hai lớp (cấp xã / ngoài cấp xã), tránh dự đoán toàn bộ là cấp xã.
  - Điểm chọn = trung bình (F1 E1, macro-F1 E2 oracle). Hòa: ít epoch hơn, ít tầng hơn.
Ngưỡng chọn trên chính OOF nên điểm OOF hơi lạc quan; điểm này là phát triển,
không phải kiểm thử độc lập.
"""
import argparse
import csv
import importlib.metadata
import json
import random
import sys
import time
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'apps/govdoc/backend'))
sys.path.insert(0, str(ROOT / 'scripts'))
from ai_runtime import PAIRS, PHOBERT_REVISION, binary_metric, segment_words, sha256
from holdout_guard import assert_development_documents
from train_task_phobert import configure_trainable, load_train_dev

APPROVED_TRAIN = Path('data/annotations/research_refresh/20261207_074912_493f94d5/approved_train_v1')
OUTPUT_ROOT = Path('results/unit_detection_cv')
FINAL_ROOT = Path('results/phobert_detection_cv')
SCOPE = 'TARGET_UNIT_DETECTION_GROUPCV_NOT_E3_E4_E5'
GRID = [
    dict(name='w2', class_weighted=True, train_layers=2),
    dict(name='u2', class_weighted=False, train_layers=2),
    dict(name='w4', class_weighted=True, train_layers=4),
    dict(name='u4', class_weighted=False, train_layers=4),
]
THRESHOLD_GRID = [round(0.05 * i, 2) for i in range(2, 19)]  # 0,10 ... 0,90


def write_new(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)


def utc():
    return datetime.now(timezone.utc).isoformat()


def read_csv(path):
    with Path(path).open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


# ---------------------------------------------------------------- dữ liệu/fold

def load_pool(root=ROOT, approved_train=APPROVED_TRAIN):
    """Gộp TRAIN approved và DEV; gắn nhóm tài liệu cho từng unit."""
    data, hashes = load_train_dev(root=root, approved_train=approved_train)
    split = {r['document_id']: r for r in read_csv(root / 'data/splits/batch_01_unit_split.csv')}
    rows = []
    for partition in ('train', 'dev'):
        for r in data[partition]:
            meta = split[r['document_id']]
            if meta['split'] != partition:
                raise ValueError('Unit nằm sai split.')
            rows.append(dict(r, origin_split=partition, group=meta['split_group_id'] or meta['family_id']))
    if len({r['annotation_unit_id'] for r in rows}) != len(rows):
        raise ValueError('Trùng annotation_unit_id giữa TRAIN và DEV.')
    assert_development_documents([r['document_id'] for r in rows], root)
    return rows, hashes


def assign_folds(rows, k=5, seed=42):
    """Chia nhóm vào fold: cân bằng số unit dương rồi tổng unit; xác định theo seed."""
    groups = {}
    for r in rows:
        g = groups.setdefault(r['group'], dict(units=0, pos=0, neg_scope=0))
        g['units'] += 1
        g['pos'] += r['task_present'] == '1'
        g['neg_scope'] += (r['task_present'], r['commune_relevance']) == ('1', '0')
    total = {key: max(1, sum(g[key] for g in groups.values())) for key in ('units', 'pos', 'neg_scope')}
    order = sorted(groups, key=lambda g: (-groups[g]['units'], -groups[g]['neg_scope'],
                                          random.Random(f'{seed}:{g}').random()))
    load = [dict(units=0, pos=0, neg_scope=0) for _ in range(k)]
    fold_of = {}

    def cost(i, g):
        # Tổng tỷ lệ chuẩn hóa sau khi thêm nhóm: cân bằng đồng thời unit, nhiệm vụ, ngoài cấp xã.
        return sum((load[i][key] + groups[g][key]) / total[key] for key in total)

    for g in order:
        target = min(range(k), key=lambda i: (round(cost(i, g), 9), i))
        fold_of[g] = target
        for key in load[target]:
            load[target][key] += groups[g][key]
    return fold_of, load


# ---------------------------------------------------------------- metric/ngưỡng

def specificity(m):
    return m['tn'] / (m['tn'] + m['fp']) if m['tn'] + m['fp'] else 0


def macro_f1(gold, pred):
    pos = binary_metric(gold, pred)
    neg = binary_metric([1 - g for g in gold], [1 - p for p in pred])
    return (pos['f1'] + neg['f1']) / 2, pos, neg


def score_thresholds(records, task_threshold, commune_threshold):
    """records: dict(gold_task, gold_commune, p_task, p_commune). Trả metric đầy đủ."""
    e1 = binary_metric([int(r['gold_task']) for r in records],
                       [int(r['p_task'] >= task_threshold) for r in records])
    oracle = [r for r in records if r['gold_task'] == 1]
    e2_macro, e2, e2_neg = macro_f1([int(r['gold_commune']) for r in oracle],
                                    [int(r['p_commune'] >= commune_threshold) for r in oracle])
    joint = binary_metric([r['gold_task'] * r['gold_commune'] for r in records],
                          [int(r['p_task'] >= task_threshold and r['p_commune'] >= commune_threshold) for r in records])
    return dict(E1=dict(e1, specificity=specificity(e1)),
                E2_oracle=dict(e2, specificity=specificity(e2), macro_f1=e2_macro,
                               balanced_accuracy=(e2['recall'] + specificity(e2)) / 2),
                joint_relevant_unit=joint)


def choose_thresholds(records):
    """Chọn ngưỡng theo tiêu chí cố định; hòa thì gần 0,5 hơn."""
    def best(objective):
        return max(THRESHOLD_GRID, key=lambda t: (round(objective(t), 12), -abs(t - .5)))
    task = best(lambda t: score_thresholds(records, t, .5)['E1']['f1'])
    commune = best(lambda t: score_thresholds(records, task, t)['E2_oracle']['macro_f1'])
    metrics = score_thresholds(records, task, commune)
    return dict(task=task, commune_conditional=commune), metrics, (metrics['E1']['f1'] + metrics['E2_oracle']['macro_f1']) / 2


def to_record(row, probs):
    p_task = probs[1] + probs[2]
    return dict(annotation_unit_id=row['annotation_unit_id'], document_id=row['document_id'], group=row['group'],
                origin_split=row['origin_split'], gold_task=int(row['task_present']),
                gold_commune=int(row['commune_relevance']), p_task=p_task,
                p_commune=probs[2] / p_task if p_task > 0 else 0.0, probabilities=probs)


# ---------------------------------------------------------------- huấn luyện

class PhoBERTTrainer:
    """Huấn luyện một mô hình 3 lớp (PAIRS), gọi callback sau mỗi epoch."""

    def __init__(self, threads=4, max_length=128, batch_size=2, learning_rate=2e-5, seed=42):
        import torch
        from transformers import AutoTokenizer
        self.torch = torch
        torch.set_num_threads(threads)
        torch.use_deterministic_algorithms(True)
        self.pretrained = ROOT / 'models/pretrained/phobert-base'
        self.tokenizer = AutoTokenizer.from_pretrained(self.pretrained, use_fast=False, local_files_only=True)
        self.max_length, self.batch_size, self.learning_rate, self.seed = max_length, batch_size, learning_rate, seed
        self.cache = {}

    def encode(self, row):
        key = row['annotation_unit_id']
        if key not in self.cache:
            self.cache[key] = self.tokenizer(segment_words(row['unit_text']), truncation=True, max_length=self.max_length)
        return self.cache[key]

    def run(self, train_rows, eval_rows, config, epochs, on_epoch):
        torch = self.torch
        from transformers import AutoModelForSequenceClassification
        random.seed(self.seed)
        torch.manual_seed(self.seed)
        model = AutoModelForSequenceClassification.from_pretrained(self.pretrained, num_labels=3, local_files_only=True)
        configure_trainable(model, config['train_layers'])
        labels_all = [PAIRS.index((r['task_present'], r['commune_relevance'])) for r in train_rows]
        if config['class_weighted']:
            counts = Counter(labels_all)
            weights = torch.tensor([len(train_rows) / (3 * max(1, counts[i])) for i in range(3)])
        else:
            weights = None
        params = [p for p in model.parameters() if p.requires_grad]
        optimizer = torch.optim.AdamW(params, lr=self.learning_rate, weight_decay=.01, foreach=False)
        pad = lambda rows: self.tokenizer.pad([self.encode(r) for r in rows], padding=True, return_tensors='pt')
        for epoch in range(epochs):
            model.train()
            for layer in model.roberta.encoder.layer[:-config['train_layers']]:
                layer.eval()
            order = list(range(len(train_rows)))
            random.Random(self.seed + epoch).shuffle(order)
            total = 0.0
            for offset in range(0, len(order), self.batch_size):
                chosen = order[offset:offset + self.batch_size]
                labels = torch.tensor([labels_all[i] for i in chosen])
                optimizer.zero_grad(set_to_none=True)
                logits = model(**pad([train_rows[i] for i in chosen])).logits
                loss = torch.nn.functional.cross_entropy(logits, labels, weight=weights)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(params, 1)
                optimizer.step()
                total += loss.item() * len(chosen)
            model.eval()
            probs = []
            with torch.inference_mode():
                for r in eval_rows:
                    probs.append(model(**pad([r])).logits.softmax(-1)[0].tolist())
            on_epoch(epoch + 1, total / max(1, len(order)), probs, model, self.tokenizer)
        del model


# ---------------------------------------------------------------- lệnh

def summarize_folds(rows, fold_of):
    out = []
    for f in sorted(set(fold_of.values())):
        part = [r for r in rows if fold_of[r['group']] == f]
        out.append(dict(fold=f, units=len(part), groups=len({r['group'] for r in part}),
                        documents=len({r['document_id'] for r in part}),
                        labels=dict(Counter(r['task_present'] + '/' + r['commune_relevance'] for r in part))))
    return out


def command_check(args):
    rows, hashes = load_pool()
    fold_of, _ = assign_folds(rows, args.folds, args.seed)
    return dict(units=len(rows), groups=len(fold_of), documents=len({r['document_id'] for r in rows}),
                labels=dict(Counter(r['task_present'] + '/' + r['commune_relevance'] for r in rows)),
                folds=summarize_folds(rows, fold_of), grid=[g['name'] for g in GRID], epochs=args.epochs,
                test_or_holdout_loaded=False, model_loaded=False)


def select(oof_table):
    """oof_table: {(config_name, epoch): [records]} đủ toàn bộ unit."""
    layers = {g['name']: g['train_layers'] for g in GRID}
    candidates = []
    for (name, epoch), records in oof_table.items():
        thresholds, metrics, score = choose_thresholds(records)
        candidates.append(dict(config=name, epoch=epoch, thresholds=thresholds, score=score, metrics=metrics,
                               default_threshold_metrics=score_thresholds(records, .5, .5)))
    candidates.sort(key=lambda c: (-round(c['score'], 12), c['epoch'], layers.get(c['config'], 0), c['config']))
    return candidates[0], candidates


def command_cv(args, trainer_factory=PhoBERTTrainer, root=ROOT):
    rows, hashes = load_pool(root)
    grid = [g for g in GRID if not args.configs or g['name'] in args.configs]
    if args.smoke:
        rows = [r for r in rows if r['group'] in sorted({x['group'] for x in rows})[:10]]
        grid, args.epochs = grid[:1], 1
    fold_of, _ = assign_folds(rows, args.folds, args.seed)
    kind = 'smoke_non_research' if args.smoke else 'groupcv'
    run = root / OUTPUT_ROOT / f'{datetime.now(timezone.utc):%Y%m%d_%H%M%S}_{kind}_{uuid.uuid4().hex[:6]}'
    plan = dict(scope='E1_E2_GROUP_CV_DEVELOPMENT_NOT_TEST', created_utc=utc(), smoke=args.smoke,
                units=len(rows), folds=args.folds, fold_summary=summarize_folds(rows, fold_of),
                fold_of_group=fold_of, grid=grid, epochs=args.epochs, seed=args.seed, batch_size=2,
                learning_rate=2e-5, max_length=128, threshold_grid=THRESHOLD_GRID, source_hashes=hashes,
                selection_rule='max mean(E1 F1 at OOF-best task threshold, E2 oracle macro-F1 at OOF-best commune threshold); tie: fewer epochs, fewer layers',
                test_used=False, holdout_used=False, base_model='vinai/phobert-base', base_revision=PHOBERT_REVISION,
                code_sha256=sha256(Path(__file__)), runtime_code_sha256=sha256(root / 'apps/govdoc/backend/ai_runtime.py'),
                packages={p: importlib.metadata.version(p) for p in ['torch', 'transformers', 'underthesea']})
    write_new(run / 'cv_plan.json', plan)
    (run / 'cv_source.py').write_bytes(Path(__file__).read_bytes())
    print(json.dumps(dict(run=str(run.relative_to(root)), units=len(rows), grid=[g['name'] for g in grid])), flush=True)
    trainer = trainer_factory(threads=args.threads)
    oof = {}
    started = time.monotonic()
    log = run / 'cv_log.jsonl'
    for config in grid:
        for fold in range(args.folds):
            train_rows = [r for r in rows if fold_of[r['group']] != fold]
            eval_rows = [r for r in rows if fold_of[r['group']] == fold]
            if not eval_rows:
                continue

            def on_epoch(epoch, loss, probs, model, tokenizer, config=config, fold=fold, eval_rows=eval_rows):
                records = [dict(to_record(r, p), fold=fold) for r, p in zip(eval_rows, probs)]
                oof.setdefault((config['name'], epoch), []).extend(records)
                fold_metrics = score_thresholds(records, .5, .5)
                with log.open('a', encoding='utf-8') as stream:
                    stream.write(json.dumps(dict(config=config['name'], fold=fold, epoch=epoch, loss=loss,
                        train_units=len(train_rows), eval_units=len(eval_rows), fold_metrics_at_0_5=fold_metrics,
                        elapsed_seconds=round(time.monotonic() - started, 1)), ensure_ascii=False) + '\n')
                print(json.dumps(dict(config=config['name'], fold=fold, epoch=epoch, loss=round(loss, 4),
                    elapsed_seconds=round(time.monotonic() - started, 1))), flush=True)

            trainer.run(train_rows, eval_rows, config, args.epochs, on_epoch)
    expected = {r['annotation_unit_id'] for r in rows}
    for key, records in oof.items():
        if {r['annotation_unit_id'] for r in records} != expected or len(records) != len(expected):
            raise ValueError(f'OOF không phủ đủ unit cho {key}.')
    with (run / 'oof_predictions.jsonl').open('x', encoding='utf-8') as stream:
        for (name, epoch), records in sorted(oof.items()):
            for r in records:
                stream.write(json.dumps(dict(config=name, epoch=epoch, **r), ensure_ascii=False) + '\n')
    best, candidates = select(oof)
    if load_pool(root)[1] != hashes:
        raise ValueError('Nguồn thay đổi trong lúc CV; không nghiệm thu.')
    write_new(run / 'candidates.json', candidates)
    write_new(run / 'selection.json', dict(selected=best, selection_rule=plan['selection_rule'],
        note='Điểm OOF dùng chọn cấu hình/ngưỡng nên lạc quan; chỉ là kết quả phát triển.',
        smoke=args.smoke, test_used=False, holdout_used=False))
    write_new(run / 'completion.json', dict(status='complete', utc=utc(), elapsed_seconds=time.monotonic() - started,
        outputs={p.name: sha256(p) for p in run.iterdir() if p.is_file()}))
    print('SELECTED ' + json.dumps(dict(config=best['config'], epoch=best['epoch'], thresholds=best['thresholds'],
        score=round(best['score'], 4))), flush=True)
    print('COMPLETED ' + str(run.relative_to(root)), flush=True)
    return run


def verified_cv_run(cv_dir, root=ROOT):
    cv_dir = (root / cv_dir).resolve()
    if not cv_dir.is_relative_to((root / OUTPUT_ROOT).resolve()):
        raise ValueError('Run CV phải nằm trong ' + str(OUTPUT_ROOT))
    completion = json.loads((cv_dir / 'completion.json').read_text(encoding='utf-8'))
    for name, digest in completion['outputs'].items():
        if sha256(cv_dir / name) != digest:
            raise ValueError('Artifact CV bị thay đổi: ' + name)
    selection = json.loads((cv_dir / 'selection.json').read_text(encoding='utf-8'))
    plan = json.loads((cv_dir / 'cv_plan.json').read_text(encoding='utf-8'))
    if selection['smoke'] or plan['smoke']:
        raise ValueError('Không dùng run smoke để huấn luyện bản cuối.')
    return cv_dir, plan, selection


def amend_thresholds(cv_dir, chosen, task_threshold=None, reason=None):
    """Sửa đổi ngưỡng task TRƯỚC khi chấm holdout, chỉ dựa trên OOF CV.

    Giữ nguyên cấu hình, epoch và ngưỡng commune của CV; chỉ thay ngưỡng task.
    Bắt buộc có lý do; số OOF tại ngưỡng mới được tính lại từ oof_predictions.jsonl
    để báo minh bạch cạnh số OOF của lựa chọn tự động.
    """
    if task_threshold is None:
        if reason:
            raise ValueError('Có lý do nhưng không có ngưỡng task mới.')
        return dict(chosen['thresholds']), None
    if not reason or len(reason.strip()) < 20:
        raise ValueError('Sửa ngưỡng task phải kèm lý do rõ ràng (--threshold-reason).')
    if not 0 < task_threshold < 1:
        raise ValueError('Ngưỡng task phải trong (0, 1).')
    thresholds = dict(chosen['thresholds'], task=float(task_threshold))
    records = []
    with (cv_dir / 'oof_predictions.jsonl').open(encoding='utf-8') as stream:
        for line in stream:
            row = json.loads(line)
            if row['config'] == chosen['config'] and row['epoch'] == chosen['epoch']:
                records.append(row)
    if not records:
        raise ValueError('Không tìm thấy OOF của cấu hình đã chọn.')
    amendment = dict(field='task', from_value=chosen['thresholds']['task'], to_value=float(task_threshold),
        reason=reason.strip(), decided_before_holdout_second_evaluation=True,
        basis='Chỉ dùng OOF group-CV trên TRAIN+DEV và thông tin đã công bố từ lần chấm holdout trước; không dùng dự đoán mới trên holdout.',
        oof_metrics_at_amended_thresholds=score_thresholds(records, thresholds['task'], thresholds['commune_conditional']),
        oof_units=len(records))
    return thresholds, amendment


def command_final(args, trainer_factory=PhoBERTTrainer, root=ROOT):
    cv_dir, plan, selection = verified_cv_run(args.cv_run, root)
    chosen = selection['selected']
    config = next(g for g in plan['grid'] if g['name'] == chosen['config'])
    thresholds, amendment = amend_thresholds(cv_dir, chosen, getattr(args, 'task_threshold', None),
                                             getattr(args, 'threshold_reason', None))
    rows, hashes = load_pool(root)
    if hashes != plan['source_hashes']:
        raise ValueError('Dữ liệu khác lúc chạy CV.')
    run = root / FINAL_ROOT / f'{datetime.now(timezone.utc):%Y%m%d_%H%M%S}_final_{chosen["config"]}_e{chosen["epoch"]}_{uuid.uuid4().hex[:6]}'
    manifest = dict(scope=SCOPE, created_utc=utc(), base_model='vinai/phobert-base', base_revision=PHOBERT_REVISION,
        training_units=len(rows), training_documents=sorted({r['document_id'] for r in rows}),
        counts=dict(train=len(rows), dev=0), labels=dict(Counter(r['task_present'] + '/' + r['commune_relevance'] for r in rows)),
        config=config, epochs=chosen['epoch'], thresholds=thresholds, cv_selected_thresholds=chosen['thresholds'],
        threshold_amendment=amendment, max_length=128, batch_size=2,
        learning_rate=2e-5, seed=plan['seed'], trainable_encoder_layers=config['train_layers'],
        segmentation='underthesea.word_tokenize(format=text)', source_hashes=hashes,
        cv_run=str(cv_dir.relative_to(root)), cv_selection_sha256=sha256(cv_dir / 'selection.json'),
        cv_completion_sha256=sha256(cv_dir / 'completion.json'), oof_metrics=chosen['metrics'],
        test_used=False, holdout_used=False, code_sha256=sha256(Path(__file__)),
        runtime_code_sha256=sha256(root / 'apps/govdoc/backend/ai_runtime.py'))
    write_new(run / 'run_manifest.json', manifest)
    (run / 'training_source.py').write_bytes(Path(__file__).read_bytes())
    trainer = trainer_factory(threads=args.threads)
    started = time.monotonic()

    def on_epoch(epoch, loss, probs, model, tokenizer):
        with (run / 'training_log.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(dict(epoch=epoch, loss=loss, elapsed_seconds=time.monotonic() - started)) + '\n')
        print(json.dumps(dict(epoch=epoch, loss=round(loss, 4))), flush=True)
        if epoch == chosen['epoch']:
            checkpoint = run / 'checkpoint'
            model.save_pretrained(checkpoint)
            tokenizer.save_pretrained(checkpoint)
            artifacts = {p.name: sha256(p) for p in checkpoint.iterdir() if p.is_file() and p.name != 'ai_manifest.json'}
            write_new(checkpoint / 'ai_manifest.json', dict(manifest, artifact_hashes=artifacts))

    trainer.run(rows, [], config, chosen['epoch'], on_epoch)
    if load_pool(root)[1] != hashes:
        raise ValueError('Nguồn thay đổi trong lúc huấn luyện.')
    write_new(run / 'completion.json', dict(status='complete', utc=utc(), checkpoint=str((run / 'checkpoint').relative_to(root)),
        elapsed_seconds=time.monotonic() - started, test_used=False, holdout_used=False,
        outputs={p.name: sha256(p) for p in run.iterdir() if p.is_file()}))
    print(json.dumps(dict(thresholds=thresholds, cv_selected_thresholds=chosen['thresholds'],
                          amended=amendment is not None)), flush=True)
    print('COMPLETED ' + str(run.relative_to(root)), flush=True)
    return run


def main():
    for stream in [sys.stdout, sys.stderr]:
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('command', choices=['check', 'cv', 'final'])
    parser.add_argument('--folds', type=int, default=5)
    parser.add_argument('--epochs', type=int, default=5)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--threads', type=int, default=4)
    parser.add_argument('--configs', nargs='*', help='Tên cấu hình trong lưới: ' + ', '.join(g['name'] for g in GRID))
    parser.add_argument('--smoke', action='store_true', help='Chạy thử nhỏ, không dùng làm kết quả.')
    parser.add_argument('--cv-run', type=Path, help='Thư mục run cv (cho lệnh final).')
    parser.add_argument('--task-threshold', type=float,
                        help='(final) Thay ngưỡng task của CV; chỉ dùng trước khi chấm holdout, bắt buộc kèm lý do.')
    parser.add_argument('--threshold-reason', help='(final) Lý do sửa ngưỡng task, ghi vào manifest.')
    args = parser.parse_args()
    if not 2 <= args.folds <= 10 or not 1 <= args.epochs <= 10:
        parser.error('Số fold/epoch không hợp lệ.')
    if args.command == 'check':
        print(json.dumps(command_check(args), ensure_ascii=False, indent=2))
    elif args.command == 'cv':
        command_cv(args)
    else:
        if not args.cv_run:
            parser.error('final cần --cv-run.')
        if (args.task_threshold is None) != (args.threshold_reason is None):
            parser.error('--task-threshold và --threshold-reason phải đi cùng nhau.')
        command_final(args)


if __name__ == '__main__':
    main()
