"""Huấn luyện thử extractor PhoBERT trên span OTA chiếu đúng PDF native, không dùng holdout."""
import argparse
import hashlib
import json
import random
import sys
import time
import uuid
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import review_manifest_metadata as io
import task_extraction_model as extraction

ROOT = Path(__file__).resolve().parents[1]


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def jsonl(path):
    with path.open(encoding='utf-8') as stream:
        return [json.loads(line) for line in stream if line.strip()]


def external_families(documents, pairs):
    """Cùng hash PDF hoặc cặp OTA giống hệt phải cùng tập; không chia theo cặp."""
    parent = {d['external_document_id']: d['external_document_id'] for d in documents}
    def find(key):
        while parent[key] != key:
            parent[key] = parent[parent[key]]
            key = parent[key]
        return key
    seen = {}
    for key, digest in [(d['external_document_id'], d['pdf_sha256']) for d in documents] + [
            (p['external_document_id'], p['pair_sha256']) for p in pairs]:
        if digest in seen:
            a, b = find(key), find(seen[digest])
            parent[max(a, b)] = min(a, b)
        else:
            seen[digest] = key
    return {key: find(key) for key in parent}


def prepare(args, folder):
    import fitz
    dataset = ROOT / 'data/external/ota/prepared'
    prepared = json.loads((ROOT / 'data/external/prepared_manifest.json').read_text(encoding='utf-8'))['datasets']['ota']
    for key in ['documents', 'pairs']:
        if io.sha256(dataset / ('ota_' + key + '.jsonl')) != prepared[key + '_sha256']:
            raise ValueError('OTA prepared khác hash đã pin.')
    documents, pairs = jsonl(dataset/'ota_documents.jsonl'), jsonl(dataset/'ota_pairs.jsonl')
    families = external_families(documents, pairs)
    by_doc = defaultdict(list)
    for pair in pairs:
        by_doc[pair['external_document_id']].append(pair)
    source_hashes = {str(p.relative_to(ROOT)): io.sha256(p) for p in
        [dataset/'ota_documents.jsonl', dataset/'ota_pairs.jsonl', ROOT/'data/external/prepared_manifest.json']}
    records, skips, inventory = {'train': [], 'dev': []}, Counter(), []
    counts = Counter()
    limits = {'train': args.train_examples, 'dev': args.dev_examples}
    reserved = json.loads((ROOT/'data/splits/research_refresh_holdout_reservation.json').read_text(encoding='utf-8'))['reserved_documents']
    forbidden = {d['file_sha256'] for d in reserved}
    target_splits = io.read_csv_rows(ROOT/'data/splits/batch_01_unit_split.csv', True)[1]
    target_test_ids = {r['document_id'] for r in target_splits if r['split'] == 'test'}
    forbidden |= {r['file_sha256'] for r in io.read_csv_rows(ROOT/'data/processed/documents_manifest.csv', True)[1]
                  if r['document_id'] in target_test_ids}
    source_hashes['data/splits/research_refresh_holdout_reservation.json'] = io.sha256(ROOT/'data/splits/research_refresh_holdout_reservation.json')
    for doc in sorted(documents, key=lambda d: hashlib.sha256(f"{args.seed}|{d['external_document_id']}".encode()).hexdigest()):
        key = doc['external_document_id']
        bucket = int(hashlib.sha256(f"{args.seed}|{families[key]}".encode()).hexdigest(), 16) % 10
        split = 'dev' if bucket == 0 else 'external_test_unused' if bucket == 1 else 'train'
        inventory.append(dict(document_id=key, family_id=families[key], split=split, pdf_sha256=doc['pdf_sha256']))
        if split not in records or len(records[split]) >= limits[split]:
            continue
        if doc['pdf_sha256'] in forbidden:
            skips['reserved_or_target_test_source'] += 1
            continue
        pdf, annotation = ROOT/doc['pdf_path'], ROOT/doc['annotation_path']
        if io.sha256(pdf) != doc['pdf_sha256'] or io.sha256(annotation) != doc['annotation_sha256']:
            raise ValueError('Nguồn OTA khác hash.')
        with fitz.open(pdf) as source:
            text = '\n'.join(page.get_text(sort=True) for page in source)
        source_hashes[str(pdf.relative_to(ROOT))] = doc['pdf_sha256']
        source_hashes[str(annotation.relative_to(ROOT))] = doc['annotation_sha256']
        counts[split] += 1
        for pair in by_doc[key]:
            if len(records[split]) >= limits[split]:
                break
            task_span = extraction.unique_span(text, pair['task'])
            if task_span is None:
                skips['task_not_exact_unique_in_native_pdf'] += 1
                continue
            actors = [extraction.unique_span(text, org) for org in pair['organizations']]
            # Không coi actor không chiếu được là nhãn âm. Chỉ nhận cặp có đủ
            # chủ thể nguyên văn duy nhất; không OCR/đoán hoặc dùng text ghép giả.
            if not actors or any(span is None for span in actors):
                skips['actor_not_exact_unique_in_native_pdf'] += 1
                continue
            a, b = min([task_span[0]] + [s[0] for s in actors]), max([task_span[1]] + [s[1] for s in actors])
            if b - a > 6000:
                skips['pair_context_over_6000_chars'] += 1
                continue
            start, end = max(0, a-160), min(len(text), b+160)
            # Ranh giới context giữ nguyên cả từ, không tự tạo token cụt.
            while start > 0 and not text[start-1].isspace():
                start -= 1
            while end < len(text) and not text[end].isspace():
                end += 1
            records[split].append(dict(example_id=f"{key}:{pair['pair_index']}", document_id=key,
                family_id=families[key], text=text[start:end], source_start=start,
                spans=dict(task_text=[[task_span[0]-start, task_span[1]-start]],
                           source_actor=[[x-start, y-start] for x, y in actors]),
                pair_sha256=pair['pair_sha256'], pdf_sha256=doc['pdf_sha256'],
                research_status='EXTERNAL_NATIVE_EXACT_ALIGNMENT_NOT_TARGET_GOLD'))
    if any(not rows for rows in records.values()):
        raise ValueError('Không đủ span OTA nguyên văn cho TRAIN/DEV; không tạo nhãn giả.')
    if {r['family_id'] for r in records['train']} & {r['family_id'] for r in records['dev']}:
        raise ValueError('Rò nhóm OTA qua train/dev.')
    for split, rows in records.items():
        write(folder / (split + '_examples.json'), rows)
    write(folder/'external_split_inventory.json', inventory)
    return records, dict(source_hashes=source_hashes, scanned_documents=dict(counts), skipped=dict(skips),
        selected_examples={k: len(v) for k, v in records.items()},
        family_rule='union_exact_pdf_hash_or_OTA_pair_hash_then_seeded_document_family_split',
        near_duplicate_external_documents_not_manually_adjudicated=True,
        external_test_used=False, target_gold_used=False)


