"""Đánh giá lần 2 E1/E2 trên holdout 24 văn bản bằng checkpoint chọn qua CV nhóm.

Holdout này ĐÃ được dùng đánh giá một lần (15/12/2026). Lượt này là đánh giá
lần thứ hai cho phương pháp mới, được khóa hoàn toàn (model, ngưỡng, giao thức)
trước khi mở nhãn holdout; kết quả phải ghi rõ là holdout đã từng dùng, không
phải tập kiểm thử độc lập mới.

Lệnh:
  check   : kiểm tra holdout + checkpoint mới, không dự đoán.
  prepare --checkpoint <thư mục checkpoint>  : khóa kế hoạch (một lần duy nhất).
  run     : dự đoán và chấm đúng một lần theo kế hoạch đã khóa.
"""
import argparse
import csv
import json
import math
import sys
import time
import uuid
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'apps/govdoc/backend'))
sys.path.insert(0, str(ROOT / 'scripts'))
import evaluate_refresh_holdout as base
import review_manifest_metadata as io
from ai_runtime import binary_metric, segment_words, sha256
from cv_unit_detection import FINAL_ROOT, OUTPUT_ROOT as CV_ROOT, SCOPE, load_pool, score_thresholds

REGISTER = 'evidence/refresh_holdout_evaluation_v2/selection_lock.json'
OUTPUT = 'results/refresh_holdout_v2'


def validate_checkpoint(checkpoint, root=ROOT):
    """Checkpoint phải từ lệnh final của CV, đủ hash, chỉ học trên TRAIN+DEV cũ."""
    root = Path(root).resolve()
    checkpoint = (root / checkpoint).resolve()
    if not checkpoint.is_relative_to((root / FINAL_ROOT).resolve()) or checkpoint.name != 'checkpoint':
        raise ValueError('Checkpoint phải là <run>/checkpoint dưới ' + str(FINAL_ROOT))
    bindings = {}

    def bind(path, expected=None):
        path = Path(path).resolve()
        digest = sha256(path)
        if expected is not None and digest != expected:
            raise ValueError('Sai hash: ' + path.name)
        bindings[str(path.relative_to(root))] = digest
        return path

    manifest = base.read_json(bind(checkpoint / 'ai_manifest.json'))
    if manifest.get('scope') != SCOPE or manifest.get('test_used') or manifest.get('holdout_used'):
        raise ValueError('Checkpoint không đúng phạm vi CV hoặc đã dùng TEST/holdout.')
    for name, digest in manifest['artifact_hashes'].items():
        if Path(name).name != name:
            raise ValueError('Đường dẫn artifact không hợp lệ.')
        bind(checkpoint / name, digest)
    run = checkpoint.parent
    completion = base.read_json(bind(run / 'completion.json'))
    if completion.get('status') != 'complete':
        raise ValueError('Run huấn luyện chưa hoàn tất.')
    cv_dir = (root / manifest['cv_run']).resolve()
    if not cv_dir.is_relative_to((root / CV_ROOT).resolve()):
        raise ValueError('Run CV ngoài thư mục cho phép.')
    bind(cv_dir / 'selection.json', manifest['cv_selection_sha256'])
    bind(cv_dir / 'completion.json', manifest['cv_completion_sha256'])
    selection = base.read_json(cv_dir / 'selection.json')['selected']
    if selection['epoch'] != manifest['epochs'] or selection['config'] != manifest['config']['name']:
        raise ValueError('Cấu hình/epoch của checkpoint khác lựa chọn CV.')
    amendment = manifest.get('threshold_amendment')
    if amendment is None:
        if selection['thresholds'] != manifest['thresholds']:
            raise ValueError('Ngưỡng của checkpoint khác lựa chọn CV.')
    else:
        # Chỉ chấp nhận sửa đúng ngưỡng task, có lý do, quyết định trước lượt chấm này.
        expected = dict(selection['thresholds'], task=amendment['to_value'])
        if (amendment.get('field') != 'task' or amendment.get('from_value') != selection['thresholds']['task']
                or not amendment.get('reason') or not amendment.get('decided_before_holdout_second_evaluation')
                or manifest['thresholds'] != expected or manifest.get('cv_selected_thresholds') != selection['thresholds']):
            raise ValueError('Sửa đổi ngưỡng không hợp lệ hoặc không khớp lựa chọn CV.')
    rows, hashes = load_pool(root)
    if hashes != manifest['source_hashes'] or sorted({r['document_id'] for r in rows}) != manifest['training_documents']:
        raise ValueError('Dữ liệu huấn luyện khác lúc tạo checkpoint.')
    thresholds = manifest['thresholds']
    if not all(0 < float(thresholds[k]) < 1 for k in ('task', 'commune_conditional')):
        raise ValueError('Ngưỡng không hợp lệ.')
    return manifest, bindings


