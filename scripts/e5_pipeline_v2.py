"""E5 lượt 2: cùng tài liệu, cách tách đoạn, bộ trích và router với lượt 1; chỉ thay bộ nhận diện.

Bộ nhận diện mới là model group-CV (chọn trên OOF TRAIN+DEV), ngưỡng đọc từ manifest
(task 0,5; commune_conditional 0,35). Không huấn luyện, không đọc gold khi suy luận,
không sửa lượt 1 (results/e5_pipeline/20261217_frozen_v1) và không sửa các file bị khóa hash
(scripts/e5_pipeline.py, apps/govdoc/backend/ai_runtime.py...): script này chỉ import chúng.

Lưu ý liêm chính: 24 tài liệu E5 đã được xem/chấm ở lượt 1 và trùng tập holdout đã chấm hai lần;
lượt này là khám phá (exploratory), không phải kiểm thử độc lập.

Cách dùng (PowerShell, tại root):
  .\\.venv\\Scripts\\python.exe scripts\\e5_pipeline_v2.py lock --output evidence\\e5_pipeline\\<tên>
  .\\.venv\\Scripts\\python.exe scripts\\e5_pipeline_v2.py run --lock evidence\\e5_pipeline\\<tên>\\selection_lock.json --output results\\e5_pipeline\\<tên>
"""
import argparse
import gc
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import e5_pipeline as io

ROOT = io.ROOT
SCOPE = 'E5_RAW_DOCUMENTS_SECOND_RUN_GROUPCV_DETECTOR_EXPLORATORY'
PREVIOUS_LOCK = 'evidence/e5_pipeline/20261217_frozen_v1/selection_lock.json'
PREVIOUS_RUN = 'results/e5_pipeline/20261217_frozen_v1'
# Mọi khóa cấu hình của lượt 1 phải giữ nguyên, trừ detector và nhãn phạm vi.
CHANGED_KEYS = {'detector', 'scope'}
EXTRA_KEYS = {'detector_manifest_sha256', 'previous_lock', 'previous_run'}


def backend(root):
    path = str(Path(root) / 'apps/govdoc/backend')
    if path not in sys.path:
        sys.path.insert(0, path)


def compare_with_previous(cfg, previous_cfg):
    """Chỉ cho phép đổi detector; tài liệu, bộ trích, router, ngưỡng router, ngày hiệu lực giữ như lượt 1."""
    expected = set(previous_cfg) - CHANGED_KEYS
    missing = expected - set(cfg)
    unknown = set(cfg) - set(previous_cfg) - EXTRA_KEYS
    if missing or unknown:
        raise ValueError(f'Khóa cấu hình khác lượt 1: thiếu {sorted(missing)}, thừa {sorted(unknown)}.')
    differ = sorted(k for k in expected if cfg[k] != previous_cfg[k])
    if differ:
        raise ValueError('Chỉ được đổi detector so với lượt 1; khác: ' + ', '.join(differ))
    if cfg['detector'] == previous_cfg['detector']:
        raise ValueError('Detector trùng lượt 1: không cần lượt 2.')
    if not cfg.get('detector_manifest_sha256'):
        raise ValueError('Cần ghim detector_manifest_sha256.')


def accepted_pieces(pieces, detector, event=None, batch=32):
    """Chạy detector theo lô; giữ mảnh có pred_commune_relevance = 1 (nhiệm vụ cấp xã)."""
    accepted = []
    for i in range(0, len(pieces), batch):
        block = pieces[i:i + batch]
        results = detector.predict([p['text'] for p in block])
        if len(results) != len(block):
            raise ValueError('Detector trả thiếu kết quả.')
        for piece, result in zip(block, results):
            if event:
                event(dict(phase='detection', document_id=piece['document_id'], segment_id=piece['segment_id'],
                           start=piece['start'], end=piece['end'], prediction=result))
            if result['pred_commune_relevance'] == '1':
                accepted.append(piece)
        if i % 320 == 0:
            print(json.dumps(dict(phase='detection', done=min(i + batch, len(pieces)), total=len(pieces))), flush=True)
    return accepted


