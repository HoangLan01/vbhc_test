"""Khóa phương pháp rồi suy luận E3/E4 oracle cục bộ; không lấy trường đáp án làm prediction."""
import argparse
import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import evaluate_task_gold as evaluation
import task_extraction_model as extraction
import task_routing_model as routing
import task_gold_core as gold_core

ROOT = Path(__file__).resolve().parents[1]
SCOPE = {'E3': 'E3_ORACLE_GOLD_TASK_ALIGNMENT', 'E4': 'E4_ORACLE_GOLD_TASK_ROUTING'}


def write(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)


def source_hashes(paths):
    result = {}
    for path in paths:
        path = Path(path).resolve()
        if not path.is_relative_to(ROOT):
            raise ValueError('Nguồn ngoài workspace.')
        for item in path.rglob('*') if path.is_dir() else [path]:
            if item.is_file():
                result[str(item.relative_to(ROOT))] = gold_core.human.io.sha256(item)
    return result


def check_hashes(hashes):
    for name, digest in hashes.items():
        path = (ROOT/name).resolve()
        if not path.is_relative_to(ROOT) or gold_core.human.io.sha256(path) != digest:
            raise ValueError('Nguồn/model/config khác cấu hình đã khóa: ' + name)


def lock_methods(checkpoint, config_path, output):
    checkpoint = checkpoint.resolve()
    config_path = config_path.resolve()
    cfg = gold_core.human.read_json(config_path)
    metadata = gold_core.human.read_json(checkpoint/'extractor_manifest.json')
    completion = gold_core.human.read_json(checkpoint.parent/'completion.json')
    if (completion.get('status') != 'complete' or completion.get('synthetic') is not False
            or completion.get('target_holdout_used') is not False
            or metadata.get('scope') != 'EXTERNAL_OTA_TRANSFER_PILOT_NOT_TARGET_TRAINING'):
        raise ValueError('Cần checkpoint trích xuất từ lượt huấn luyện thật, không dùng smoke/holdout.')
    for name, digest in completion['outputs'].items():
        artifact = (checkpoint.parent/name).resolve()
        if not artifact.is_relative_to(checkpoint.parent) or gold_core.human.io.sha256(artifact) != digest:
            raise ValueError('Artifact khác lượt train đã hoàn tất: ' + name)
    gold_core.routing.validate_config(gold_core.human.read_json(ROOT/'config/units.json'), ROOT)
    paths = [checkpoint, config_path, ROOT/'config/units.json', ROOT/cfg['embedding_path'],
        ROOT/metadata['pretrained'], checkpoint.parent/'completion.json', checkpoint.parent/'run_manifest.json']
    paths += [ROOT/'scripts'/name for name in ['run_task_experiments.py', 'task_extraction_model.py',
        'task_routing_model.py', 'task_workbench_core.py', 'evaluate_task_gold.py']]
    units = gold_core.human.read_json(ROOT/'config/units.json')
    paths += [ROOT/unit['source_file'] for unit in units['units']]
    hashes = source_hashes(paths)
    check_hashes(metadata['source_hashes'])
    value = dict(locked_utc=gold_core.human.now(), checkpoint=str(checkpoint.relative_to(ROOT)),
        configuration=cfg, source_hashes=hashes, target_labels_read_for_lock=False,
        selection='external_OTA_DEV_for_E3_and_predeclared_defaults_for_E4_no_target_DEV_routing_labels',
        target_holdout_tuning=False, predictions_created=False)
    output.parent.mkdir(parents=True, exist_ok=True)
    write(output, value)
    return value


def oracle_inputs(rows, experiment):
    """Ranh giới API: extractor/router không nhận nhãn trường/phòng hoặc review của gold."""
    if experiment == 'E3':
        return [dict(task_id=r['task_id'], document_id=r['document_id'], text=r['source_text'],
                     refs=json.loads(r['evidence_json'])['source_text']) for r in rows]
    return [dict(task_id=r['task_id'], document_id=r['document_id'], text=r['task_text']) for r in rows]