def check(checkpoint=None, root=ROOT):
    holdout = base.validate_inputs(root)
    result = dict(holdout=holdout['summary'])
    if checkpoint:
        manifest, _ = validate_checkpoint(checkpoint, root)
        training_docs = set(manifest['training_documents'])
        holdout_docs = {r['document_id'] for r in base.read_rows(Path(root) / holdout['gold'])}
        if training_docs & holdout_docs:
            raise ValueError('Checkpoint học trên tài liệu holdout.')
        result['checkpoint'] = dict(config=manifest['config'], epochs=manifest['epochs'],
                                    thresholds=manifest['thresholds'], training_units=manifest['training_units'],
                                    cv_selected_thresholds=manifest.get('cv_selected_thresholds'),
                                    threshold_amended=manifest.get('threshold_amendment') is not None)
    return result


def prepare(checkpoint, root=ROOT):
    root = Path(root).resolve()
    register = root / REGISTER
    register.parent.mkdir(parents=True, exist_ok=True)
    lock = io.acquire_lock(register)
    try:
        if register.exists():
            raise ValueError('Đã khóa lượt đánh giá lần 2; không chọn lại checkpoint.')
        holdout = base.validate_inputs(root)
        manifest, model_bindings = validate_checkpoint(checkpoint, root)
        holdout_docs = {r['document_id'] for r in base.read_rows(root / holdout['gold'])}
        if set(manifest['training_documents']) & holdout_docs:
            raise ValueError('Checkpoint học trên tài liệu holdout.')
        identifier = base.datetime.now(base.timezone.utc).strftime('%Y%m%d_%H%M%S_') + uuid.uuid4().hex[:8]
        output = root / OUTPUT / identifier
        bindings = dict(holdout['bindings'], **model_bindings)
        bindings[str(Path(__file__).resolve().relative_to(root))] = sha256(Path(__file__))
        bindings['scripts/cv_unit_detection.py'] = sha256(root / 'scripts/cv_unit_detection.py')
        plan = dict(evaluation_id=identifier, created_utc=base.utc(), checkpoint=str((root / checkpoint).resolve().relative_to(root)),
            gold=holdout['gold'], source_hashes=bindings, data_summary=holdout['summary'],
            thresholds=manifest['thresholds'], cv_selected_thresholds=manifest.get('cv_selected_thresholds', manifest['thresholds']),
            threshold_amendment=manifest.get('threshold_amendment'), config=manifest['config'], epochs=manifest['epochs'],
            max_length=manifest['max_length'], prediction_batch=64, output=str(output.relative_to(root)),
            scope='E1_UNIT_AND_E2_ORACLE_SECOND_EVALUATION_NOT_E3_E4_E5',
            holdout_previously_evaluated=True, previous_evaluation='results/refresh_holdout/20261215_020705_950f57a3',
            independence_note='Holdout đã được đánh giá một lần trước; lượt này không phải kiểm thử độc lập mới.',
            selection_basis='Cấu hình, epoch và ngưỡng chọn bằng OOF group-CV trên TRAIN+DEV; không dùng nhãn holdout.',
            primary_metrics='E1 tại ngưỡng task đã khóa; E2 oracle tại ngưỡng commune đã khóa (báo cả macro-F1, specificity).',
            secondary_metrics='Ngưỡng CV tự động (nếu đã sửa ngưỡng task) và ngưỡng mặc định 0,5/0,5; chỉ để đối chiếu.',
            annotation_protocol=holdout['annotation_protocol'], external_service_called=False,
            model_predictions_started=False)
        base.write_new(output / 'evaluation_plan.json', plan)
        (output / 'evaluation_source.py').write_bytes(Path(__file__).read_bytes())
        base.write_new(register, dict(plan=str((output / 'evaluation_plan.json').relative_to(root)),
            plan_sha256=sha256(output / 'evaluation_plan.json')))
        return plan
    finally:
        io.release_lock(lock)