def lock(config_path, output, root=ROOT):
    root = Path(root).resolve(); output = Path(output).resolve(); config_path = Path(config_path).resolve()
    if not output.is_relative_to(root / 'evidence') or output.exists():
        raise ValueError('Thư mục lock phải mới, nằm trong evidence.')
    cfg = json.loads(config_path.read_text(encoding='utf-8'))
    previous_lock = root / PREVIOUS_LOCK
    previous = json.loads(previous_lock.read_text(encoding='utf-8'))
    compare_with_previous(cfg, previous['configuration'])
    if cfg['previous_lock'] != PREVIOUS_LOCK or cfg['previous_run'] != PREVIOUS_RUN:
        raise ValueError('previous_lock/previous_run phải trỏ đúng lượt 1.')
    # Lượt 1 phải còn nguyên vẹn trước khi so sánh.
    io.check(previous['source_hashes'], root)
    prev_completion = json.loads((root / PREVIOUS_RUN / 'completion.json').read_text(encoding='utf-8'))
    for name, digest in prev_completion['outputs'].items():
        if io.sha(root / PREVIOUS_RUN / name) != digest:
            raise ValueError('Artifact lượt 1 đã đổi: ' + name)
    backend(root)
    from research_runtime import GROUPCV_SCOPE, validate_groupcv_manifest
    checkpoint = (root / cfg['detector']).resolve()
    manifest = json.loads((checkpoint / 'ai_manifest.json').read_text(encoding='utf-8'))
    thresholds = validate_groupcv_manifest(manifest, checkpoint, cfg['detector_manifest_sha256'])
    # Khóa cơ sở dùng đúng hàm lock của lượt 1 (hash tài liệu, code, model, units, phiên bản thư viện).
    output.mkdir(parents=True)
    base_path = output / 'base_lock.json'
    base = io.lock(config_path, base_path, root)
    extra = [root / 'scripts/e5_pipeline_v2.py', root / 'apps/govdoc/backend/research_runtime.py',
             config_path, previous_lock, root / PREVIOUS_RUN / 'prediction_manifest.json',
             root / PREVIOUS_RUN / 'completion.json', root / PREVIOUS_RUN / 'predictions.json']
    hashes = dict(base['source_hashes'])
    hashes.update({str(p.resolve().relative_to(root)): io.sha(p) for p in extra})
    value = dict(base, created_utc=datetime.now(timezone.utc).isoformat(), source_hashes=hashes,
                 base_lock=str(base_path.relative_to(root)), base_lock_sha256=io.sha(base_path),
                 detector_scope=GROUPCV_SCOPE, detector_thresholds=thresholds,
                 detector_manifest_sha256=cfg['detector_manifest_sha256'],
                 previous_lock=PREVIOUS_LOCK, previous_lock_sha256=io.sha(previous_lock), previous_run=PREVIOUS_RUN,
                 changed_from_previous=['detector'], scope=SCOPE,
                 selection='groupcv_detector_selected_on_TRAIN_DEV_OOF_thresholds_from_manifest_'
                           'other_components_identical_to_run1_no_new_training',
                 documents_previously_evaluated=True, independent_test=False, gold_used_for_prediction=False)
    io.check(hashes, root)
    io.write(output / 'selection_lock.json', value)
    return value


