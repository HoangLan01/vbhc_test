"""Fine-tune field từ checkpoint OTA, chỉ dùng gói target TRAIN/DEV đã được người duyệt."""
import argparse
import json
import random
import sys
import time
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import target_field_packet as packet
import target_field_model as model_code

ROOT = Path(__file__).resolve().parents[1]


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def readiness(rows):
    support = {split: {field: sum(bool(r['fields'][field]) for r in rows if r['split'] == split)
        for field in model_code.LEARNED_FIELDS+['actor_role']} for split in ['train', 'dev']}
    missing = [split+':'+field for split in ['train','dev'] for field in model_code.LEARNED_FIELDS if support[split][field] == 0]
    return dict(tasks_by_split=dict(Counter(r['split'] for r in rows)), positive_field_support=support,
                missing_required_support=missing, coverage_ready=not missing,
                sparse_fields=[split+':'+field for split in ['train','dev'] for field in model_code.LEARNED_FIELDS
                               if support[split][field] < 5])


def load_initial(checkpoint, root=ROOT):
    root, checkpoint = Path(root).resolve(), Path(checkpoint).resolve()
    if not checkpoint.is_relative_to(root):
        raise ValueError('Checkpoint phải nằm trong workspace.')
    metadata = packet.core.human.read_json(checkpoint/'extractor_manifest.json')
    if metadata.get('scope') != 'EXTERNAL_OTA_TRANSFER_PILOT_NOT_TARGET_TRAINING':
        raise ValueError('Cần đúng checkpoint extractor OTA, không dùng classifier E1/E2.')
    for name, expected in metadata['artifact_hashes'].items():
        if Path(name).name != name or packet.core.human.io.sha256(checkpoint/name) != expected:
            raise ValueError('Checkpoint OTA khác hash.')
    # Base model được tải local phải đúng bản đã dùng khi train checkpoint OTA.
    prefix = str(Path(metadata['pretrained']))
    base = {name: expected for name, expected in metadata['source_hashes'].items() if name.startswith(prefix)}
    if not base:
        raise ValueError('Checkpoint thiếu fingerprint pretrained.')
    packet.verify_hashes(base, root)
    return metadata, base


def select_thresholds(gold, cached, grid, supported, roles, model_api=model_code):
    thresholds, metrics = {}, {}
    for field in supported:
        best = None
        for threshold in grid:
            candidates = [model_api.decode(model_api.inference_input(row), raw,
                {f: threshold if f == field else .5 for f in supported}, supported, roles)
                for row, raw in zip(gold, cached)]
            metric = model_api.score_field(gold, candidates, field)
            value = (metric['selection_score'], threshold)
            if best is None or value > best[0]:
                best = value, metric
        thresholds[field], metrics[field] = best[0][1], best[1]
    return thresholds, metrics


def balancing_weights(encoded):
    """Chỉ dùng nhãn TRAIN; tăng trọng số lớp hiếm có chặn trên, không xem DEV/test."""
    import math
    import torch
    spans, presence = [], []
    for h in range(len(model_code.FIELDS)):
        counts = Counter(tag for row in encoded for tag in row['labels'][h] if tag != -100)
        total = sum(counts.values())
        spans.append(torch.tensor([min(5., max(.15, math.sqrt(total/(3*counts[i])))) if counts[i] else 0. for i in range(3)]))
        counts_presence = Counter(row['presence'][h] for row in encoded if row['presence'][h] != -100)
        presence.append(min(4., max(1., math.sqrt(counts_presence[0]/max(1, counts_presence[1])))))
    counts_role = Counter(row['role_label'] for row in encoded if row['role_label'] != -100)
    total = sum(counts_role.values())
    roles = torch.tensor([min(5., math.sqrt(total/(len(counts_role)*counts_role[i]))) if counts_role[i] else 0.
                          for i in range(5)])
    return spans, torch.tensor(presence), roles