def locked_plan(root=ROOT):
    root = Path(root).resolve()
    register = base.read_json(root / REGISTER)
    path = (root / register['plan']).resolve()
    if not path.is_relative_to(root / OUTPUT) or sha256(path) != register['plan_sha256']:
        raise ValueError('Kế hoạch bị thay đổi.')
    plan = base.read_json(path)
    for name, digest in plan['source_hashes'].items():
        source = (root / name).resolve()
        if not source.is_relative_to(root) or sha256(source) != digest:
            raise ValueError('Nguồn/model/mã đã thay đổi sau khi khóa: ' + source.name)
    return plan


class Detector:
    def __init__(self, checkpoint, max_length, threads=4):
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer
        torch.set_num_threads(threads)
        self.torch = torch
        self.max_length = max_length
        self.tokenizer = AutoTokenizer.from_pretrained(checkpoint, use_fast=False, local_files_only=True)
        self.model = AutoModelForSequenceClassification.from_pretrained(checkpoint, local_files_only=True).eval()

    def probabilities(self, texts):
        out = []
        with self.torch.inference_mode():
            for text in texts:
                encoded = self.tokenizer(segment_words(text), return_tensors='pt', truncation=True, max_length=self.max_length)
                out.append(self.model(**encoded).logits.softmax(-1)[0].tolist())
        return out


def to_rows(gold, probabilities, thresholds):
    rows = []
    for unit, probs in zip(gold, probabilities):
        if len(probs) != 3 or any(not math.isfinite(p) or not 0 <= p <= 1 for p in probs) or abs(sum(probs) - 1) > 1e-5:
            raise ValueError('Probability không hợp lệ.')
        p_task = probs[1] + probs[2]
        p_commune = probs[2] / p_task if p_task > 0 else 0.0
        task = int(p_task >= thresholds['task'])
        commune = int(p_commune >= thresholds['commune_conditional'])
        rows.append(dict(annotation_unit_id=unit['annotation_unit_id'], document_id=unit['document_id'],
            gold_task_present=unit['task_present'], gold_commune_relevance=unit['commune_relevance'],
            p_task=p_task, p_commune=p_commune, probabilities=probs, pred_task_present=str(task),
            pred_commune_oracle=str(commune), pred_commune_relevance=str(task * commune)))
    return rows


def metrics_of(rows, thresholds):
    records = [dict(gold_task=int(r['gold_task_present']), gold_commune=int(r['gold_commune_relevance']),
                    p_task=r['p_task'], p_commune=r['p_commune']) for r in rows]
    return score_thresholds(records, thresholds['task'], thresholds['commune_conditional'])


