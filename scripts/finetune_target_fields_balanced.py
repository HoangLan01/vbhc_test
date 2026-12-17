"""Lịch học v2: warm-up head, LR riêng, focal loss và lấy mẫu TRAIN có trường dương."""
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
import finetune_target_fields as common

ROOT = Path(__file__).resolve().parents[1]


def focal_loss(output, labels, presence, roles, presence_weight, role_weight):
    import torch
    total = output['spans'].sum()*0
    for h in range(4):
        target = labels[:,h].reshape(-1)
        known = target != -100
        if not known.any():
            continue
        logits = output['spans'][:,h].reshape(-1,3)[known]
        truth = target[known]
        probability = logits.softmax(-1).gather(1,truth.unsqueeze(1)).squeeze(1)
        alpha = torch.where(truth == 0, .25, 1.)
        ce = torch.nn.functional.cross_entropy(logits,truth,reduction='none')
        total += (.2 if h == 0 else 1.)*(alpha*(1-probability).pow(2)*ce).mean()
    known = presence != -100
    losses = torch.nn.functional.binary_cross_entropy_with_logits(output['presence'],presence.clamp_min(0).float(),
        pos_weight=presence_weight,reduction='none')
    total = total/3.2 + .5*(losses[known].mean() if known.any() else total*0)
    known = roles != -100
    if known.any():
        total += .25*torch.nn.functional.cross_entropy(output['role'][known],roles[known],weight=role_weight)
    return total


def optimizer_groups(model, encoder_lr, head_lr, actor_lr=None):
    encoder_ids = {id(p) for p in model.encoder.parameters() if p.requires_grad}
    groups = {'encoder': [], 'old_BIO_heads': [], 'new_heads': [], 'focus': [],'actor_BIO_head':[]}
    for name, parameter in model.named_parameters():
        if id(parameter) in encoder_ids:
            groups['encoder'].append(parameter)
        elif name.startswith('heads.1.') and actor_lr is not None:
            groups['actor_BIO_head'].append(parameter)
        elif name.startswith(('heads.0.', 'heads.1.')):
            groups['old_BIO_heads'].append(parameter)
        elif name.startswith('focus_embedding.'):
            groups['focus'].append(parameter)
        elif parameter.requires_grad:
            groups['new_heads'].append(parameter)
    rates = dict(encoder=encoder_lr, old_BIO_heads=5*encoder_lr, new_heads=head_lr, focus=10*encoder_lr,actor_BIO_head=actor_lr)
    return [dict(params=parameters,lr=rates[name],name=name) for name,parameters in groups.items() if parameters],encoder_ids


def set_stage(model, encoder_ids, warmup):
    model.train()
    for parameter in model.encoder.parameters():
        parameter.requires_grad = not warmup and id(parameter) in encoder_ids
    model.focus_embedding.weight.requires_grad = not warmup
    if warmup:
        model.encoder.eval()
    else:
        model.encoder.embeddings.eval()
        for layer in model.encoder.encoder.layer:
            if not any(p.requires_grad for p in layer.parameters()):
                layer.eval()


