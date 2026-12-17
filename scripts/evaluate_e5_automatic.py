"""Chấm E5 tự động trên reference đã review; không tạo gold hay giả reviewer người."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import e5_pipeline as io
from e5_matching import tokens
from evaluate_task_gold import normalize,prf,unique
from prepare_e5_coverage_packet import literal

ROOT=io.ROOT
FIELDS=['task_text','source_actor','actor_role','deadline_raw','deadline_iso','deadline_type','deliverable']


def source_index(rows):
    indexed={};locations={}
    for row in rows:
        key=(row['document_id'],row['source_location'])
        if key in locations:raise ValueError('Trùng vị trí source segment.')
        locations[key]=row['segment_text']
        canonical=hashlib.sha256(json.dumps([*key,row['segment_text']],ensure_ascii=False).encode('utf-8')).hexdigest()
        if row['segment_id'] in indexed:raise ValueError('Trùng source segment ID.')
        indexed[row['segment_id']]=dict(row,canonical=canonical)
    return indexed,locations


def task_chars(row,sources):
    evidence=row['evidence'];refs=evidence.get('task_text') or evidence.get('source_text',[])
    if not refs:raise ValueError('Thiếu source span để ghép task tự động.')
    result=set()
    for ref in refs:
        source=sources[ref['segment_id']]
        # Kiểm tọa độ/document/location trước khi dùng offset làm tiêu chí chấm.
        literal([ref],sources,row['document_id'])
        result.update((source['canonical'],i) for i in range(ref['start'],ref['end']))
    return result


def token_f1(a,b):
    x,y=tokens(a),tokens(b);total=sum(x.values())+sum(y.values())
    return 2*sum((x&y).values())/total if total else 0.


def evaluate(gold,predictions,gold_sources,raw_sources,documents,protocol):
    import numpy as np
    from scipy.optimize import linear_sum_assignment
    gd,gl=source_index(gold_sources);pd,pl=source_index(raw_sources)
    if gl!=pl:raise ValueError('Nguồn raw/reference khác vị trí hoặc text: chưa có ánh xạ tọa độ đáng tin để chấm IoU.')
    all_gold=unique(gold,'task_id','Reference');pred=unique(predictions,'task_id','Prediction')
    if {r['document_id'] for r in gold+predictions}-set(documents):raise ValueError('Dữ liệu ngoài tập tài liệu đã chọn.')
    target={k:r for k,r in all_gold.items() if r['commune_relevance']=='1'}
    if any(not r.get('human_fields_confirmed') or not r.get('routing_human_confirmed') or r['routing_status']=='pending' for r in target.values()):
        raise ValueError('Reference chưa có đủ xác nhận trường/phòng.')
    gspan={k:task_chars(r,gd) for k,r in target.items()};pspan={k:task_chars(r,pd) for k,r in pred.items()}
    pairs=[];seen_g=set();seen_p=set()
    for document in documents:
        gs=sorted(k for k,r in target.items() if r['document_id']==document)
        ps=sorted(k for k,r in pred.items() if r['document_id']==document)
        if not gs or not ps:continue
        weights=np.zeros((len(gs)+len(ps),len(gs)+len(ps)));details={}
        for i,gid in enumerate(gs):
            for j,pid in enumerate(ps):
                common=len(gspan[gid]&pspan[pid]);union=len(gspan[gid]|pspan[pid])
                iou=common/union if union else 0.
                tf1=token_f1(target[gid]['task_text'],pred[pid]['task_text'])
                if iou>=protocol['source_span_iou_min'] and tf1>=protocol['task_token_f1_min']:
                    weights[i,j]=protocol['assignment_source_weight']*iou+protocol['assignment_token_weight']*tf1
                    details[i,j]=(iou,tf1)
        ii,jj=linear_sum_assignment(-weights)
        for i,j in zip(ii,jj):
            if (i,j) not in details:continue
            gid,pid=gs[i],ps[j];g,p=target[gid],pred[pid];iou,tf1=details[i,j]
            equal={field:normalize(g.get(field,''))==normalize(p.get(field,'')) for field in FIELDS}
            unit_ok=(p.get('pred_unit','')==g.get('gold_unit','') and
                     (bool(g.get('gold_unit')) or bool(p.get('abstain'))))
            strict=all(equal[field] for field in protocol['strict_record_fields']) and unit_ok
            pairs.append(dict(gold_task_id=gid,pred_task_id=pid,document_id=document,source_iou=iou,token_f1=tf1,
                field_exact=equal,unit_correct=bool(unit_ok),strict_record_correct=bool(strict),
                decision_origin='automatic_protocol_not_human_review',human_reviewed=False))
            seen_g.add(gid);seen_p.add(pid)
    tp=len(pairs);strict_tp=sum(r['strict_record_correct'] for r in pairs)
    metrics=dict(scope='E5_AUTOMATIC_EXPLORATORY_ON_REVIEWED_REFERENCE',
        n_documents=len(documents),n_gold=len(target),n_predictions=len(pred),
        task_detection=prf(tp,len(pred)-tp,len(target)-tp),
        strict_complete_record_with_unit=prf(strict_tp,len(pred)-strict_tp,len(target)-strict_tp),
        strict_complete_record_definition=protocol['strict_record_fields']+['gold_unit'],
        full_prediction_inventory_preserved=True,independent_test=False,
        matching_human_review_required=False,human_matching_reviews_created=0,reference_modified=False)
    # Field P/R/F1 tính cả output thừa và gold bỏ sót; không lấy ô trống làm TP.
    fields={}
    for field in FIELDS+['gold_unit']:
        correct=fp=fn=0
        for pair in pairs:
            g,p=target[pair['gold_task_id']],pred[pair['pred_task_id']]
            expected=g.get(field,'');actual=p.get('pred_unit' if field=='gold_unit' else field,'')
            equal=normalize(expected)==normalize(actual)
            correct+=bool(expected and actual and equal)
            fp+=bool(actual and (not expected or not equal));fn+=bool(expected and (not actual or not equal))
        fp+=sum(bool(p.get('pred_unit' if field=='gold_unit' else field,'')) for k,p in pred.items() if k not in seen_p)
        fn+=sum(bool(g.get(field,'')) for k,g in target.items() if k not in seen_g)
        fields[field]=dict(gold_nonempty=sum(bool(g.get(field,'')) for g in target.values()),
            predicted_nonempty=sum(bool(p.get('pred_unit' if field=='gold_unit' else field,'')) for p in pred.values()),**prf(correct,fp,fn))
    metrics['end_to_end_field_value_metrics']=fields
    unmatched_gold=[k for k in target if k not in seen_g];unmatched_pred=[k for k in pred if k not in seen_p]
    assert len(seen_g)==len(seen_p)==len(pairs)
    assert len(seen_g)+len(unmatched_gold)==len(target) and len(seen_p)+len(unmatched_pred)==len(pred)
    return metrics,pairs,unmatched_gold,unmatched_pred


def run(reference,run_folder,output,protocol_path,root=ROOT):
    root=Path(root).resolve();reference=Path(reference).resolve();run_folder=Path(run_folder).resolve();output=Path(output).resolve()
    if not output.is_relative_to(root/'results') or output.exists():raise ValueError('Output phải mới trong results, không ghi đè.')
    protocol=json.loads(Path(protocol_path).read_text(encoding='utf-8'))
    if not 0<protocol['source_span_iou_min']<=1 or not 0<protocol['task_token_f1_min']<=1:raise ValueError('Ngưỡng không hợp lệ.')
    rm=json.loads((reference/'reference_manifest.json').read_text(encoding='utf-8'))
    pm=json.loads((run_folder/'prediction_manifest.json').read_text(encoding='utf-8'))
    if (pm['status']!='complete' or pm['input_kind']!='raw_documents' or pm['gold_used_for_prediction'] is not False
            or set(rm['document_ids'])!=set(pm['document_ids'])):raise ValueError('Cần đủ tài liệu gốc và không dùng gold làm prediction input.')
    if io.sha(reference/'tasks_REVIEWED_REFERENCE.json')!=rm['tasks_sha256'] or io.sha(run_folder/'predictions.json')!=pm['predictions_sha256']:
        raise ValueError('Reference/prediction đã đổi.')
    io.check(rm['source_hashes'],root);io.check(pm['source_hashes'],root)
    completion=json.loads((run_folder/'completion.json').read_text(encoding='utf-8'))
    for name,digest in completion['outputs'].items():
        if Path(name).name!=name or io.sha(run_folder/name)!=digest:raise ValueError('Artifact suy luận đã đổi.')
    sources=[root/name for name in rm['source_hashes'] if Path(name).name=='source_segments.csv']
    if len(sources)!=1:raise ValueError('Không xác định được snapshot nguồn reference duy nhất.')
    with sources[0].open(encoding='utf-8-sig',newline='') as f:gold_sources=list(csv.DictReader(f))
    raw_path=(root/pm['source_segments_path']).resolve()
    if (not raw_path.is_relative_to(root/'results') or io.sha(raw_path)!=pm['source_segments_sha256']
            or pm['source_hashes'].get(str(raw_path.relative_to(root)))!=pm['source_segments_sha256']):raise ValueError('Raw snapshot thiếu binding.')
    raw_sources=json.loads(raw_path.read_text(encoding='utf-8'))
    gold=json.loads((reference/'tasks_REVIEWED_REFERENCE.json').read_text(encoding='utf-8'))
    predictions=json.loads((run_folder/'predictions.json').read_text(encoding='utf-8'))
    if len(predictions)!=pm['prediction_count']:raise ValueError('Inventory prediction không đủ.')
    output.mkdir(parents=True,exist_ok=False)
    # Đóng băng giao thức trước khi tính bất kỳ điểm số nào; không sweep ngưỡng.
    locked=dict(protocol,reference_manifest_sha256=io.sha(reference/'reference_manifest.json'),
        prediction_manifest_sha256=io.sha(run_folder/'prediction_manifest.json'),evaluator_code_sha256=io.sha(__file__))
    io.write(output/'evaluation_protocol_LOCKED.json',locked)
    metrics,pairs,missing,extra=evaluate(gold,predictions,gold_sources,raw_sources,rm['document_ids'],protocol)
    metrics.update(protocol=protocol['protocol'],protocol_sha256=io.sha(output/'evaluation_protocol_LOCKED.json'),
        reference_manifest_sha256=locked['reference_manifest_sha256'],prediction_manifest_sha256=locked['prediction_manifest_sha256'],
        reference_semantic_coverage_confirmed=rm['full_document_coverage_approved'],
        interpretation='Scores conditional on current reviewed reference; full task-inventory completeness is not independently certified.',
        automatic_protocol_defined_after_predictions=True,no_threshold_sweep_performed=True,
        source_coordinate_segments_verified=len(gold_sources))
    io.write(output/'metrics.json',metrics)
    io.write(output/'automatic_pairs.json',pairs)
    io.write(output/'unmatched_inventory.json',dict(gold_task_ids=missing,pred_task_ids=extra))
    with (output/'automatic_matching.csv').open('x',encoding='utf-8-sig',newline='') as f:
        columns=['gold_task_id','pred_task_id','document_id','kind','source_iou','token_f1','strict_record_correct','decision_origin']
        writer=csv.DictWriter(f,fieldnames=columns);writer.writeheader()
        for pair in pairs:writer.writerow({k:pair[k] for k in columns if k in pair}|{'kind':'matched_by_automatic_protocol'})
        gd={r['task_id']:r for r in gold};pd={r['task_id']:r for r in predictions}
        for k in missing:writer.writerow(dict(gold_task_id=k,document_id=gd[k]['document_id'],kind='unmatched_gold_FN',decision_origin='automatic_protocol_not_human_review'))
        for k in extra:writer.writerow(dict(pred_task_id=k,document_id=pd[k]['document_id'],kind='unmatched_prediction_FP',decision_origin='automatic_protocol_not_human_review'))
    io.check(rm['source_hashes'],root);io.check(pm['source_hashes'],root)
    io.write(output/'completion.json',dict(status='complete',training_started=False,human_matching_reviews_created=0,
        outputs={p.name:io.sha(p) for p in output.iterdir() if p.is_file()}))
    print(json.dumps({k:metrics[k] for k in ['n_gold','n_predictions','task_detection','strict_complete_record_with_unit','reference_semantic_coverage_confirmed']},ensure_ascii=True,indent=2))
    return metrics


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference',type=Path,default=ROOT/'data/annotations/e5_references/20261217_routes_confirmed_v1')
    parser.add_argument('--run',type=Path,default=ROOT/'results/e5_pipeline/20261217_frozen_v1')
    parser.add_argument('--protocol',type=Path,default=ROOT/'config/e5_auto_evaluation_v1.json')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();run(args.reference,args.run,args.output,args.protocol)


if __name__=='__main__':main()