def run(args):
    import torch
    from transformers import AutoTokenizer
    torch.set_num_threads(args.threads)
    torch.manual_seed(args.seed)
    random.seed(args.seed)
    torch.use_deterministic_algorithms(True)
    if args.epochs < 1 or args.train_examples < 1 or args.dev_examples < 1 or args.batch_size < 1:
        raise ValueError('Số mẫu/epoch/batch phải dương.')
    folder = ROOT/'results/task_extraction'/f'{datetime.now(timezone.utc):%Y%m%d_%H%M%S}_ota_pilot_{uuid.uuid4().hex[:6]}'
    folder.mkdir(parents=True, exist_ok=False)
    print(json.dumps(dict(run=str(folder.relative_to(ROOT)), phase='prepare_external_exact_spans')), flush=True)
    records, preparation = prepare(args, folder)
    pretrained = ROOT/'models/pretrained/phobert-base'
    tokenizer = AutoTokenizer.from_pretrained(pretrained, use_fast=False, local_files_only=True)
    encoded, rejected = {}, Counter()
    for split, rows in records.items():
        encoded[split] = []
        for row in rows:
            try:
                for window in extraction.windows(row['text'], tokenizer, args.max_length, args.overlap, row['spans']):
                    encoded[split].append(dict(window, example_id=row['example_id']))
            except ValueError:
                rejected[split] += 1
        if not encoded[split]:
            raise ValueError('Không có cửa sổ căn chỉnh hợp lệ.')
    model = extraction.create_model(pretrained, args.train_layers)
    hashes = dict(preparation['source_hashes'])
    for path in list(pretrained.rglob('*')) + [Path(__file__), ROOT/'scripts/task_extraction_model.py']:
        if path.is_file():
            hashes[str(path.relative_to(ROOT))] = io.sha256(path)
    metadata = dict(scope='EXTERNAL_OTA_TRANSFER_PILOT_NOT_TARGET_TRAINING', pretrained=str(pretrained.relative_to(ROOT)),
        seed=args.seed, epochs=args.epochs, max_length=args.max_length, overlap=args.overlap,
        learning_rate=args.learning_rate, train_layers=args.train_layers, batch_size=args.batch_size,
        trainable_parameters=sum(p.numel() for p in model.parameters() if p.requires_grad),
        heads=extraction.FIELDS, labels=extraction.TAGS, source_hashes=hashes,
        preparation=preparation, windows={k: len(v) for k, v in encoded.items()}, alignment_rejections=dict(rejected),
        target_TRAIN_DEV_tasks_used=False, target_holdout_used=False, test_used=False,
        deadline_deliverable_method='existing_source_regex_not_learned',
        selection='minimum_external_DEV_token_cross_entropy_fixed_epochs_no_target_tuning',
        segmentation='underthesea_without_token_normalize_NFC_source_mapping_first_subtoken_labels',
        external_transfer_limitations=['native_exact_unique_subset_selection_bias', 'no_target_field_finetuning',
                                       'longest_span_decoding_per_field_not_full_multitask_relation_model'])
    write(folder/'run_manifest.json', metadata)
    write(folder/'encoded_inventory.json', {k: [r['example_id'] for r in v] for k, v in encoded.items()})
    for path in [Path(__file__), ROOT/'scripts/task_extraction_model.py']:
        (folder/path.name).write_bytes(path.read_bytes())
    optimizer = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=args.learning_rate, foreach=False)
    weights = []
    for h in range(2):
        counts = Counter(value for r in encoded['train'] for value in r['labels'][h] if value != -100)
        weights.append(torch.tensor([sum(counts.values())/(3*max(1, counts[i])) for i in range(3)]))
    def batch(rows):
        width = max(len(r['input_ids']) for r in rows)
        return ({k: torch.tensor([r[k] + [tokenizer.pad_token_id if k == 'input_ids' else 0]*(width-len(r[k])) for r in rows])
                 for k in ['input_ids', 'attention_mask']},
                torch.tensor([[tags + [-100]*(width-len(tags)) for tags in r['labels']] for r in rows]))
    def loss_fn(logits, labels):
        return sum(torch.nn.functional.cross_entropy(logits[:, h].reshape(-1, 3), labels[:, h].reshape(-1),
                   weight=weights[h]) for h in range(2))/2
    best, started = float('inf'), time.monotonic()
    for epoch in range(args.epochs):
        model.train()
        # Không vô tình bật dropout ở những tầng encoder đã đóng băng.
        model.encoder.embeddings.eval()
        for layer in model.encoder.encoder.layer[:len(model.encoder.encoder.layer)-args.train_layers]:
            layer.eval()
        indices = list(range(len(encoded['train'])))
        random.Random(args.seed+epoch).shuffle(indices)
        train_loss = 0
        for step, offset in enumerate(range(0, len(indices), args.batch_size), 1):
            rows = [encoded['train'][i] for i in indices[offset:offset+args.batch_size]]
            x, labels = batch(rows)
            optimizer.zero_grad(set_to_none=True)
            loss = loss_fn(model(**x), labels)
            loss.backward()
            torch.nn.utils.clip_grad_norm_([p for p in model.parameters() if p.requires_grad], 1)
            optimizer.step()
            train_loss += loss.item()*len(rows)
            if step == 1 or step % 25 == 0:
                print(json.dumps(dict(epoch=epoch+1, step=step, seconds=round(time.monotonic()-started, 1))), flush=True)
        model.eval()
        dev_loss, predictions = 0, []
        with torch.inference_mode():
            for row in encoded['dev']:
                x, labels = batch([row])
                logits = model(**x)
                dev_loss += loss_fn(logits, labels).item()
                predictions.append(dict(example_id=row['example_id'], positions=row['positions'],
                    predicted_tags=logits[0].argmax(-1).tolist(), gold_tags=row['labels']))
        record = dict(epoch=epoch+1, train_loss=train_loss/len(indices), external_dev_loss=dev_loss/len(encoded['dev']),
                      elapsed_seconds=time.monotonic()-started)
        with (folder/'training_log.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(record)+'\n')
        write(folder/f'external_dev_predictions_epoch_{epoch+1}.json', predictions)
        print(json.dumps(record), flush=True)
        if record['external_dev_loss'] < best:
            best = record['external_dev_loss']
            checkpoint = folder/'checkpoint'
            checkpoint.mkdir(exist_ok=True)
            torch.save(model.state_dict(), checkpoint/'model.pt')
            write(checkpoint/'extractor_manifest.json', dict(metadata, best_epoch=epoch+1,
                external_dev_loss=best, artifact_hashes={'model.pt': io.sha256(checkpoint/'model.pt')}))
    if any(io.sha256(ROOT/name) != digest for name, digest in hashes.items()):
        raise ValueError('Nguồn/code/pretrained đã đổi khi train; không nghiệm thu.')
    write(folder/'completion.json', dict(status='complete', checkpoint=str(checkpoint.relative_to(ROOT)),
        elapsed_seconds=time.monotonic()-started, synthetic=False, target_holdout_used=False,
        outputs={str(p.relative_to(folder)): io.sha256(p) for p in folder.rglob('*') if p.is_file()}))
    print('COMPLETED '+str(checkpoint.relative_to(ROOT)), flush=True)


def main():
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--train-examples', type=int, default=128)
    parser.add_argument('--dev-examples', type=int, default=32)
    parser.add_argument('--epochs', type=int, default=3)
    parser.add_argument('--train-layers', type=int, default=2)
    parser.add_argument('--max-length', type=int, default=192)
    parser.add_argument('--overlap', type=int, default=24)
    parser.add_argument('--batch-size', type=int, default=4)
    parser.add_argument('--learning-rate', type=float, default=2e-5)
    parser.add_argument('--seed', type=int, default=43)
    parser.add_argument('--threads', type=int, default=4)
    run(parser.parse_args())


if __name__ == '__main__':
    main()
