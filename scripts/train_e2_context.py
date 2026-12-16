"""E2 binary head có ngữ cảnh; encoder và E1 cố định, không mở TEST."""
import argparse
import csv
import importlib.metadata
import json
import random
import sys
import time
import uuid
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'apps/govdoc/backend'))
from ai_runtime import sha256,segment_words,binary_metric,PhoBERTDetector
from train_task_phobert import load_train_dev,write_json
from e2_context import source_documents,build_context,VERSION

BASE_RUN=ROOT/'results/phobert_detection/20261207_013735_target_dev_8e58f6'


def balanced_accuracy(metric):
    positive=metric['tp']+metric['fn'];negative=metric['tn']+metric['fp']
    return ((metric['tp']/positive if positive else 0)+(metric['tn']/negative if negative else 0))/2


def load_fixed_e1(run,source_hashes):
    completion=json.loads((run/'completion.json').read_text(encoding='utf-8'))
    if completion['status']!='complete':raise ValueError('E1 gốc chưa hoàn tất.')
    for name,h in completion['outputs'].items():
        if sha256(run/name)!=h:raise ValueError('Artifact E1 gốc đã thay đổi.')
    manifest=json.loads((run/'checkpoint/ai_manifest.json').read_text(encoding='utf-8'))
    if manifest['source_hashes']!=source_hashes:raise ValueError('E1 không cùng gold/split.')
    path=run/f'dev_predictions_epoch_{manifest["best_epoch"]}.json'
    rows=json.loads(path.read_text(encoding='utf-8'))
    if len({r['annotation_unit_id'] for r in rows})!=len(rows):raise ValueError('Trùng unit trong prediction E1.')
    return {r['annotation_unit_id']:r for r in rows},sha256(path)


