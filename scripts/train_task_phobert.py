"""Fine-tune PhoBERT trên nhãn đích hiện có; chỉ đánh giá DEV."""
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
sys.path.insert(0, str(ROOT/'apps/govdoc/backend'))
from ai_runtime import PAIRS, PHOBERT_REVISION, sha256, segment_words, decode_probabilities, metrics_for_rows
from holdout_guard import assert_development_documents


def read_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def load_train_dev(root=ROOT, approved_train=None):
    gold_path = root/'data/annotations/gold_batch_01_units_approved_v2.csv'
    split_path = root/'data/splits/batch_01_unit_split.csv'
    manifest = json.loads(gold_path.with_suffix('.manifest.json').read_text(encoding='utf-8'))
    split_manifest = json.loads(split_path.with_suffix('.manifest.json').read_text(encoding='utf-8'))
    hashes = dict(gold=sha256(gold_path), split=sha256(split_path))
    if hashes['gold'] != manifest['approved_sha256'] or hashes['split'] != manifest['split_sha256'] or hashes['split'] != split_manifest['split_sha256']:
        raise ValueError('Gold/split không khớp bản đã xác nhận.')
    splits = read_csv(split_path)
    if len({r['document_id'] for r in splits}) != len(splits):
        raise ValueError('Trùng document_id trong split.')
    groups = {}
    for r in splits:
        for key in ('family_id', 'split_group_id'):
            if r.get(key):
                group = key+':'+r[key]
                if group in groups and groups[group] != r['split']:
                    raise ValueError('Nhóm tài liệu bị rò rỉ giữa các split.')
                groups[group] = r['split']
    by_document = {r['document_id']: r['split'] for r in splits}
    assert_development_documents([key for key,value in by_document.items() if value in {'train','dev'}],root)
    result = {'train': [], 'dev': []}
    seen = set()
    # Không tạo dataset/tensor TEST; không đọc nhãn TEST để phát triển mô hình.
    for r in read_csv(gold_path):
        partition = by_document.get(r['document_id'])
        if partition == 'test':
            continue
        if partition not in result or r['annotation_unit_id'] in seen:
            raise ValueError('Unit ngoài split hoặc trùng ID.')
        seen.add(r['annotation_unit_id'])
        if r['label_status'] != 'approved' or (r['task_present'], r['commune_relevance']) not in PAIRS:
            raise ValueError('Nhãn chưa được xác nhận hoặc tổ hợp không hợp lệ.')
        result[partition].append(r)
    if not all(result.values()):
        raise ValueError('TRAIN/DEV rỗng.')
    if approved_train is not None:
        from freeze_refresh_train import check as check_approved
        approved_dir = (root / approved_train).resolve()
        if (not approved_dir.is_relative_to((root / 'data/annotations/research_refresh').resolve())
                or approved_dir.name != 'approved_train_v1'):
            raise ValueError('Chỉ dùng thư mục approved_train_v1 đã khóa trong research_refresh.')
        verified = check_approved(approved_dir.parent, root)
        if verified.get('unsafe_source_changes', verified['current_sources_changed']):
            raise ValueError('Nguồn bộ approved đã đổi; cần kiểm tra trước khi train.')
        approval_path = approved_dir / 'approval_manifest.json'
        approval = json.loads(approval_path.read_text(encoding='utf-8'))
        if approval.get('approved') is not True or approval.get('training_permitted') is not True:
            raise ValueError('Bộ TRAIN chưa được phê duyệt cho huấn luyện.')
        for key, path in [('gold', gold_path), ('split', split_path)]:
            if approval['source_hashes'].get(str(path.relative_to(root))) != hashes[key]:
                raise ValueError('Bộ approved được ghép từ phiên bản gold/split khác.')
        train_path = approved_dir / 'train_combined_units_approved.csv'
        rows = read_csv(train_path)
        if len(rows) != approval['combined_unit_count'] or len({r['annotation_unit_id'] for r in rows}) != len(rows):
            raise ValueError('Bộ TRAIN approved trùng ID hoặc sai số lượng.')
        old = {r['annotation_unit_id']: r for r in result['train']}
        by_id = {r['annotation_unit_id']: r for r in rows}
        if not set(old).issubset(by_id) or any(any(by_id[key].get(f) != v for f, v in row.items()) for key, row in old.items()):
            raise ValueError('Bộ ghép làm đổi hoặc thiếu unit TRAIN cũ.')
        dev_ids = {r['annotation_unit_id'] for r in result['dev']}
        for row in rows:
            if by_document.get(row['document_id']) != 'train' or row['annotation_unit_id'] in dev_ids:
                raise ValueError('Bộ ghép chứa DEV/TEST hoặc tài liệu ngoài TRAIN cũ.')
            if row['label_status'] != 'approved' or (row['task_present'], row['commune_relevance']) not in PAIRS:
                raise ValueError('Bộ ghép còn nhãn chưa approved hoặc không hợp lệ.')
        assert_development_documents([r['document_id'] for r in rows], root)
        result['train'] = rows
        hashes.update(approved_train_manifest=sha256(approval_path),
                      **{'approved_train_' + name: digest for name, digest in approval['output_hashes'].items()})
        if verified.get('verified_reserved_metadata_updates', 0):
            hashes['approved_train_reserved_metadata_transition'] = sha256(
                approved_dir.parent / 'holdout_labels_v1/metadata_sync_manifest.json')
    return result, hashes