def train(args):
    import importlib
    architecture = getattr(args, 'architecture', 'bio_v2')
    modules = dict(bio_v2='target_field_model', boundary_joint_v1='target_field_boundary',
                   structured_span_v2='target_field_structured')
    if architecture not in modules:
        raise ValueError('Kiến trúc chưa được hỗ trợ.')
    model_code = importlib.import_module(modules[architecture])
    boundary_model = architecture != 'bio_v2'
    structured = architecture == 'structured_span_v2'
    approved = args.approved.resolve()
    rows,negative,approval = packet.load_approved(approved)
    quality = common.readiness(rows)
    if not quality['coverage_ready']:
        raise ValueError('Thiếu trường dương TRAIN/DEV: '+','.join(quality['missing_required_support']))
    if getattr(args, 'check_data', False):
        print(json.dumps(dict(quality, architecture=architecture, training_started=False), ensure_ascii=False))
        return
    if not 0 <= args.warmup_epochs < args.epochs or args.batch_size < 1:
        raise ValueError('Số epoch/batch không hợp lệ.')
    initial,hashes = common.load_initial(args.checkpoint)
    import torch
    from transformers import AutoTokenizer
    torch.set_num_threads(args.threads)
    torch.manual_seed(args.seed)
    torch.use_deterministic_algorithms(True)
    random.seed(args.seed)
    tokenizer = AutoTokenizer.from_pretrained(ROOT/initial['pretrained'],use_fast=False,local_files_only=True)
    state = torch.load(args.checkpoint/'model.pt',map_location='cpu',weights_only=True)
    model = model_code.create_model(ROOT/initial['pretrained'],args.train_layers,state)
    del state
    if args.input_mode=='quote':
        rows=[model_code.quote_view(row) for row in rows]
    data = {split:[r for r in rows if r['split']==split] for split in ['train','dev']}
    encoded = []
    for row in data['train']:
        encoded += [dict(w,example_id=row['task_id']) for w in model_code.encode(row,tokenizer,args.max_length,args.overlap)]
    selected_negative = sorted([r for r in negative if r['split']=='train'],key=lambda r:packet.digest([args.seed,r['annotation_unit_id']]))[:len(data['train'])]
    for row in selected_negative:
        encoded += [dict(w,example_id=row['annotation_unit_id'],negative_unit=True)
                    for w in model_code.encode(row,tokenizer,args.max_length,args.overlap,negative=True)]
    sample_weights = [.25 if r.get('negative_unit') else 4. if any(v==1 for v in r['presence'][1:]) else 1. for r in encoded]
    if structured:
        sample_weights = [1.]*len(encoded)
    _,presence_weight,role_weight = common.balancing_weights(encoded)
    if structured:
        presence_weight = torch.ones_like(presence_weight)
    roles = sorted({common.rules_role_index(r['fields']['actor_role']) for r in data['train']})
    groups,encoder_ids = optimizer_groups(model,args.learning_rate,args.head_learning_rate,args.actor_learning_rate)
    optimizer = torch.optim.AdamW(groups,weight_decay=.01,foreach=False)
    paths = list(approved.iterdir())+[approved.parent/'packet_manifest.json',args.checkpoint/'model.pt',args.checkpoint/'extractor_manifest.json']
    paths += [Path(__file__),ROOT/'scripts/finetune_target_fields.py',ROOT/'scripts/target_field_model.py',
              ROOT/'scripts/target_field_packet.py',ROOT/'scripts/target_field_rules.py',ROOT/'scripts/task_extraction_model.py',
              ROOT/'scripts/compare_target_field_dev.py']
    if boundary_model:
        paths.append(ROOT/'scripts/target_field_boundary.py')
    if structured:
        paths.append(ROOT/'scripts/target_field_structured.py')
    hashes.update({str(p.resolve().relative_to(ROOT)):packet.core.human.io.sha256(p) for p in paths if p.is_file()})
    run_root = 'target_field_structured_v2' if structured else 'target_field_boundary_v1' if boundary_model else 'target_field_finetune_v2'
    folder = ROOT/'results'/run_root/f'{datetime.now(timezone.utc):%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:6]}'
    folder.mkdir(parents=True,exist_ok=False)
    metadata = dict(scope='TARGET_TRAIN_DEV_FIELD_FINETUNE_ORACLE_QUOTE_NOT_E5',profile='focal_differential_lr_quote_v3' if args.input_mode=='quote' else 'focal_differential_lr_warmup_v2',
        created_utc=packet.core.human.now(),approved_dataset=str(approved.relative_to(ROOT)),
        approved_dataset_manifest_sha256=packet.core.human.io.sha256(approved/'approval_manifest.json'),
        resumed_from=str(args.checkpoint.resolve().relative_to(ROOT)),pretrained=initial['pretrained'],
        source_hashes=hashes,data_quality=quality,train_windows=len(encoded),
        heads=model_code.FIELDS,learned_fields=model_code.LEARNED_FIELDS,role_classes=roles,input_mode=args.input_mode,
        seed=args.seed,epochs=args.epochs,warmup_epochs=args.warmup_epochs,batch_size=args.batch_size,
        train_layers=args.train_layers,max_length=args.max_length,overlap=args.overlap,
        learning_rates={g['name']:g['lr'] for g in groups},focal_gamma=2.,focal_alpha_O=.25,
        train_window_sampling_weights=dict(has_positive_field=4.,all_fields_absent=1.,auxiliary_negative_unit=.25),
        presence_threshold_grid=[.1,.2,.35,.5,.65,.8],
        presence_positive_weights=presence_weight.tolist(),role_class_weights=role_weight.tolist(),
        alignment_modes_by_window=dict(Counter(r['alignment_mode'] for r in encoded)),
        quote_strategy='oracle_source_quote_passthrough_not_claimed_as_task_boundary_extraction',
        selection='mean_DEV_half_span_F1_quarter_nonempty_EM_quarter_absence_accuracy',
        target_holdout_used=False,test_used=False,synthetic=False,device='cpu')
    metadata['architecture'] = architecture
    if boundary_model:
        metadata.update(profile='residual_BIO_boundary_joint_v1',
            decoder=dict(name='single_B_I_star_vs_all_O_joint_presence', max_span_words=model_code.MAX_SPAN_WORDS,
                         boundary_weight=.5, presence_weight=1., overlap_merge='mean_probabilities_per_raw_word'),
            auxiliary_loss_weights=dict(boundary=.5, BIO_presence_consistency=.1))
    if structured:
        metadata.update(profile='full_span_null_competition_uniform_v2',
            decoder=dict(name='structured_span_posterior_vs_null', max_span_words=model_code.MAX_SPAN_WORDS,
                boundary_weight=1., mean_BIO_weight=model_code.BIO_WEIGHT, candidate_count_correction='minus_log_N',
                overlap_merge='mean_logits', raw_cache='unrounded_logits', calibrated_probability_claimed=False),
            auxiliary_loss_weights=dict(boundary=.5, structured_span=model_code.STRUCTURED_WEIGHT,
                                       BIO_presence_consistency=0.),
            sampling='uniform_shuffle_without_replacement_each_epoch',
            train_window_sampling_weights=dict(has_positive_field=1.,all_fields_absent=1.,auxiliary_negative_unit=1.),
            presence_threshold_grid=model_code.THRESHOLD_GRID,
            structured_supervision=model_code.supervision_summary(encoded))
    common.save(folder/'run_manifest.json',metadata)
    for path in [Path(__file__),ROOT/'scripts/target_field_model.py']:
        (folder/path.name).write_bytes(path.read_bytes())
    if boundary_model:
        (folder/'target_field_boundary.py').write_bytes((ROOT/'scripts/target_field_boundary.py').read_bytes())
    if structured:
        (folder/'target_field_structured.py').write_bytes((ROOT/'scripts/target_field_structured.py').read_bytes())
    common.save(folder/'training_inventory.json',[dict(example_id=r['example_id'],weight=weight,negative_unit=r.get('negative_unit',False))
        for r,weight in zip(encoded,sample_weights)])
    started,best = time.monotonic(),-1.
    print(json.dumps(dict(run=str(folder.relative_to(ROOT)),train_windows=len(encoded),profile=metadata['profile'])),flush=True)
    for epoch in range(args.epochs):
        warmup = epoch < args.warmup_epochs
        set_stage(model,encoder_ids,warmup)
        if structured:
            indices = list(range(len(encoded)))
            random.Random(args.seed+epoch).shuffle(indices)
        else:
            indices = random.Random(args.seed+epoch).choices(range(len(encoded)),weights=sample_weights,k=len(encoded))
        common.save(folder/f'train_draw_indices_epoch_{epoch+1}.json',indices)
        total = 0.
        for step,offset in enumerate(range(0,len(indices),args.batch_size),1):
            selected = [encoded[i] for i in indices[offset:offset+args.batch_size]]
            x,labels,presence,role = model_code.batch(selected,tokenizer)
            optimizer.zero_grad(set_to_none=True)
            objective = model_code.loss if boundary_model else focal_loss
            loss = objective(model(**x),labels,presence,role,presence_weight,role_weight)
            loss.backward()
            torch.nn.utils.clip_grad_norm_([p for p in model.parameters() if p.requires_grad],1.)
            optimizer.step()
            total += loss.item()*len(selected)
            if step==1 or step%40==0:
                print(json.dumps(dict(epoch=epoch+1,stage='head_warmup' if warmup else 'encoder_finetune',step=step,
                    elapsed_seconds=round(time.monotonic()-started,1))),flush=True)
        model.eval()
        cached = [model_code.infer_raw(model,tokenizer,model_code.inference_input(r),args.max_length,args.overlap) for r in data['dev']]
        thresholds,metrics = common.select_thresholds(data['dev'],cached,metadata['presence_threshold_grid'],model_code.LEARNED_FIELDS,roles,model_code)
        predictions = [model_code.decode(model_code.inference_input(r),raw,thresholds,model_code.LEARNED_FIELDS,roles) for r,raw in zip(data['dev'],cached)]
        from compare_target_field_dev import metrics as full_metrics
        full = full_metrics(data['dev'],predictions)
        score = sum(v['selection_score'] for v in metrics.values())/len(metrics)
        record = dict(epoch=epoch+1,stage='head_warmup' if warmup else 'encoder_finetune',loss=total/len(indices),
            selection_score=score,thresholds=thresholds,dev_metrics=metrics,dev_role_metrics=full['actor_role'],
            dev_record_exact_match_with_oracle_quote=full['record_exact_match_with_oracle_quote'],elapsed_seconds=time.monotonic()-started)
        with (folder/'training_log.jsonl').open('a',encoding='utf-8') as stream:
            stream.write(json.dumps(record,ensure_ascii=False)+'\n')
        common.save(folder/f'dev_predictions_epoch_{epoch+1}.json',predictions)
        common.save(folder/f'dev_cached_outputs_epoch_{epoch+1}.json',cached)
        print(json.dumps(record,ensure_ascii=False),flush=True)
        latest = folder/'latest'
        latest.mkdir(exist_ok=True)
        torch.save(model.state_dict(),latest/'model.pt')
        if score>best:
            best=score
            checkpoint=folder/'checkpoint'
            checkpoint.mkdir(exist_ok=True)
            torch.save(model.state_dict(),checkpoint/'model.pt')
            common.save(checkpoint/'target_extractor_manifest.json',dict(metadata,best_epoch=epoch+1,
                thresholds=thresholds,dev_metrics=metrics,dev_role_metrics=full['actor_role'],
                dev_record_exact_match_with_oracle_quote=full['record_exact_match_with_oracle_quote'],
                artifact_hashes={'model.pt':packet.core.human.io.sha256(checkpoint/'model.pt')}))
    packet.load_approved(approved)
    packet.verify_hashes(hashes,ROOT)
    common.save(folder/'completion.json',dict(status='complete',checkpoint=str(checkpoint.relative_to(ROOT)),
        target_holdout_used=False,test_used=False,synthetic=False,
        outputs={str(p.relative_to(folder)):packet.core.human.io.sha256(p) for p in folder.rglob('*') if p.is_file()}))
    print('COMPLETED '+str(checkpoint.relative_to(ROOT)),flush=True)


