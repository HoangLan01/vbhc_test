"""Chấm lại DEV cùng quote oracle; đối chiếu checkpoint target với luật và OTA, không đọc holdout."""
import argparse
import json
import sys
from pathlib import Path

import torch
from transformers import AutoTokenizer

import target_field_packet as packet
import target_field_model as model_code
import task_extraction_model as external
from evaluate_task_gold import normalize, FIELDS as RECORD_FIELDS

ROOT = Path(__file__).resolve().parents[1]


def write(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)


def metrics(rows, predictions):
    if len(rows) != len(predictions) or any(r['task_id'] != p['task_id'] for r,p in zip(rows,predictions)):
        raise ValueError('DEV predictions thiếu/thừa hoặc sai ID/thứ tự.')
    fields = {field: model_code.score_field(rows, predictions, field) for field in model_code.LEARNED_FIELDS}
    exact = sum(all(normalize(row['fields'][field]) == normalize(pred[field]) for field in RECORD_FIELDS)
                for row,pred in zip(rows,predictions))
    role_positive = [i for i,row in enumerate(rows) if row['fields']['actor_role']]
    return dict(scope='DEVELOPMENT_DEV_WITH_ORACLE_SOURCE_QUOTE_NOT_INDEPENDENT_TEST',
        n=len(rows), fields=fields, record_exact_match_with_oracle_quote=exact/len(rows) if rows else 0,
        record_exact_count=exact,
        actor_role=dict(gold_nonempty=len(role_positive),
            exact_match=sum(r['fields']['actor_role'] == p['actor_role'] for r,p in zip(rows,predictions))/len(rows) if rows else 0,
            exact_match_nonempty=sum(predictions[i]['actor_role'] == rows[i]['fields']['actor_role'] for i in role_positive)/len(role_positive)
                if role_positive else None))


def validate_prediction(row, prediction, segments):
    for field in ['task_text','source_actor','deadline_raw','deliverable']:
        refs = prediction['evidence'].get(field, [])
        if bool(refs) != bool(prediction[field]):
            raise ValueError('Prediction thiếu/thừa span nguyên văn.')
        packet.context_spans(refs, row['context_refs'])
        for ref in refs:
            source = segments[ref['segment_id']]
            if source['document_id'] != row['document_id'] or not 0 <= ref['start'] < ref['end'] <= len(source['segment_text']):
                raise ValueError('Span prediction nằm ngoài nguồn task.')
        if packet.literal(refs,segments) != prediction[field]:
            raise ValueError('Prediction khác chữ nguồn.')
    packet.core.validate_deadline(prediction)