def configure_trainable(model, train_layers):
    """Chọn 12 tầng nghĩa là cập nhật cả embedding và toàn bộ classifier."""
    layers = model.roberta.encoder.layer
    if not 1 <= train_layers <= len(layers):
        raise ValueError('Số tầng cần fine-tune không hợp lệ.')
    full = train_layers == len(layers)
    for parameter in model.parameters():
        parameter.requires_grad = full
    for layer in layers[-train_layers:]:
        for parameter in layer.parameters():
            parameter.requires_grad = True
    for parameter in model.classifier.parameters():
        parameter.requires_grad = True
    return full


def train(args):
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    import psutil
    random.seed(args.seed)
    torch.manual_seed(args.seed)
    torch.set_num_threads(args.threads)
    torch.use_deterministic_algorithms(True)
    approved_train = getattr(args, 'approved_train', None)
    data, hashes = load_train_dev(approved_train=approved_train)
    kind = 'smoke_non_research' if args.smoke else ('approved_train_dev' if approved_train is not None else 'target_dev')
    run = ROOT/'results/phobert_detection'/f'{datetime.now(timezone.utc):%Y%m%d_%H%M%S}_{kind}_{uuid.uuid4().hex[:6]}'
    run.mkdir(parents=True, exist_ok=False)
    pretrained = ROOT/'models/pretrained/phobert-base'
    model = AutoModelForSequenceClassification.from_pretrained(pretrained, num_labels=3, local_files_only=True)
    tokenizer = AutoTokenizer.from_pretrained(pretrained, use_fast=False, local_files_only=True)
    full_finetune = configure_trainable(model, args.train_layers)
    if args.smoke:
        data = {k:v[:4] for k,v in data.items()}
    encoded, truncated = {}, {}
    for split, rows in data.items():
        texts = [segment_words(r['unit_text']) for r in rows]
        all_lengths = [len(tokenizer(t)['input_ids']) for t in texts]
        truncated[split] = sum(n > args.max_length for n in all_lengths)
        encoded[split] = [tokenizer(t, truncation=True, max_length=args.max_length) for t in texts]
    counts = Counter(PAIRS.index((r['task_present'],r['commune_relevance'])) for r in data['train'])
    weights = torch.tensor([len(data['train'])/(3*max(1,counts[i])) for i in range(3)])
    optimizer = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=args.learning_rate, weight_decay=.01, foreach=False)
    metadata = dict(scope='SMOKE_NON_RESEARCH' if args.smoke else 'TARGET_UNIT_DETECTION_DEV_NOT_E3_E4_E5',
        created_utc=datetime.now(timezone.utc).isoformat(), base_model='vinai/phobert-base', base_revision=PHOBERT_REVISION,
        seed=args.seed, epochs=1 if args.smoke else args.epochs, batch_size=args.batch_size,
        max_length=args.max_length, trainable_encoder_layers=args.train_layers, learning_rate=args.learning_rate,
        trainable_parameters=sum(p.numel() for p in model.parameters() if p.requires_grad),
        finetune_scope='full_encoder_embeddings_classifier' if full_finetune else 'last_encoder_layers_classifier',
        optimizer_foreach=False,
        total_parameters=sum(p.numel() for p in model.parameters()), segmentation='underthesea.word_tokenize(format=text)',
        counts={k:len(v) for k,v in data.items()}, truncated_units=truncated, source_hashes=hashes,
        training_dataset='approved_train_refresh' if approved_train is not None else 'legacy_gold_v2',
        approved_train_directory=str((ROOT / approved_train).resolve().relative_to(ROOT)) if approved_train is not None else None,
        label_pairs=PAIRS, thresholds=dict(task=.5, commune_conditional=.5), device='cpu', threads=args.threads,
        packages={p:importlib.metadata.version(p) for p in ['torch','transformers','underthesea']},
        selection='max mean DEV E1 F1 and E2 oracle F1; fixed thresholds', test_used=False,
        code_sha256=sha256(Path(__file__)), runtime_code_sha256=sha256(ROOT/'apps/govdoc/backend/ai_runtime.py'))
    write_json(run/'run_manifest.json', metadata)
    (run/'training_source.py').write_bytes(Path(__file__).read_bytes())
    (run/'runtime_source.py').write_bytes((ROOT/'apps/govdoc/backend/ai_runtime.py').read_bytes())
    print(json.dumps(dict(run=str(run.relative_to(ROOT)), samples=metadata['counts'], trainable_parameters=metadata['trainable_parameters'],
                          available_ram_gb=psutil.virtual_memory().available/2**30)), flush=True)
    started = time.monotonic()
    best = -1
    def batch(split, indices):
        return tokenizer.pad([encoded[split][i] for i in indices], padding=True, return_tensors='pt')
    for epoch in range(metadata['epochs']):
        model.train()
        # Giữ phần encoder đóng băng ở eval để không thêm dropout ngẫu nhiên không cần thiết.
        for layer in model.roberta.encoder.layer[:-args.train_layers]:
            layer.eval()
        indices = list(range(len(data['train'])))
        random.Random(args.seed+epoch).shuffle(indices)
        total_loss = 0
        for step, offset in enumerate(range(0,len(indices),args.batch_size),1):
            selected = indices[offset:offset+args.batch_size]
            labels = torch.tensor([PAIRS.index((data['train'][i]['task_present'],data['train'][i]['commune_relevance'])) for i in selected])
            optimizer.zero_grad(set_to_none=True)
            logits = model(**batch('train',selected)).logits
            loss = torch.nn.functional.cross_entropy(logits,labels,weight=weights)
            loss.backward()
            torch.nn.utils.clip_grad_norm_([p for p in model.parameters() if p.requires_grad],1)
            optimizer.step()
            total_loss += loss.item()*len(selected)
            if step == 1 or step % 20 == 0:
                print(json.dumps(dict(epoch=epoch+1,step=step,elapsed_seconds=round(time.monotonic()-started,1),rss_gb=psutil.Process().memory_info().rss/2**30)),flush=True)
        model.eval()
        predictions=[]
        with torch.inference_mode():
            for i,r in enumerate(data['dev']):
                prob=model(**batch('dev',[i])).logits.softmax(-1)[0].tolist()
                predictions.append(dict(annotation_unit_id=r['annotation_unit_id'],document_id=r['document_id'],
                    gold_task_present=r['task_present'],gold_commune_relevance=r['commune_relevance'],**decode_probabilities(prob)))
        metrics=metrics_for_rows(predictions)
        score=(metrics['E1']['f1']+metrics['E2_oracle']['f1'])/2
        record=dict(epoch=epoch+1,loss=total_loss/len(indices),metrics=metrics,selection_score=score,elapsed_seconds=time.monotonic()-started)
        with (run/'training_log.jsonl').open('a',encoding='utf-8') as stream:
            stream.write(json.dumps(record,ensure_ascii=False)+'\n')
        write_json(run/f'dev_predictions_epoch_{epoch+1}.json',predictions)
        print(json.dumps(record),flush=True)
        if score>best:
            best=score
            checkpoint=run/'checkpoint'
            model.save_pretrained(checkpoint)
            tokenizer.save_pretrained(checkpoint)
            artifacts={p.name:sha256(p) for p in checkpoint.iterdir() if p.is_file() and p.name!='ai_manifest.json'}
            write_json(checkpoint/'ai_manifest.json',dict(**metadata,best_epoch=epoch+1,dev_metrics=metrics,artifact_hashes=artifacts))
            write_json(run/'best_dev_metrics.json',record)
    if load_train_dev(approved_train=approved_train)[1]!=hashes:
        raise ValueError('Nguồn thay đổi trong lúc huấn luyện; không nghiệm thu run.')
    write_json(run/'completion.json',dict(status='complete',elapsed_seconds=time.monotonic()-started,
        checkpoint=str((run/'checkpoint').relative_to(ROOT)),test_used=False,
        outputs={p.name:sha256(p) for p in run.iterdir() if p.is_file()}))
    print('COMPLETED '+str(run.relative_to(ROOT)),flush=True)