def main():
    for stream in [sys.stdout,sys.stderr]:
        if hasattr(stream,'reconfigure'):stream.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--approved',type=Path,required=True)
    parser.add_argument('--architecture',choices=['bio_v2','boundary_joint_v1','structured_span_v2'],default='bio_v2')
    parser.add_argument('--check-data',action='store_true',help='Chỉ kiểm nhãn approved; không tải model hoặc train.')
    parser.add_argument('--checkpoint',type=Path,default=packet.DEFAULT_CHECKPOINT)
    parser.add_argument('--epochs',type=int,default=5)
    parser.add_argument('--warmup-epochs',type=int,default=2)
    parser.add_argument('--train-layers',type=int,default=2)
    parser.add_argument('--batch-size',type=int,default=4)
    parser.add_argument('--max-length',type=int,default=192)
    parser.add_argument('--overlap',type=int,default=24)
    parser.add_argument('--learning-rate',type=float,default=1e-5)
    parser.add_argument('--head-learning-rate',type=float,default=1e-3)
    parser.add_argument('--actor-learning-rate',type=float,default=2e-4)
    parser.add_argument('--input-mode',choices=['quote','context'],default='quote')
    parser.add_argument('--seed',type=int,default=43)
    parser.add_argument('--threads',type=int,default=4)
    train(parser.parse_args())


if __name__=='__main__':main()