def run(lock_path, output, root=ROOT):
    root = Path(root).resolve(); output = Path(output).resolve(); lock_path = Path(lock_path).resolve()
    if not output.is_relative_to(root / 'results') or output.exists():
        raise ValueError('Output phải mới, nằm trong results.')
    selected = json.loads(lock_path.read_text(encoding='utf-8'))
    if selected.get('scope') != SCOPE:
        raise ValueError('Lock không phải lock E5 lượt 2.')
    if io.sha(root / selected['base_lock']) != selected['base_lock_sha256']:
        raise ValueError('Base lock đã đổi.')
    io.check(selected['source_hashes'], root)
    cfg = selected['configuration']
    output.mkdir(parents=True, exist_ok=False)
    io.write(output / 'selection_lock.json', selected)
    backend(root)
    from ai_runtime import EmbeddingEncoder
    from research_runtime import GroupCVDetector
    import torch
    torch.set_num_threads(cfg['threads'])
    segments = []; page_rows = []; predictions = []
    log_path = output / 'inference.jsonl'
    with log_path.open('x', encoding='utf-8') as log:
        def event(value):
            log.write(json.dumps(value, ensure_ascii=False) + '\n'); log.flush()
        for index, d in enumerate(selected['documents'], 1):
            parsed, pages = io.parse_pdf(root / d['filename'], d['document_id'])
            segments += parsed; page_rows += pages
            event(dict(phase='raw_extraction', document_id=d['document_id'], pages=pages, segments=len(parsed)))
            print(json.dumps(dict(phase='raw_extraction', documents=index, total=len(selected['documents']))), flush=True)
        io.write(output / 'source_segments.json', segments); io.write(output / 'source_pages.json', page_rows)
        detector = GroupCVDetector(root / cfg['detector'], threads=cfg['threads'],
                                   expected_manifest_sha256=selected['detector_manifest_sha256'])
        if detector.thresholds != selected['detector_thresholds']:
            raise ValueError('Ngưỡng detector khác ngưỡng đã khóa.')
        pieces = io.detection_pieces(segments, detector)
        accepted = accepted_pieces(pieces, detector, event)
        del detector; gc.collect()
        # Từ đây giống hệt lượt 1: bộ trích structured_span_v2 rồi router hybrid.
        import target_field_structured as extractor
        from transformers import AutoTokenizer
        tokenizer = AutoTokenizer.from_pretrained(root / selected['extractor_pretrained'], use_fast=False, local_files_only=True)
        network = extractor.create_model(root / selected['extractor_pretrained'], 0,
                                         torch.load(root / cfg['extractor'] / 'model.pt', map_location='cpu', weights_only=True))
        for i, piece in enumerate(accepted, 1):
            pid = 'E5PRED_' + hashlib.sha256((piece['document_id'] + '|' + piece['segment_id'] + '|' + str(piece['start'])
                                              + '|' + str(piece['end'])).encode()).hexdigest()[:20]
            item = io.extraction_input(piece, pid)
            raw = extractor.infer_raw(network, tokenizer, item, selected['extractor_max_length'], selected['extractor_overlap'])
            prediction = extractor.decode(item, raw, selected['extractor_thresholds'], extractor.LEARNED_FIELDS,
                                          selected['extractor_role_classes'])
            prediction.update(source_text=piece['text'], commune_relevance='1')
            predictions.append(prediction); event(dict(phase='field_extraction', task_id=pid, document_id=piece['document_id']))
            if i % 50 == 0:
                print(json.dumps(dict(phase='field_extraction', done=i, total=len(accepted))), flush=True)
        del network; gc.collect()
        from task_routing_model import Router
        catalog = json.loads((root / 'config/units.json').read_text(encoding='utf-8'))
        encoder = EmbeddingEncoder(root / cfg['embedding']) if cfg['routing_method'] != 'rule' else None
        router = Router(catalog, io.sha(root / 'config/units.json'), encoder, cfg['similarity_threshold'],
                        cfg['similarity_margin'], cfg['hybrid_alpha'])
        for prediction in predictions:
            prediction.update(router.predict(prediction['task_text'], cfg['routing_as_of'], cfg['routing_method']))
            event(dict(phase='routing', task_id=prediction['task_id'], pred_unit=prediction['pred_unit'], abstain=prediction['abstain']))
    io.check(selected['source_hashes'], root)
    ids = [p['task_id'] for p in predictions]
    if len(set(ids)) != len(ids):
        raise ValueError('Trùng prediction ID.')
    by_id = {s['segment_id']: s for s in segments}
    import prepare_e5_coverage_packet as provenance
    for prediction in predictions:
        for field, refs in prediction['evidence'].items():
            if provenance.literal(refs, by_id, prediction['document_id']) != prediction[field]:
                raise ValueError('Field khác nguồn mới trích xuất.')
    io.write(output / 'predictions.json', predictions)
    hashes = dict(selected['source_hashes']); hashes[str(lock_path.relative_to(root))] = io.sha(lock_path)
    hashes[str((output / 'source_segments.json').relative_to(root))] = io.sha(output / 'source_segments.json')
    manifest = dict(status='complete', synthetic=False, prediction_scope='E5_RAW_DOCUMENTS_END_TO_END', run_scope=SCOPE,
                    input_kind='raw_documents', method='phobert_groupcv_detector_structured_fields_' + cfg['routing_method'],
                    gold_used_for_prediction=False, source_hashes=hashes, log_path=str(log_path.relative_to(root)),
                    log_sha256=io.sha(log_path), prediction_count=len(predictions),
                    predictions_sha256=io.sha(output / 'predictions.json'),
                    document_ids=[d['document_id'] for d in selected['documents']],
                    source_segments_path=str((output / 'source_segments.json').relative_to(root)),
                    source_segments_sha256=io.sha(output / 'source_segments.json'), page_count=len(page_rows),
                    OCR_pages=sum(p['method'] == 'ocr' for p in page_rows), detection_pieces=len(pieces),
                    accepted_pieces=len(accepted), detector_checkpoint=cfg['detector'],
                    detector_thresholds=selected['detector_thresholds'], previous_run=selected['previous_run'],
                    changed_from_previous=selected['changed_from_previous'],
                    task_boundary_method='raw_block_semicolon_and_token_limit_split_then_learned_detection_not_gold_quote',
                    documents_previously_evaluated=True, independent_test=False, metric_created=False,
                    selection_lock_sha256=io.sha(lock_path))
    io.write(output / 'prediction_manifest.json', manifest)
    io.write(output / 'completion.json', dict(status='complete', gold_used_for_prediction=False, training_started=False,
             outputs={p.name: io.sha(p) for p in output.iterdir() if p.is_file()}))
    print(json.dumps(dict(completed=str(output.relative_to(root)), predictions=len(predictions), pages=len(page_rows),
                          detection_pieces=len(pieces))), flush=True)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='action', required=True)
    a = sub.add_parser('lock'); a.add_argument('--config', type=Path, default=ROOT / 'config/e5_pipeline_v2.json')
    a.add_argument('--output', type=Path, required=True)
    a = sub.add_parser('run'); a.add_argument('--lock', type=Path, required=True); a.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.action == 'lock':
        lock(args.config, args.output); print('LOCKED ' + str(Path(args.output) / 'selection_lock.json'))
    else:
        run(args.lock, args.output)


if __name__ == '__main__':
    main()
