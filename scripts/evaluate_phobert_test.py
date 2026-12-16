"""Khóa phương án trước khi mở TEST; đánh giá độc lập, không chỉnh mô hình."""
import argparse
import csv
import json
import sys
import time
import uuid
from datetime import datetime,timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'apps/govdoc/backend'))
from ai_runtime import sha256,PhoBERTDetector,PAIRS,metrics_for_rows,binary_metric

CHECKPOINT='models/task_detector/20261207_011842_target_dev_3234e5'
GOLD='data/annotations/gold_batch_01_units_approved_v2.csv'
SPLIT='data/splits/batch_01_unit_split.csv'
REGISTER='evidence/heldout_test/selection_lock.json'


def read_json(path):return json.loads(path.read_text(encoding='utf-8'))


def write_new_json(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x',encoding='utf-8') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2)


def prepare(root=ROOT):
    """Chỉ đọc manifest và hash, chưa nạp text/nhãn TEST."""
    root=Path(root).resolve()
    if (root/REGISTER).exists():raise ValueError('Đã khóa phương án TEST; không chọn lại model.')
    path=root/CHECKPOINT
    model=read_json(path/'ai_manifest.json')
    if model['scope']!='TARGET_UNIT_DETECTION_DEV_NOT_E3_E4_E5' or model['trainable_encoder_layers']!=2 or model['best_epoch']!=2:
        raise ValueError('Checkpoint khác phương án 2 tầng epoch 2 đã chốt.')
    for name,h in model['artifact_hashes'].items():
        if sha256(path/name)!=h:raise ValueError('Artifact checkpoint không khớp.')
    gold_manifest=read_json((root/GOLD).with_suffix('.manifest.json'))
    split_manifest=read_json((root/SPLIT).with_suffix('.manifest.json'))
    hashes=dict(gold=sha256(root/GOLD),split=sha256(root/SPLIT))
    if (hashes['gold']!=gold_manifest['approved_sha256'] or hashes['split']!=gold_manifest['split_sha256']
        or hashes['split']!=split_manifest['split_sha256'] or model['source_hashes']!=hashes):
        raise ValueError('Gold/split/model không cùng nguồn đã xác nhận.')
    if model['thresholds']!={'task':.5,'commune_conditional':.5}:
        raise ValueError('Ngưỡng không khớp cấu hình đã chốt.')
    identifier=f'{datetime.now(timezone.utc):%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:8]}'
    output=root/'results/heldout_test'/identifier
    plan=dict(evaluation_id=identifier,created_utc=datetime.now(timezone.utc).isoformat(),
        checkpoint=CHECKPOINT,checkpoint_manifest_sha256=sha256(path/'ai_manifest.json'),
        gold=GOLD,split=SPLIT,source_hashes=hashes,max_length=model['max_length'],
        segmentation=model['segmentation'],thresholds=model['thresholds'],
        selection_basis='2-layer epoch 2 chosen before TEST using prior fixed mean DEV E1/E2 F1 criterion',
        allowed_methods=['selected_phobert_2layer_epoch2'],scope='E1_UNIT_AND_E2_ORACLE_NOT_E3_E4_E5',
        test_labels_read_at_preparation=False,output=str(output.relative_to(root)),
        evaluation_code_sha256=sha256(Path(__file__)),runtime_code_sha256=sha256(root/'apps/govdoc/backend/ai_runtime.py'))
    write_new_json(output/'evaluation_plan.json',plan)
    (output/'evaluation_source.py').write_bytes(Path(__file__).read_bytes())
    (output/'runtime_source.py').write_bytes((root/'apps/govdoc/backend/ai_runtime.py').read_bytes())
    write_new_json(root/REGISTER,dict(plan=str((output/'evaluation_plan.json').relative_to(root)),
                                   plan_sha256=sha256(output/'evaluation_plan.json'),
                                   rationale='User authorized fixed selected model final held-out evaluation in conversation.'))
    return plan


def locked_plan(root=ROOT):
    root=Path(root).resolve()
    register=read_json(root/REGISTER)
    plan_path=(root/register['plan']).resolve()
    if not plan_path.is_relative_to(root/'results/heldout_test') or sha256(plan_path)!=register['plan_sha256']:
        raise ValueError('Kế hoạch TEST bị thay đổi.')
    plan=read_json(plan_path)
    for key in ['gold','split']:
        if sha256(root/plan[key])!=plan['source_hashes'][key]:raise ValueError('Gold/split đã thay đổi.')
    if sha256(root/plan['checkpoint']/'ai_manifest.json')!=plan['checkpoint_manifest_sha256']:
        raise ValueError('Checkpoint đã thay đổi sau khi khóa.')
    if sha256(root/'apps/govdoc/backend/ai_runtime.py')!=plan['runtime_code_sha256']:
        raise ValueError('Runtime đã đổi sau khi khóa TEST.')
    if sha256(Path(__file__))!=plan['evaluation_code_sha256']:
        raise ValueError('Mã đánh giá đã đổi sau khi khóa TEST.')
    return plan


def load_test_rows(root,plan):
    root=Path(root)
    with (root/plan['split']).open(encoding='utf-8-sig',newline='') as stream:splits=list(csv.DictReader(stream))
    documents={};groups={}
    for row in splits:
        if row['document_id'] in documents:raise ValueError('Trùng document_id trong split.')
        documents[row['document_id']]=row['split']
        for key in ['family_id','split_group_id']:
            if row.get(key):
                group=key+':'+row[key]
                if group in groups and groups[group]!=row['split']:raise ValueError('Rò rỉ nhóm qua split.')
                groups[group]=row['split']
    selected=[];seen=set()
    with (root/plan['gold']).open(encoding='utf-8-sig',newline='') as stream:
        for row in csv.DictReader(stream):
            if documents.get(row['document_id'])!='test':continue
            if row['annotation_unit_id'] in seen:raise ValueError('Trùng TEST unit.')
            seen.add(row['annotation_unit_id'])
            if row['label_status']!='approved' or (row['task_present'],row['commune_relevance']) not in PAIRS:
                raise ValueError('Nhãn TEST chưa được xác nhận/hợp lệ.')
            selected.append(row)
    if not selected:raise ValueError('TEST rỗng.')
    return selected


def evaluate_predictions(gold,predictions):
    if len(gold)!=len(predictions):raise ValueError('Số dự đoán TEST không khớp.')
    rows=[dict(annotation_unit_id=g['annotation_unit_id'],document_id=g['document_id'],
               gold_task_present=g['task_present'],gold_commune_relevance=g['commune_relevance'],**p)
          for g,p in zip(gold,predictions)]
    metrics=metrics_for_rows(rows)
    metrics['joint_relevant_unit']=binary_metric(
        [int(r['gold_task_present'])*int(r['gold_commune_relevance']) for r in rows],
        [int(r['pred_commune_relevance']) for r in rows])
    return rows,metrics


def run(root=ROOT,detector_factory=PhoBERTDetector):
    root=Path(root).resolve();plan=locked_plan(root)
    output=root/plan['output']
    if (output/'completion.json').exists():raise ValueError('Đã hoàn tất TEST; không chạy lại để chọn model.')
    # Dấu mốc này được ghi trước khi nạp TEST, kể cả nếu có lỗi sau đó.
    if (output/'test_access_started.json').exists():raise ValueError('TEST đã được mở; kiểm tra run hiện có, không tự chạy lại.')
    write_new_json(output/'test_access_started.json',dict(utc=datetime.now(timezone.utc).isoformat(),
                   evaluation_id=plan['evaluation_id'],configuration_locked=True))
    gold=load_test_rows(root,plan)
    detector=detector_factory(root/plan['checkpoint'])
    started=time.monotonic()
    predictions=detector.predict([g['unit_text'] for g in gold])
    rows,metrics=evaluate_predictions(gold,predictions)
    duration=time.monotonic()-started
    if locked_plan(root)!=plan:raise ValueError('Kế hoạch/nguồn thay đổi trong lúc đánh giá.')
    write_new_json(output/'predictions.json',rows)
    write_new_json(output/'metrics.json',dict(split='TEST',scope=plan['scope'],
        unit_count=len(gold),document_count=len({g['document_id'] for g in gold}),
        inference_seconds=duration,model_load_excluded=True,metrics=metrics))
    errors=[r for r in rows if r['gold_task_present']!=r['pred_task_present'] or
            (r['gold_task_present']=='1' and r['gold_commune_relevance']!=r['pred_commune_oracle'])]
    write_new_json(output/'errors.json',errors)
    values=[dict(task=k,split='TEST',**v) for k,v in metrics.items()]
    with (output/'metrics_for_paper.csv').open('x',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(values[0]));writer.writeheader();writer.writerows(values)
    write_new_json(output/'completion.json',dict(status='complete',test_used=True,trained_on_test=False,
        utc=datetime.now(timezone.utc).isoformat(),
        output_hashes={p.name:sha256(p) for p in output.iterdir() if p.is_file()}))
    print(json.dumps(dict(output=plan['output'],metrics=metrics,units=len(gold),documents=len({g['document_id'] for g in gold})),ensure_ascii=True),flush=True)
    return metrics


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['prepare','run'])
    args=parser.parse_args()
    if args.command=='prepare':print(json.dumps(prepare(),ensure_ascii=True,indent=2))
    else:run()