def train(args):
    import numpy as np
    import torch
    import psutil
    random.seed(args.seed);np.random.seed(args.seed);torch.manual_seed(args.seed)
    torch.set_num_threads(4);torch.use_deterministic_algorithms(True)
    data,hashes=load_train_dev()
    old_by_id,e1_prediction_hash=load_fixed_e1(BASE_RUN,hashes)
    full_train_count=len(data['train'])
    data['train']=[r for r in data['train'] if r['task_present']=='1']
    source_path=ROOT/'data/processed/candidate_segments.csv'
    source_hash=sha256(source_path)
    allowed={r['document_id'] for rows in data.values() for r in rows}
    source=source_documents(source_path,allowed)
    context={split:[build_context(r,source[r['document_id']]) for r in rows] for split,rows in data.items()}
    if args.smoke:
        # Bảo đảm smoke có cả hai nhãn; chỉ dùng TRAIN để chọn mẫu này.
        selected=[next(i for i,r in enumerate(data['train']) if r['commune_relevance']==label) for label in ['0','1']]
        data['train']=[data['train'][i] for i in selected]
        context['train']=[context['train'][i] for i in selected]
        data['dev']=data['dev'][:4];context['dev']=context['dev'][:4]
    stamp=f'{datetime.now(timezone.utc):%Y%m%d_%H%M%S}_'+('smoke' if args.smoke else 'dev')+'_'+uuid.uuid4().hex[:6]
    run=ROOT/'results/e2_context'/stamp
    run.mkdir(parents=True,exist_ok=False)
    detector=PhoBERTDetector(BASE_RUN/'checkpoint')
    for parameter in detector.model.parameters():parameter.requires_grad=False
    detector.model.eval()
    base_manifest=detector.manifest
    base_hash=sha256(BASE_RUN/'checkpoint/ai_manifest.json')
    if base_manifest['source_hashes']!=hashes:raise ValueError('E1 không cùng gold/split.')
    feature_data={};truncated={}
    started=time.monotonic()
    for split,rows in context.items():
        features=[];truncated[split]=dict(task=0,context=0)
        with torch.inference_mode():
            for i,row in enumerate(rows):
                embeddings=[]
                for field,key in [('task_text','task'),('context_text','context')]:
                    text=segment_words(row[field])
                    ids=detector.tokenizer(text)['input_ids']
                    truncated[split][key]+=int(len(ids)>128)
                    encoded=detector.tokenizer(text,truncation=True,max_length=128,return_tensors='pt')
                    hidden=detector.model.roberta(**encoded).last_hidden_state
                    # Mean pooling theo attention mask, loại BOS/EOS để không trộn padding.
                    mask=encoded['attention_mask'].clone();mask[:,0]=0
                    mask[0,int(encoded['attention_mask'][0].sum())-1]=0
                    vector=(hidden*mask.unsqueeze(-1)).sum(1)/mask.sum(1).clamp(min=1).unsqueeze(-1)
                    embeddings.append(vector[0].clone())
                features.append(torch.cat(embeddings+[torch.tensor(row['features'])]))
                if (i+1)%20==0:print(json.dumps(dict(stage='encode',split=split,units=i+1,seconds=time.monotonic()-started)),flush=True)
        feature_data[split]=torch.stack(features)
    del detector
    import gc;gc.collect()
    # Chuẩn hóa từ TRAIN duy nhất, không dùng phân bố DEV để fit scaler.
    mean=feature_data['train'].mean(0);std=feature_data['train'].std(0,unbiased=False).clamp(min=.1)
    feature_data={k:(v-mean)/std for k,v in feature_data.items()}
    model=torch.nn.Sequential(torch.nn.Linear(len(mean),128),torch.nn.ReLU(),torch.nn.Dropout(.1),torch.nn.Linear(128,2))
    labels={k:torch.tensor([int(r['commune_relevance']) for r in rows]) for k,rows in data.items()}
    counts=Counter(labels['train'].tolist())
    if set(counts)!={0,1}:raise ValueError('TRAIN E2 thiếu một nhóm.')
    weights=torch.tensor([len(data['train'])/(2*counts[i]) for i in range(2)])
    optimizer=torch.optim.AdamW(model.parameters(),lr=1e-3,weight_decay=.01,foreach=False)
    metadata=dict(scope='SMOKE_NON_RESEARCH' if args.smoke else 'E2_CONTEXT_HEAD_DEV_ONLY_NOT_E5',
        created_utc=datetime.now(timezone.utc).isoformat(),source_hashes=dict(**hashes,candidate_segments=source_hash),
        base_e1_run=str(BASE_RUN.relative_to(ROOT)),base_checkpoint_manifest_sha256=base_hash,
        base_e1_prediction_sha256=e1_prediction_hash,
        base_encoder_frozen=True,base_e1_unchanged=True,context_policy=VERSION,
        context_uses_labels=False,feature_definition='mean pooled frozen PhoBERT current unit + preceding context + 5 source actor mention flags',
        full_train_units=full_train_count,e2_train_units=len(data['train']),train_counts=dict(counts),
        dev_units=len(data['dev']),dev_oracle_units=sum(r['task_present']=='1' for r in data['dev']),
        max_length_each=128,truncation=truncated,head_hidden=128,dropout=.1,seed=args.seed,
        epochs=1 if args.smoke else 20,batch_size=16,learning_rate=.001,threshold=.5,
        selection='DEV E2 balanced accuracy first; E2 F1 as tiebreak; fixed threshold .5',
        cpu_threads=4,packages={p:importlib.metadata.version(p) for p in ['torch','transformers','underthesea']},
        test_used=False,code_sha256=sha256(Path(__file__)),context_code_sha256=sha256(ROOT/'scripts/e2_context.py'))
    write_json(run/'run_manifest.json',metadata)
    (run/'training_source.py').write_bytes(Path(__file__).read_bytes())
    (run/'context_source.py').write_bytes((ROOT/'scripts/e2_context.py').read_bytes())
    # Mapping chỉ chứa vị trí/hash, không lưu toàn văn công vụ vào prediction/log.
    write_json(run/'context_mapping.json',{split:[{k:v for k,v in row.items() if k not in {'task_text','context_text','actor_heading'}} for row in rows] for split,rows in context.items()})
    best=(-1,-1)
    print(json.dumps(dict(run=str(run.relative_to(ROOT)),e2_train_units=len(data['train']),dev_oracle=metadata['dev_oracle_units'],frozen_encoder=True)),flush=True)
    for epoch in range(metadata['epochs']):
        model.train();indices=list(range(len(data['train'])));random.Random(args.seed+epoch).shuffle(indices)
        total=0
        for offset in range(0,len(indices),16):
            batch=indices[offset:offset+16]
            optimizer.zero_grad(set_to_none=True)
            loss=torch.nn.functional.cross_entropy(model(feature_data['train'][batch]),labels['train'][batch],weight=weights)
            loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),1);optimizer.step()
            total+=loss.item()*len(batch)
        model.eval()
        with torch.inference_mode():probs=model(feature_data['dev']).softmax(-1)[:,1].tolist()
        predictions=[]
        for row,p in zip(data['dev'],probs):
            original=old_by_id[row['annotation_unit_id']]
            if original['document_id']!=row['document_id'] or original['gold_task_present']!=row['task_present'] or original['gold_commune_relevance']!=row['commune_relevance']:
                raise ValueError('Identity/nhãn DEV không khớp E1 gốc.')
            predictions.append(dict(annotation_unit_id=row['annotation_unit_id'],document_id=row['document_id'],
                gold_task_present=row['task_present'],gold_commune_relevance=row['commune_relevance'],
                frozen_pred_task_present=original['pred_task_present'],pred_commune_oracle=str(int(p>=.5)),e2_probability=p))
        oracle=[r for r in predictions if r['gold_task_present']=='1']
        metric=binary_metric([int(r['gold_commune_relevance']) for r in oracle],[int(r['pred_commune_oracle']) for r in oracle])
        balanced=balanced_accuracy(metric)
        record=dict(epoch=epoch+1,loss=total/len(indices),E2_oracle=metric,balanced_accuracy=balanced,seconds=time.monotonic()-started)
        with (run/'training_log.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(record)+'\n')
        print(json.dumps(record),flush=True)
        if (balanced,metric['f1'])>best:
            best=(balanced,metric['f1'])
            torch.save(dict(state_dict=model.state_dict(),mean=mean,std=std,input_dim=len(mean),metadata=metadata),run/'e2_head.pt')
            write_json(run/'best_dev_metrics.json',record)
            write_json(run/'dev_predictions.json',predictions)
    if load_train_dev()[1]!=hashes or sha256(source_path)!=source_hash:raise ValueError('Nguồn thay đổi trong lúc chạy.')
    write_json(run/'completion.json',dict(status='complete',test_used=False,e1_unchanged=True,elapsed_seconds=time.monotonic()-started,
        rss_gib=psutil.Process().memory_info().rss/2**30,output_hashes={p.name:sha256(p) for p in run.iterdir() if p.is_file()}))
    print('COMPLETED '+str(run.relative_to(ROOT)),flush=True)


if __name__=='__main__':
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--smoke',action='store_true');parser.add_argument('--seed',type=int,default=42)
    train(parser.parse_args())
