"""Đánh giá E1/E2 trên holdout approved mới bằng checkpoint TRAIN 287 đã chốt."""
import argparse
import csv
import json
import math
import sys
import time
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'apps/govdoc/backend'))
from ai_runtime import PhoBERTDetector, binary_metric, decode_probabilities, metrics_for_rows, sha256
import prepare_holdout_labels as preparation
import review_manifest_metadata as io
from freeze_refresh_train import validate_mapping

BATCH = 'data/annotations/research_refresh/20261207_074912_493f94d5'
CHECKPOINT = 'results/phobert_detection/20261208_150506_approved_train_dev_e16259/checkpoint'
APPROVED = BATCH + '/holdout_labels_v1/holdout_adjudication_v1/review_packets/20261211_083721_562941/accepted_unit_labels'
REGISTER = 'evidence/refresh_holdout_evaluation/selection_lock.json'
OUTPUT_ROOT = 'results/refresh_holdout'
THRESHOLDS = {'task': 0.5, 'commune_conditional': 0.5}


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def read_rows(path):
    with Path(path).open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def write_new(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)


def utc():
    return datetime.now(timezone.utc).isoformat()


def validate_separation(split, legacy, train_rows, train_split, partition):
    """Kiểm tra giao tài liệu/nhóm độc lập với tầng kiểm tra checksum."""
    documents = {r['document_id'] for r in split}
    if documents & {r['document_id'] for r in legacy + train_rows}:
        raise ValueError('Holdout trùng tài liệu TRAIN/DEV/TEST cũ.')
    for field in ['family_id', 'split_group_id']:
        hold_groups = {r[field] for r in split if r.get(field)}
        old_groups = {r[field] for r in legacy + train_split if r.get(field)}
        if hold_groups & old_groups:
            raise ValueError('Holdout rò rỉ nhóm/family với tập cũ.')
    groups = {r['split_group_id'] for r in split}
    if any(r['proposed_group_id'] in groups and r['preparation_role'] != 'reserved_new_holdout'
           for r in partition):
        raise ValueError('Nhóm gần trùng holdout xuất hiện trong phát triển.')