def main():
    if hasattr(sys.stdout,'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--smoke',action='store_true')
    p.add_argument('--epochs',type=int,default=3)
    p.add_argument('--batch-size',type=int,default=2)
    p.add_argument('--max-length',type=int,default=128)
    p.add_argument('--train-layers',type=int,default=2)
    p.add_argument('--learning-rate',type=float,default=2e-5)
    p.add_argument('--threads',type=int,default=4)
    p.add_argument('--seed',type=int,default=42)
    p.add_argument('--approved-train',type=Path,help='Thư mục approved_train_v1 để thay TRAIN cũ; DEV giữ nguyên.')
    p.add_argument('--check-data',action='store_true',help='Kiểm tra hash/nhãn và in số lượng, không nạp model hoặc train.')
    args=p.parse_args()
    if not 1<=args.train_layers<=12 or not 8<=args.max_length<=256 or min(args.batch_size,args.epochs,args.threads)<1:
        p.error('Số tầng/độ dài/batch/epoch/thread không hợp lệ.')
    if args.check_data:
        data, hashes = load_train_dev(approved_train=args.approved_train)
        print(json.dumps(dict(counts={k:len(v) for k,v in data.items()},
            train_labels=dict(Counter(r['task_present']+'/'+r['commune_relevance'] for r in data['train'])),
            source_hashes=hashes, training_started=False, test_dataset_loaded=False),ensure_ascii=True,indent=2))
    else:
        train(args)


if __name__=='__main__':
    main()