def train(args):
    # Gate được thực hiện trước import torch/tạo run/tải checkpoint để nhãn máy
    # tuyệt đối không lọt vào target fine-tune khi người chưa chấp nhận gói.
    approved = args.approved.resolve()
    rows, negatives, approval = packet.load_approved(approved)
    quality = readiness(rows)
    if not quality['coverage_ready']:
        raise ValueError('Thiếu mẫu có nội dung để học/chọn trên TRAIN/DEV: '+', '.join(quality['missing_required_support']))
    if args.epochs < 1 or args.batch_size < 1 or args.max_length < 8 or args.overlap < 0:
        raise ValueError('Tham số huấn luyện không hợp lệ.')
    initial, base_hashes = load_initial(args.checkpoint)
    import torch
    from transformers import AutoTokenizer
    torch.set_num_threads(args.threads)
    torch.manual_seed(args.seed)
    torch.use_deterministic_algorithms(True)
    random.seed(args.seed)
    tokenizer = AutoTokenizer.from_pretrained(ROOT/initial['pretrained'], use_fast=False, local_files_only=True)
    initial_state = torch.load(args.checkpoint/'model.pt', map_location='cpu', weights_only=True)
    model = model_code.create_model(ROOT/initial['pretrained'], args.train_layers, initial_state)
    del initial_state
    data = {split: [r for r in rows if r['split'] == split] for split in ['train','dev']}
    encoded = []
    for row in data['train']:
        for window in model_code.encode(row, tokenizer, args.max_length, args.overlap):
            encoded.append(dict(window, example_id=row['task_id']))
    selected_negative = sorted([r for r in negatives if r['split'] == 'train'],
        key=lambda r: packet.digest([args.seed, r['annotation_unit_id']]))[:len(data['train'])]
    for row in selected_negative:
        for window in model_code.encode(row, tokenizer, args.max_length, args.overlap, negative=True):
            encoded.append(dict(window, example_id=row['annotation_unit_id'], negative_unit=True))
    if not encoded:
        raise ValueError('Không có dữ liệu đã xác nhận căn chỉnh được.')
    role_classes = sorted({rules_role_index(r['fields']['actor_role']) for r in data['train']})
    span_weights, presence_weight, role_weight = balancing_weights(encoded)
    hashes = dict(base_hashes)
    paths = [approved/'approval_manifest.json', approved.parent/'packet_manifest.json', args.checkpoint/'model.pt',
             args.checkpoint/'extractor_manifest.json']
    paths += list(approved.iterdir())
    paths += [Path(__file__), ROOT/'scripts/target_field_model.py', ROOT/'scripts/target_field_packet.py',
              ROOT/'scripts/target_field_rules.py', ROOT/'scripts/task_extraction_model.py']
    hashes.update({str(p.resolve().relative_to(ROOT)): packet.core.human.io.sha256(p) for p in paths if p.is_file()})
    folder = ROOT/'results/target_field_finetune'/f'{datetime.now(timezone.utc):%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:6]}'
    folder.mkdir(parents=True, exist_ok=False)
    metadata = dict(scope='TARGET_TRAIN_DEV_FIELD_FINETUNE_ORACLE_QUOTE_NOT_E5',
        created_utc=packet.core.human.now(), approved_dataset=str(approved.relative_to(ROOT)),
        approved_dataset_manifest_sha256=packet.core.human.io.sha256(approved/'approval_manifest.json'),
        resumed_from=str(args.checkpoint.resolve().relative_to(ROOT)), pretrained=initial['pretrained'],
        source_hashes=hashes, data_quality=quality, train_windows=len(encoded),
        unit_negatives_used_for_training_auxiliary_task_head_only=len(selected_negative),
        heads=model_code.FIELDS, learned_fields=model_code.LEARNED_FIELDS, role_classes=role_classes,
        alignment_modes_by_window=dict(Counter(r['alignment_mode'] for r in encoded)),
        segmentation='underthesea_exact_NFC_mapping_or_logged_raw_whitespace_word_fallback',
        seed=args.seed, epochs=args.epochs, batch_size=args.batch_size, learning_rate=args.learning_rate,
        train_layers=args.train_layers, max_length=args.max_length, overlap=args.overlap,
        presence_threshold_grid=[.35, .5, .65, .8],
        TRAIN_only_balancing=dict(span_class_weights=[w.tolist() for w in span_weights],
                                  presence_positive_weights=presence_weight.tolist(), role_class_weights=role_weight.tolist()),
        selection='mean_DEV_field_score_half_character_span_F1_quarter_nonempty_EM_quarter_absence_accuracy',
        quote_strategy='oracle_source_quote_passthrough_not_claimed_as_task_boundary_extraction',
        target_holdout_used=False, test_used=False, synthetic=False, device='cpu')
    save(folder/'run_manifest.json', metadata)
    save(folder/'training_inventory.json', [dict(example_id=r['example_id'], negative_unit=r.get('negative_unit', False)) for r in encoded])
    for path in [Path(__file__), ROOT/'scripts/target_field_model.py']:
        shutil_copy(path, folder/path.name)
    optimizer = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=args.learning_rate, weight_decay=.01, foreach=False)
    started, best = time.monotonic(), -1.
    print(json.dumps(dict(run=str(folder.relative_to(ROOT)), data_quality=quality, train_windows=len(encoded))), flush=True)
    for epoch in range(args.epochs):
        model.train()
        model.encoder.embeddings.eval()
        for layer in model.encoder.encoder.layer[:len(model.encoder.encoder.layer)-args.train_layers]:
            layer.eval()
        indices = list(range(len(encoded)))
        random.Random(args.seed+epoch).shuffle(indices)
        total_loss = 0.
        for step, offset in enumerate(range(0, len(indices), args.batch_size), 1):
            selected = [encoded[i] for i in indices[offset:offset+args.batch_size]]
            x, labels, presence, roles = model_code.batch(selected, tokenizer)
            optimizer.zero_grad(set_to_none=True)
            loss = model_code.loss(model(**x), labels, presence, roles, span_weights, presence_weight, role_weight)
            loss.backward()
            torch.nn.utils.clip_grad_norm_([p for p in model.parameters() if p.requires_grad], 1.)
            optimizer.step()
            total_loss += loss.item()*len(selected)
            if step == 1 or step % 30 == 0:
                print(json.dumps(dict(epoch=epoch+1, step=step, elapsed_seconds=round(time.monotonic()-started, 1))), flush=True)
        model.eval()
        cached = [model_code.infer_raw(model, tokenizer, model_code.inference_input(row), args.max_length, args.overlap) for row in data['dev']]
        thresholds, metrics = select_thresholds(data['dev'], cached, metadata['presence_threshold_grid'], model_code.LEARNED_FIELDS, role_classes)
        predictions = [model_code.decode(model_code.inference_input(row), raw, thresholds, model_code.LEARNED_FIELDS, role_classes)
                       for row, raw in zip(data['dev'], cached)]
        score = sum(m['selection_score'] for m in metrics.values())/len(metrics)
        from evaluate_task_gold import normalize, FIELDS as RECORD_FIELDS
        role_positive = [i for i, row in enumerate(data['dev']) if row['fields']['actor_role']]
        role_metrics = dict(n=len(data['dev']), gold_nonempty=len(role_positive),
            exact_match=sum(p['actor_role'] == r['fields']['actor_role'] for p,r in zip(predictions,data['dev']))/len(data['dev']),
            exact_match_nonempty=sum(predictions[i]['actor_role'] == data['dev'][i]['fields']['actor_role'] for i in role_positive)/len(role_positive)
                if role_positive else None)
        complete = sum(all(normalize(row['fields'][field]) == normalize(prediction[field]) for field in RECORD_FIELDS)
                       for row,prediction in zip(data['dev'],predictions))
        record = dict(epoch=epoch+1, loss=total_loss/len(indices), selection_score=score,
            thresholds=thresholds, dev_metrics=metrics, dev_role_metrics=role_metrics,
            dev_record_exact_match_with_oracle_quote=complete/len(data['dev']), elapsed_seconds=time.monotonic()-started)
        with (folder/'training_log.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(record, ensure_ascii=False)+'\n')
        save(folder/f'dev_predictions_epoch_{epoch+1}.json', predictions)
        save(folder/f'dev_cached_outputs_epoch_{epoch+1}.json', cached)
        print(json.dumps(record, ensure_ascii=False), flush=True)
        if score > best:
            best = score
            checkpoint = folder/'checkpoint'
            checkpoint.mkdir(exist_ok=True)
            torch.save(model.state_dict(), checkpoint/'model.pt')
            save(checkpoint/'target_extractor_manifest.json', dict(metadata, best_epoch=epoch+1,
                thresholds=thresholds, dev_metrics=metrics, dev_role_metrics=role_metrics,
                dev_record_exact_match_with_oracle_quote=complete/len(data['dev']),
                artifact_hashes={'model.pt': packet.core.human.io.sha256(checkpoint/'model.pt')}))
    packet.load_approved(approved)
    packet.verify_hashes(hashes, ROOT)
    save(folder/'completion.json', dict(status='complete', checkpoint=str(checkpoint.relative_to(ROOT)),
        target_holdout_used=False, test_used=False, synthetic=False,
        outputs={str(p.relative_to(folder)): packet.core.human.io.sha256(p) for p in folder.rglob('*') if p.is_file()}))
    print('COMPLETED '+str(checkpoint.relative_to(ROOT)), flush=True)


def rules_role_index(role):
    from target_field_rules import ROLES
    return ROLES.index(role)


def shutil_copy(source, destination):
    destination.write_bytes(source.read_bytes())


def main():
    for stream in [sys.stdout, sys.stderr]:
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--approved', type=Path, required=True)
    parser.add_argument('--checkpoint', type=Path, default=packet.DEFAULT_CHECKPOINT)
    parser.add_argument('--check-data', action='store_true')
    parser.add_argument('--epochs', type=int, default=5)
    parser.add_argument('--batch-size', type=int, default=4)
    parser.add_argument('--learning-rate', type=float, default=1e-5)
    parser.add_argument('--train-layers', type=int, default=2)
    parser.add_argument('--max-length', type=int, default=192)
    parser.add_argument('--overlap', type=int, default=24)
    parser.add_argument('--seed', type=int, default=43)
    parser.add_argument('--threads', type=int, default=4)
    args = parser.parse_args()
    if args.check_data:
        rows, _, _ = packet.load_approved(args.approved)
        print(json.dumps(dict(approved=True, **readiness(rows)), ensure_ascii=False, indent=2))
    else:
        train(args)


if __name__ == '__main__':
    main()