def validate_inputs(root=ROOT, approved=APPROVED, batch=BATCH):
    """Đối chiếu hash, mapping và nhóm; không chọn mô hình bằng nhãn holdout."""
    root = Path(root).resolve()
    bindings = {}

    def bind(name, expected=None):
        path = (root / name).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise ValueError('Nguồn thiếu hoặc ngoài workspace: ' + path.name)
        relative = str(path.relative_to(root))
        digest = bindings.get(relative) or sha256(path)
        if expected is not None and digest != expected:
            raise ValueError('Nguồn khác hash đã khóa: ' + path.name)
        bindings[relative] = digest
        return path

    checkpoint = root / CHECKPOINT
    model = read_json(bind(checkpoint / 'ai_manifest.json'))
    if (model.get('scope') != 'TARGET_UNIT_DETECTION_DEV_NOT_E3_E4_E5'
            or model.get('best_epoch') != 3 or model.get('trainable_encoder_layers') != 2
            or model.get('thresholds') != THRESHOLDS or model.get('max_length') != 128
            or model.get('training_dataset') != 'approved_train_refresh'):
        raise ValueError('Checkpoint/config khác phương án epoch 3 đã chốt.')
    for name, digest in model['artifact_hashes'].items():
        if Path(name).name != name:
            raise ValueError('Đường dẫn artifact không hợp lệ.')
        bind(checkpoint / name, digest)
    bind(root / 'apps/govdoc/backend/ai_runtime.py', model['runtime_code_sha256'])
    bind(root / 'scripts/evaluate_refresh_holdout.py', sha256(Path(__file__)))
    train = (root / model['approved_train_directory']).resolve()
    train_manifest = read_json(bind(train / 'approval_manifest.json', model['source_hashes']['approved_train_manifest']))
    if not train_manifest['approved'] or not train_manifest['training_permitted']:
        raise ValueError('TRAIN chưa được nghiệm thu.')
    for name, digest in train_manifest['output_hashes'].items():
        if Path(name).name != name or model['source_hashes'].get('approved_train_' + name) != digest:
            raise ValueError('Checkpoint không được huấn luyện từ bộ TRAIN đã chỉ rõ.')
        bind(train / name, digest)
    old_gold = bind('data/annotations/gold_batch_01_units_approved_v2.csv', model['source_hashes']['gold'])
    old_split = bind('data/splits/batch_01_unit_split.csv', model['source_hashes']['split'])
    train_rows = read_rows(train / 'train_combined_units_approved.csv')
    if len(train_rows) != model['counts']['train']:
        raise ValueError('Số unit TRAIN khác manifest mô hình.')
    legacy = read_rows(old_split)
    dev_docs = {r['document_id'] for r in legacy if r['split'] == 'dev'}
    if sum(r['document_id'] in dev_docs for r in read_rows(old_gold)) != model['counts']['dev']:
        raise ValueError('Số unit DEV khác nguồn chọn checkpoint.')

    approved = (root / approved).resolve()
    approval = read_json(bind(approved / 'approval_manifest.json'))
    if approval.get('scope') != 'UNIT_LABELS_ONLY' or not approval.get('reviewer_id') or not approval.get('rationale'):
        raise ValueError('Thiếu nghiệm thu nhãn unit của con người.')
    gold_path = bind(approved / 'units_approved.csv', approval['units_sha256'])
    packet = approved.parent
    packet_manifest = read_json(bind(packet / 'packet_manifest.json', approval['packet_manifest_sha256']))
    if approval['source_state_sha256'] != packet_manifest['source_state_sha256']:
        raise ValueError('Gói và nghiệm thu không cùng nguồn.')
    for name, digest in packet_manifest['outputs'].items():
        if Path(name).name != name:
            raise ValueError('Đầu ra gói có đường dẫn không hợp lệ.')
        bind(packet / name, digest)
    for name, digest in packet_manifest['source_bindings'].items():
        bind(name, digest)
    session = packet.parent.parent
    source_manifest = read_json(bind(session / 'manifest.json', packet_manifest['source_manifest_sha256']))
    for name, digest in source_manifest['immutable_hashes'].items():
        if Path(name).name != name:
            raise ValueError('Đường dẫn snapshot không hợp lệ.')
        bind(session / name, digest)
    holdout = root / batch / preparation.DIRECTORY
    prep_path = bind(holdout / 'preparation_manifest.json')
    prep = read_json(prep_path)
    for name, digest in prep['immutable_output_hashes'].items():
        bind(holdout / name, digest)
    # Nhãn đã approved riêng; các cờ labels_gold_ready trong manifest cũ là lịch sử.
    preparation.check(root / batch, root)
    split = read_rows(holdout / 'holdout_split.csv')
    documents = {r['document_id']: r for r in split}
    if len(documents) != len(split) or any(r['split'] != 'holdout' for r in split):
        raise ValueError('Split holdout trùng ID hoặc sai vai trò.')
    reserved_path = bind('data/splits/research_refresh_holdout_reservation.json')
    reserved = {r['document_id']: r for r in read_json(reserved_path)['reserved_documents']}
    if set(reserved) != set(documents) or any(
            reserved[k]['proposed_group_id'] != documents[k]['split_group_id'] for k in documents):
        raise ValueError('Holdout không khớp reservation và nhóm đã chốt.')
    partition_path = root / batch / 'document_partition_proposal.csv'
    bind(partition_path, prep['source_hashes'][str(partition_path.relative_to(root))])
    partition = read_rows(partition_path)
    reserved_groups = {r['split_group_id'] for r in split}
    validate_separation(split, legacy, train_rows, read_rows(train / 'train_combined_split.csv'), partition)
    raw_docs = read_rows(session / 'source_documents.csv')
    metadata = {r['document_id']: r for r in read_rows(root / 'data/processed/documents_manifest.csv')}
    old_hashes = {metadata[r['document_id']]['file_sha256'] for r in legacy}
    if any(r['file_sha256'] in old_hashes for r in raw_docs):
        raise ValueError('Holdout trùng nội dung file gốc với tập cũ.')

    rows = read_rows(gold_path)
    candidates = {r['annotation_unit_id']: r for r in read_rows(packet / 'units_candidate.csv')}
    source_units = {r['annotation_unit_id']: r for r in read_rows(session / 'source_units.csv')}
    if (len({r['annotation_unit_id'] for r in rows}) != len(rows)
            or {r['annotation_unit_id'] for r in rows} != set(source_units)
            or {r['document_id'] for r in rows} != set(documents)):
        raise ValueError('Gold thiếu/trùng unit hoặc khác tài liệu nguồn.')
    for row in rows:
        if row['label_status'] != 'approved' or row['approved_by'] != approval['reviewer_id']:
            raise ValueError('Nhãn chưa được người nghiệm thu.')
        if (row['task_present'], row['commune_relevance']) not in {('0', '0'), ('1', '0'), ('1', '1')}:
            raise ValueError('Tổ hợp nhãn không hợp lệ.')
        original = candidates[row['annotation_unit_id']]
        if any(row[k] != v for k, v in original.items() if k not in ['research_status', 'label_status']):
            raise ValueError('Gold khác gói người dùng đã duyệt.')
        if any(row[k] != source_units[row['annotation_unit_id']][k] for k in
               ['document_id', 'unit_text', 'member_segment_ids', 'source_locations']):
            raise ValueError('Identity/text/mapping khác snapshot nguồn.')
    mapping = read_rows(holdout / 'holdout_unit_mapping.csv')
    validate_mapping(rows, mapping, read_rows(session / 'source_segments.csv'))
    if len(rows) != prep['units']:
        raise ValueError('Số unit khác tập holdout đã chốt.')
    # Hash lại ở đầu/cuối lượt; không sửa dữ liệu khi xác minh.
    summary = dict(units=len(rows), documents=len(documents), groups=len(reserved_groups),
        gold_task_units=sum(r['task_present'] == '1' for r in rows),
        label_distribution=dict(Counter(r['task_present'] + '/' + r['commune_relevance'] for r in rows)),
        train_units=len(train_rows), dev_units=model['counts']['dev'], document_overlap=0, group_overlap=0,
        raw_hash_overlap=0, mapping_valid=True, approved_by=approval['reviewer_id'])
    return dict(bindings=bindings, summary=summary, gold=str(gold_path.relative_to(root)),
        annotation_protocol='independent_AB_then_agent_assisted_adjudication_and_explicit_human_unit_acceptance',
        approval_protocol_source=approval['annotation_protocol'], model=model)