def run(root=ROOT, detector_factory=None):
    root = Path(root).resolve()
    plan = locked_plan(root)
    output = root / plan['output']
    if (output / 'completion.json').exists() or (output / 'prediction_access_started.json').exists():
        raise ValueError('Đã chạy lượt này; không chạy lại để chọn kết quả.')
    factory = detector_factory or (lambda path: Detector(path, plan['max_length']))
    detector = factory(root / plan['checkpoint'])
    base.write_new(output / 'prediction_access_started.json', dict(utc=base.utc(), configuration_locked=True))
    gold = base.read_rows(root / plan['gold'])
    started = time.monotonic()
    probabilities = []
    try:
        for first in range(0, len(gold), plan['prediction_batch']):
            probabilities.extend(detector.probabilities([r['unit_text'] for r in gold[first:first + plan['prediction_batch']]]))
            print(json.dumps(dict(units_done=len(probabilities), units=len(gold),
                                  elapsed_seconds=round(time.monotonic() - started, 1))), flush=True)
        if len(probabilities) != len(gold):
            raise ValueError('Thiếu prediction.')
        rows = to_rows(gold, probabilities, plan['thresholds'])
        metrics = metrics_of(rows, plan['thresholds'])
        reference = metrics_of(rows, dict(task=.5, commune_conditional=.5))
        cv_thresholds = plan.get('cv_selected_thresholds', plan['thresholds'])
        at_cv = metrics_of(rows, cv_thresholds) if cv_thresholds != plan['thresholds'] else None
        if locked_plan(root) != plan:
            raise ValueError('Kế hoạch/nguồn đổi trong lượt chạy.')
        with (output / 'predictions.jsonl').open('x', encoding='utf-8') as stream:
            for row in rows:
                stream.write(json.dumps(row, ensure_ascii=False) + '\n')
        base.write_new(output / 'metrics.json', dict(split='REFRESH_HOLDOUT_SECOND_EVALUATION', scope=plan['scope'],
            holdout_previously_evaluated=True, thresholds=plan['thresholds'], metrics=metrics,
            secondary_metrics_at_0_5=reference, threshold_amendment=plan.get('threshold_amendment'),
            cv_selected_thresholds=cv_thresholds, secondary_metrics_at_cv_selected_thresholds=at_cv, **plan['data_summary'],
            label_distribution_predicted=dict(Counter(r['pred_task_present'] + '/' + r['pred_commune_relevance'] for r in rows)),
            inference_seconds=time.monotonic() - started))
        values = [dict(task=k, split='REFRESH_HOLDOUT_SECOND_EVALUATION', **{x: v for x, v in m.items()})
                  for k, m in metrics.items()]
        fields = sorted({key for v in values for key in v}, key=lambda x: (x not in ('task', 'split'), x))
        with (output / 'metrics_for_paper.csv').open('x', encoding='utf-8-sig', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(values)
        base.write_new(output / 'completion.json', dict(status='complete', utc=base.utc(), trained_on_holdout=False,
            model_or_threshold_tuned_on_holdout=False, holdout_previously_evaluated=True,
            output_hashes={p.name: sha256(p) for p in output.iterdir() if p.is_file()}))
        print(json.dumps(dict(output=plan['output'], metrics=metrics), ensure_ascii=True, indent=2), flush=True)
        return metrics
    except Exception as exc:
        base.write_new(output / 'failure.json', dict(utc=base.utc(), exception_type=type(exc).__name__,
                       prediction_count=len(probabilities), automatic_retry_allowed=False))
        raise


def main():
    for stream in [sys.stdout, sys.stderr]:
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('command', choices=['check', 'prepare', 'run'])
    parser.add_argument('--checkpoint', type=Path)
    args = parser.parse_args()
    if args.command == 'check':
        print(json.dumps(check(args.checkpoint), ensure_ascii=False, indent=2))
    elif args.command == 'prepare':
        if not args.checkpoint:
            parser.error('prepare cần --checkpoint.')
        plan = prepare(args.checkpoint)
        print(json.dumps(dict(output=plan['output'], thresholds=plan['thresholds'], config=plan['config']), ensure_ascii=False, indent=2))
    else:
        run()


if __name__ == '__main__':
    main()