def run(approved, checkpoint, output):
    import importlib
    approved, checkpoint, output = approved.resolve(), checkpoint.resolve(), output.resolve()
    if not output.is_relative_to(ROOT/'results') or output.exists():
        raise ValueError('Output phải mới và nằm trong results.')
    rows, _, _ = packet.load_approved(approved)
    dev = [row for row in rows if row['split'] == 'dev']
    if not dev:
        raise ValueError('DEV rỗng.')
    metadata = packet.core.human.read_json(checkpoint/'target_extractor_manifest.json')
    architecture = metadata.get('architecture', 'bio_v2')
    modules = dict(bio_v2='target_field_model', boundary_joint_v1='target_field_boundary',
                   structured_span_v2='target_field_structured')
    if architecture not in modules:
        raise ValueError('Kiến trúc checkpoint chưa được hỗ trợ.')
    model_code = importlib.import_module(modules[architecture])
    if metadata.get('input_mode')=='quote':
        dev=[model_code.quote_view(row) for row in dev]
    completion = packet.core.human.read_json(checkpoint.parent/'completion.json')
    if metadata['scope'] != 'TARGET_TRAIN_DEV_FIELD_FINETUNE_ORACLE_QUOTE_NOT_E5' or completion.get('status') != 'complete':
        raise ValueError('Cần checkpoint target đã train hoàn tất.')
    if metadata['approved_dataset_manifest_sha256'] != packet.core.human.io.sha256(approved/'approval_manifest.json'):
        raise ValueError('Checkpoint khác bản nhãn approved.')
    packet.verify_hashes(metadata['source_hashes'],ROOT)
    for name, expected in completion['outputs'].items():
        if packet.core.human.io.sha256(checkpoint.parent/name) != expected:
            raise ValueError('Artifact lượt train đã đổi.')
    torch.set_num_threads(4)
    tokenizer = AutoTokenizer.from_pretrained(ROOT/metadata['pretrained'], use_fast=False, local_files_only=True)
    state = torch.load(checkpoint/'model.pt',map_location='cpu',weights_only=True)
    target = model_code.create_model(ROOT/metadata['pretrained'],0,state)
    del state
    predictions = {'target_finetuned': []}
    for row in dev:
        item = model_code.inference_input(row)
        raw = model_code.infer_raw(target,tokenizer,item,metadata['max_length'],metadata['overlap'])
        predictions['target_finetuned'].append(model_code.decode(item,raw,metadata['thresholds'],metadata['learned_fields'],metadata['role_classes']))
    del target
    import gc
    gc.collect()
    teacher = external.Predictor(ROOT/metadata['resumed_from'],ROOT)
    predictions.update(rule_quote=[],OTA_quote=[])
    alignment_errors = 0
    for row in dev:
        quote = row['fields']['source_text']
        values, spans = external.rule_fields(quote)
        refs = external.project_spans(row['evidence']['source_text'],spans,{})
        for field, field_refs in refs.items():
            ranges = packet.context_spans(field_refs,row['context_refs'])
            values[field] = '\n'.join(row['context_text'][a:b] for a,b in ranges)
        predictions['rule_quote'].append(dict(task_id=row['task_id'],document_id=row['document_id'],**values,evidence=refs))
        try:
            values, spans, _ = teacher.predict(quote)
        except ValueError:
            alignment_errors += 1
            values, spans = external.rule_fields(quote)
            values['source_actor'],spans['source_actor'] = '',[]
        # Hai phương pháp cùng trả quote oracle cho task_text; không tính đó
        # là trích ranh giới mới. Baseline OTA/luật chỉ đọc quote, target thêm
        # context + focus; khác biệt đầu vào này phải nêu khi diễn giải kết quả.
        values['task_text'],spans['task_text'] = quote,[[0,len(quote)]]
        refs = external.project_spans(row['evidence']['source_text'],spans,{})
        for field, field_refs in refs.items():
            ranges = packet.context_spans(field_refs,row['context_refs'])
            values[field] = '\n'.join(row['context_text'][a:b] for a,b in ranges)
        predictions['OTA_quote'].append(dict(task_id=row['task_id'],document_id=row['document_id'],**values,evidence=refs))
    segments = {r['segment_id']:r for r in packet.core.human.io.read_csv_rows(approved.parent/'source_segments.csv',True)[1]}
    results = {}
    output.mkdir(parents=True,exist_ok=False)
    for method, values in predictions.items():
        for row,pred in zip(dev,values):
            validate_prediction(row,pred,segments)
        results[method] = metrics(dev,values)
        write(output/(method+'_predictions.json'),values)
        write(output/(method+'_metrics.json'),results[method])
    recomputed = results['target_finetuned']['fields']
    if recomputed != metadata['dev_metrics']:
        raise ValueError('Tái suy luận checkpoint không khớp metric DEV khi chọn; cần kiểm tra.')
    packet.verify_hashes(metadata['source_hashes'],ROOT)
    write(output/'comparison.json',results)
    write(output/'manifest.json',dict(created_utc=packet.core.human.now(),scope='DEV_ONLY_POST_SELECTION_COMPARISON',
        approved_manifest_sha256=packet.core.human.io.sha256(approved/'approval_manifest.json'),
        target_manifest_sha256=packet.core.human.io.sha256(checkpoint/'target_extractor_manifest.json'),
        best_epoch=metadata['best_epoch'],thresholds=metadata['thresholds'],target_holdout_used=False,
        baseline_input='oracle_quote_only',target_input='oracle_quote_only' if metadata.get('input_mode')=='quote' else 'oracle_quote_plus_source_context_and_focus',
        improvements_not_attributable_to_finetuning_alone=True,teacher_alignment_errors=alignment_errors,
        source_hashes=metadata['source_hashes'],code_sha256=packet.core.human.io.sha256(Path(__file__)),
        outputs={p.name:packet.core.human.io.sha256(p) for p in output.iterdir() if p.is_file()}))
    print(json.dumps(results,ensure_ascii=True,indent=2))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--approved',type=Path,required=True)
    parser.add_argument('--checkpoint',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    run(args.approved,args.checkpoint,args.output)


if __name__=='__main__':
    main()