def prepare(root=ROOT, approved=APPROVED, batch=BATCH):
    root = Path(root).resolve()
    register = root / REGISTER
    register.parent.mkdir(parents=True, exist_ok=True)
    lock = io.acquire_lock(register)
    try:
        if register.exists():
            raise ValueError('Đã khóa lượt đánh giá holdout này; dùng check/run, không chọn lại model.')
        data = validate_inputs(root, approved, batch)
        identifier = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_') + uuid.uuid4().hex[:8]
        output = root / OUTPUT_ROOT / identifier
        plan = dict(evaluation_id=identifier, created_utc=utc(), checkpoint=CHECKPOINT,
            approved_directory=str((root / approved).relative_to(root)), batch=str(batch), gold=data['gold'],
            source_hashes=data['bindings'], data_summary=data['summary'], thresholds=THRESHOLDS,
            best_epoch=3, max_length=128, segmentation=data['model']['segmentation'], threads=4,
            prediction_batch=64, output=str(output.relative_to(root)),
            selection_basis='Checkpoint epoch 3 selected on DEV in TRAIN-287 run dated 08/12/2026; no model/threshold tuning on this holdout.',
            scope='E1_UNIT_AND_E2_ORACLE_NOT_E3_E4_E5', annotation_protocol=data['annotation_protocol'],
            approval_protocol_source=data['approval_protocol_source'],
            holdout_labels_already_used_for_annotation_and_preflight=True,
            model_predictions_started=False, document_page_coverage_confirmed=False,
            external_service_called=False)
        write_new(output / 'evaluation_plan.json', plan)
        for source, name in [(Path(__file__), 'evaluation_source.py'),
                             (root / 'apps/govdoc/backend/ai_runtime.py', 'runtime_source.py')]:
            (output / name).write_bytes(source.read_bytes())
        write_new(register, dict(plan=str((output / 'evaluation_plan.json').relative_to(root)),
            plan_sha256=sha256(output / 'evaluation_plan.json'),
            authorization='Người dùng yêu cầu “ok chạy đi” sau khi thống nhất đánh giá E1/E2 holdout với checkpoint epoch 3 và ngưỡng 0,5.'))
        return plan
    finally:
        io.release_lock(lock)


def locked_plan(root=ROOT):
    root = Path(root).resolve()
    register = read_json(root / REGISTER)
    path = (root / register['plan']).resolve()
    if not path.is_relative_to(root / OUTPUT_ROOT) or sha256(path) != register['plan_sha256']:
        raise ValueError('Kế hoạch bị thay đổi.')
    plan = read_json(path)
    for name, digest in plan['source_hashes'].items():
        source = (root / name).resolve()
        if not source.is_relative_to(root) or sha256(source) != digest:
            raise ValueError('Nguồn/model/mã đã thay đổi sau khi khóa: ' + source.name)
    return plan