def predict(lock_path, gold_folder, experiment, method, output):
    import torch
    torch.set_num_threads(4)
    lock = gold_core.human.read_json(lock_path)
    check_hashes(lock['source_hashes'])
    cfg = lock['configuration']
    if method not in cfg[experiment+'_methods']:
        raise ValueError('Phương pháp không nằm trong lock.')
    if output.exists():
        raise ValueError('Không ghi đè lượt suy luận đã có.')
    # Chỉ mở gold sau khi nguồn/code/model đã khớp lock; tầng dự đoán nhận
    # whitelist oracle_inputs, không nhận đáp án source_actor/gold_unit.
    rows, approval, units = evaluation.load_gold(gold_folder)
    locked_units = lock['source_hashes'][str(Path('config/units.json'))]
    if gold_core.human.io.sha256(gold_folder/'units_config.json') != locked_units:
        raise ValueError('Danh mục snapshot gold khác danh mục đã khóa cho thí nghiệm.')
    inputs = oracle_inputs(rows, experiment)
    segments = {r['segment_id']: r for r in gold_core.human.io.read_csv_rows(gold_folder.parent.parent/'source_segments.csv', True)[1]}
    output.mkdir(parents=True, exist_ok=False)
    write(output/'oracle_inputs.json', inputs)
    write(output/'selection_lock.json', lock)
    predictor = extraction.Predictor(ROOT/lock['checkpoint'], ROOT) if method == 'phobert_ota' else None
    encoder = None
    if experiment == 'E4' and method != 'rule':
        sys.path.insert(0, str(ROOT/'apps/govdoc/backend'))
        from ai_runtime import EmbeddingEncoder
        encoder = EmbeddingEncoder(ROOT/cfg['embedding_path'])
    router = routing.Router(units, gold_core.human.io.sha256(gold_folder/'units_config.json'), encoder,
        cfg['similarity_threshold'], cfg['similarity_margin'], cfg['hybrid_alpha']) if experiment == 'E4' else None
    predictions = []
    with (output/'inference.jsonl').open('x', encoding='utf-8') as log:
        for row in inputs:
            if experiment == 'E3':
                reconstructed = '\n'.join(segments[r['segment_id']]['segment_text'][r['start']:r['end']] for r in row['refs'])
                if reconstructed != row['text']:
                    raise ValueError('Oracle quote khác span nguồn.')
                alignment_error = ''
                try:
                    values, spans, count = predictor.predict(row['text']) if predictor else (*extraction.rule_fields(row['text']), 0)
                except ValueError as exc:
                    if not predictor or not any(token in str(exc) for token in ['Tách từ', 'Một từ vượt']):
                        raise
                    # Nguồn không căn chỉnh được phải thành lỗi trích xuất được tính
                    # vào kết quả, không bỏ task hoặc lặng lẽ lấy đáp án/luật thế chỗ.
                    alignment_error = str(exc)
                    values, spans = extraction.rule_fields(row['text'])
                    for field in extraction.FIELDS:
                        values[field], spans[field] = '', []
                    count = 0
                refs = extraction.project_spans(row['refs'], spans, segments)
                for field, field_refs in refs.items():
                    literal = '\n'.join(segments[r['segment_id']]['segment_text'][r['start']:r['end']] for r in field_refs)
                    values[field] = literal  # Giữ cùng hệ tọa độ raw_segment_text kể cả qua nhiều block.
                prediction = dict(task_id=row['task_id'], document_id=row['document_id'], **values, evidence=refs)
                event = dict(task_id=row['task_id'], neural_windows=count,
                    alignment_error=alignment_error, nonempty_fields=[f for f, v in values.items() if v])
            else:
                routed = router.predict(row['text'], cfg['routing_as_of'], method)
                prediction = dict(task_id=row['task_id'], document_id=row['document_id'], **routed)
                event = dict(task_id=row['task_id'], pred_unit=routed['pred_unit'], abstain=routed['abstain'], reason=routed['reason'])
            predictions.append(prediction)
            log.write(json.dumps(event, ensure_ascii=False)+'\n')
            log.flush()
    check_hashes(lock['source_hashes'])
    hashes = dict(lock['source_hashes'])
    hashes.update(source_hashes([lock_path, output/'oracle_inputs.json', output/'selection_lock.json',
        gold_folder/'approval_manifest.json', gold_folder/'units_config.json', gold_folder.parent.parent/'source_segments.csv']))
    write(output/'predictions.json', predictions)
    manifest = dict(status='complete', synthetic=False, created_utc=gold_core.human.now(),
        method=f'{experiment}_{method}_v1', prediction_scope=SCOPE[experiment],
        prediction_count=len(predictions), predictions_sha256=gold_core.human.io.sha256(output/'predictions.json'),
        source_hashes=hashes, log_path=str((output/'inference.jsonl').relative_to(ROOT)),
        log_sha256=gold_core.human.io.sha256(output/'inference.jsonl'),
        gold_used_for_prediction=True, gold_input_fields=cfg[experiment+'_input_fields'],
        gold_answer_fields_used=False, gold_manifest_sha256=gold_core.human.io.sha256(gold_folder/'approval_manifest.json'),
        parameter_origin=cfg['parameter_origin'], selection_lock_sha256=gold_core.human.io.sha256(lock_path),
        document_ids=approval['document_ids'], E5=False)
    write(output/'prediction_manifest.json', manifest)
    return manifest


def main():
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    p = sub.add_parser('lock')
    p.add_argument('--checkpoint', type=Path, required=True)
    p.add_argument('--config', type=Path, default=ROOT/'config/task_experiments.json')
    p.add_argument('--output', type=Path, required=True)
    p = sub.add_parser('predict')
    p.add_argument('experiment', choices=['E3', 'E4'])
    p.add_argument('--method', choices=['rule', 'phobert_ota', 'embedding', 'hybrid'], required=True)
    p.add_argument('--lock', type=Path, required=True)
    p.add_argument('--gold', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.action == 'lock':
        lock_methods(args.checkpoint, args.config, args.output)
        print(json.dumps(dict(locked=True, output=str(args.output))))
    else:
        output = args.output.resolve()
        if not output.is_relative_to(ROOT/'results'):
            raise ValueError('Prediction phải nằm trong results của workspace.')
        manifest = predict(args.lock.resolve(), args.gold.resolve(), args.experiment, args.method, output)
        print(json.dumps({k: manifest[k] for k in ['status', 'method', 'prediction_count', 'prediction_scope']}))


if __name__ == '__main__':
    main()