def evaluate(gold, predictions):
    if len(gold) != len(predictions):
        raise ValueError('Số prediction không khớp gold.')
    rows = []
    for unit, prediction in zip(gold, predictions):
        probs = prediction['probabilities']
        if (len(probs) != 3 or any(not math.isfinite(p) or not 0 <= p <= 1 for p in probs)
                or abs(sum(probs) - 1) > 1e-5):
            raise ValueError('Probability không hợp lệ.')
        decoded = decode_probabilities(probs)
        if any(prediction[k] != decoded[k] for k in ['pred_task_present', 'pred_commune_oracle', 'pred_commune_relevance']):
            raise ValueError('Prediction không dùng ngưỡng cố định 0,5.')
        rows.append(dict(annotation_unit_id=unit['annotation_unit_id'], document_id=unit['document_id'],
            source_locations=unit.get('source_locations', ''), gold_task_present=unit['task_present'],
            gold_commune_relevance=unit['commune_relevance'], **prediction))
    metrics = metrics_for_rows(rows)
    metrics['joint_relevant_unit'] = binary_metric(
        [int(r['gold_task_present']) * int(r['gold_commune_relevance']) for r in rows],
        [int(r['pred_commune_relevance']) for r in rows])
    return rows, metrics


def run(root=ROOT, detector_factory=PhoBERTDetector):
    root = Path(root).resolve()
    plan = locked_plan(root)
    output = root / plan['output']
    if (output / 'completion.json').exists() or (output / 'prediction_access_started.json').exists():
        raise ValueError('Đã mở/chạy holdout; giữ lượt hiện có, không tự chạy lại để chọn kết quả.')
    detector = detector_factory(root / plan['checkpoint'])
    write_new(output / 'prediction_access_started.json', dict(utc=utc(), configuration_locked=True))
    gold = read_rows(root / plan['gold'])
    predictions = []
    started = time.monotonic()
    try:
        with (output / 'predictions.jsonl').open('x', encoding='utf-8') as stream:
            for first in range(0, len(gold), plan['prediction_batch']):
                batch = gold[first:first + plan['prediction_batch']]
                batch_predictions = detector.predict([r['unit_text'] for r in batch])
                rows, _ = evaluate(batch, batch_predictions)
                predictions.extend(batch_predictions)
                for row in rows:
                    stream.write(json.dumps(row, ensure_ascii=False) + '\n')
                stream.flush()
                print(json.dumps(dict(units_done=len(predictions), units=len(gold),
                                      elapsed_seconds=round(time.monotonic() - started, 2))), flush=True)
        rows, metrics = evaluate(gold, predictions)
        if locked_plan(root) != plan:
            raise ValueError('Kế hoạch/nguồn đã thay đổi trong lượt chạy.')
        errors = [dict(row, E1_error=row['gold_task_present'] != row['pred_task_present'],
                       E2_oracle_error=row['gold_task_present'] == '1' and row['gold_commune_relevance'] != row['pred_commune_oracle'])
                  for row in rows if row['gold_task_present'] != row['pred_task_present'] or
                  (row['gold_task_present'] == '1' and row['gold_commune_relevance'] != row['pred_commune_oracle'])]
        write_new(output / 'metrics.json', dict(split='NEW_HOLDOUT', scope=plan['scope'],
            **plan['data_summary'], inference_seconds=time.monotonic() - started, model_load_excluded=True,
            annotation_protocol=plan['annotation_protocol'], metrics=metrics))
        write_new(output / 'errors.json', errors)
        values = [dict(task=key, split='NEW_HOLDOUT', **value) for key, value in metrics.items()]
        with (output / 'metrics_for_paper.csv').open('x', encoding='utf-8-sig', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=list(values[0]))
            writer.writeheader()
            writer.writerows(values)
        write_new(output / 'completion.json', dict(status='complete', utc=utc(), trained_on_holdout=False,
            model_or_threshold_tuned_on_holdout=False, E3_E4_E5_evaluated=False,
            output_hashes={p.name: sha256(p) for p in output.iterdir() if p.is_file()}))
        print(json.dumps(dict(output=plan['output'], metrics=metrics), ensure_ascii=True), flush=True)
        return metrics
    except Exception as exc:
        write_new(output / 'failure.json', dict(utc=utc(), exception_type=type(exc).__name__,
                   prediction_count=len(predictions), automatic_retry_allowed=False))
        raise


def main():
    for stream in [sys.stdout, sys.stderr]:
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['prepare', 'check', 'run'])
    args = parser.parse_args()
    if args.command == 'prepare':
        value = prepare()
    elif args.command == 'check':
        value = locked_plan() if (ROOT / REGISTER).exists() else validate_inputs()
        value = value.get('data_summary', value.get('summary', {}))
    else:
        run()
        return
    print(json.dumps(value, ensure_ascii=True, indent=2))


if __name__ == '__main__':
    main()
