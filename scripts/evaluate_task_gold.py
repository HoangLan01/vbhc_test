"""Chấm E3 oracle/E4 và E5 có ghép cặp người; không tạo điểm khi chưa có gold/prediction."""
import argparse
import json
import sys
import unicodedata
from pathlib import Path

import task_gold_core as review

FIELDS = ['task_text','source_actor','actor_role','deadline_raw','deadline_iso','deadline_type','deliverable']
MATCH_FIELDS = ['task_correct','actor_correct','deadline_correct','deliverable_correct','unit_correct']


def normalize(value):
    return ' '.join(unicodedata.normalize('NFC', str(value or '')).split())


def prf(tp, fp, fn):
    return dict(tp=tp, fp=fp, fn=fn, precision=tp/(tp+fp) if tp+fp else 0,
                recall=tp/(tp+fn) if tp+fn else 0, f1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0)


def unique(rows, key, label):
    result={r[key]:r for r in rows}
    if len(result)!=len(rows) or '' in result:
        raise ValueError(label+' trùng hoặc thiếu ID.')
    return result


def load_gold(folder, root=review.ROOT):
    root,folder=Path(root).resolve(),Path(folder).resolve()
    if not folder.is_relative_to(root/'data/annotations/research_refresh'):
        raise ValueError('Gold task phải nằm trong phiên review nghiên cứu.')
    manifest=review.human.read_json(folder/'approval_manifest.json')
    if not manifest.get('approved') or manifest.get('scope')!='E3_TASK_FIELDS_AND_E4_ROUTING':
        raise ValueError('Cần phiên bản task/routing gold đã được người nghiệm thu.')
    for name,digest in manifest['output_hashes'].items():
        if Path(name).name!=name or review.human.io.sha256(folder/name)!=digest:
            raise ValueError('Gold/snapshot/cấu hình đã đổi.')
    for name,digest in manifest['source_bindings'].items():
        p=(root/name).resolve()
        if not p.is_relative_to(root) or review.human.io.sha256(p)!=digest:
            raise ValueError('Nguồn gold thay đổi.')
    session=folder.parent.parent
    if review.human.io.sha256(session/'manifest.json')!=manifest['source_manifest_sha256']:
        raise ValueError('Manifest nguồn review đã đổi.')
    source=review.human.read_json(session/'manifest.json')
    for name,digest in source['immutable_hashes'].items():
        if Path(name).name!=name or review.human.io.sha256(session/name)!=digest:
            raise ValueError('Snapshot nguồn review đã đổi.')
    rows=review.human.io.read_csv_rows(folder/'tasks_gold.csv',True)[1]
    unique(rows,'task_id','Gold')
    if any(r['label_status']!='approved' or r['field_reviewed']!='1' or r['routing_reviewed']!='1' for r in rows):
        raise ValueError('Còn task/trường/phòng chưa được xác nhận.')
    return rows,manifest,review.human.read_json(folder/'units_config.json')


def evidence(row):
    value=row.get('evidence',row.get('evidence_json',{}))
    return json.loads(value) if isinstance(value,str) else value


def char_span(refs):
    result=set()
    for ref in refs:
        if ref.get('coordinate')!='raw_segment_text' or not isinstance(ref.get('start'),int) or not isinstance(ref.get('end'),int) or not 0<=ref['start']<ref['end']:
            raise ValueError('Span prediction/gold không hợp lệ.')
        result.update((ref['segment_id'],i) for i in range(ref['start'],ref['end']))
    return result


def evaluate_e3(gold, predictions):
    expected=unique(gold,'task_id','Gold');pred=unique(predictions,'task_id','Prediction')
    if set(pred)-set(expected):raise ValueError('E3 oracle không nhận task_id ngoài bộ gold đã khóa.')
    for key,row in pred.items():
        if row['document_id']!=expected[key]['document_id']:raise ValueError('Prediction E3 trộn tài liệu.')
    fields={}
    for field in FIELDS:
        correct=nonempty=correct_nonempty=0;tp=fp=fn=0;span_support=0
        for row in gold:
            p=pred.get(row['task_id']);ok=bool(p is not None and normalize(row.get(field))==normalize(p.get(field)))
            correct+=ok
            if normalize(row.get(field)):
                nonempty+=1;correct_nonempty+=ok
            gspan=char_span(evidence(row).get(field,[]))
            pspan=char_span(evidence(p).get(field,[])) if p else set()
            if field=='task_text' and not gspan:
                continue  # Diễn đạt người không có exact span: không giả span hay trừng phạt nó như span thiếu.
            span_support+=bool(gspan);tp+=len(gspan&pspan);fp+=len(pspan-gspan);fn+=len(gspan-pspan)
        fields[field]=dict(n=len(gold),value_exact_match=correct/len(gold) if gold else 0,
            gold_nonempty=nonempty,value_exact_match_nonempty=correct_nonempty/nonempty if nonempty else None,
            character_span_micro=prf(tp,fp,fn),span_gold_records=span_support)
    complete=sum(r['task_id'] in pred and all(normalize(r.get(f))==normalize(pred[r['task_id']].get(f)) for f in FIELDS) for r in gold)
    return dict(scope='E3_ORACLE_GOLD_TASK_ID_ALIGNMENT_NOT_E5',n_gold=len(gold),n_predictions=len(pred),
        missing_predictions=len(gold)-len(pred),fields=fields,record_exact_match=complete/len(gold) if gold else 0)


def evaluate_e4(gold, predictions, unit_ids):
    all_gold=unique(gold,'task_id','Gold');pred=unique(predictions,'task_id','Prediction')
    if set(pred)-set(all_gold):raise ValueError('E4 chỉ nhận task_id gold.')
    for key,p in pred.items():
        if p['document_id']!=all_gold[key]['document_id']:raise ValueError('Prediction E4 trộn tài liệu.')
        if p.get('pred_unit','') not in set(unit_ids)|{''}:raise ValueError('Prediction dùng mã phòng ngoài danh mục.')
        if any(k not in unit_ids for k in p.get('candidates',[])):raise ValueError('Top-k chứa mã phòng không hợp lệ.')
        if p.get('abstain') and p.get('pred_unit'):raise ValueError('Prediction vừa abstain vừa giao phòng.')
    relevant=[r for r in gold if r['commune_relevance']=='1']
    supported=[r for r in relevant if r['routing_status']=='assigned' and r['gold_unit']]
    top1=top2=covered=0;per_unit={}
    for r in supported:
        p=pred.get(r['task_id'],{})
        chosen=p.get('pred_unit','');covered+=bool(chosen);top1+=chosen==r['gold_unit']
        candidates=p.get('candidates',[]) or ([chosen] if chosen else [])
        top2+=r['gold_unit'] in candidates[:2]
    for unit in sorted(unit_ids):
        tp=fp=fn=0
        for r in supported:
            chosen=pred.get(r['task_id'],{}).get('pred_unit','')
            tp+=r['gold_unit']==unit and chosen==unit
            fp+=r['gold_unit']!=unit and chosen==unit
            fn+=r['gold_unit']==unit and chosen!=unit
        per_unit[unit]=dict(gold_support=sum(r['gold_unit']==unit for r in supported),**prf(tp,fp,fn))
    supported_units=[r['f1'] for r in per_unit.values() if r['gold_support']]
    n=len(supported)
    return dict(scope='E4_ORACLE_GOLD_TASKS_NOT_E5',n_relevant_tasks=len(relevant),n_assigned_gold=n,
        gold_abstentions=len(relevant)-n,top1=top1/n if n else None,top2=top2/n if n else None,
        coverage=covered/n if n else None,prediction_abstentions=n-covered,
        macro_f1_all_catalog=sum(r['f1'] for r in per_unit.values())/len(per_unit) if per_unit else None,
        macro_f1_supported_gold_units=sum(supported_units)/len(supported_units) if supported_units else None,per_unit=per_unit)


def evaluate_e5(gold, predictions, matches, covered_documents, evaluated_documents=None):
    # E5 ở đây đo nhiệm vụ thuộc phạm vi cấp xã; mọi output thừa, kể cả task
    # ngoài phạm vi mà pipeline vẫn đưa ra, đều phải có trong inventory prediction.
    gold=[r for r in gold if r['commune_relevance']=='1']
    g=unique(gold,'task_id','Gold');p=unique(predictions,'task_id','Prediction')
    docs={r['document_id'] for r in gold+predictions}
    targets=set(evaluated_documents) if evaluated_documents is not None else docs
    if not docs.issubset(targets):raise ValueError('Prediction/gold chứa tài liệu ngoài phạm vi E5 đã chọn.')
    if not targets.issubset(set(covered_documents)):raise ValueError('Chưa xác nhận đủ trang nguồn, kể cả văn bản âm không có task.')
    seen_g=set();seen_p=set();task_tp=record_tp=0
    for row in matches:
        a,b=row.get('gold_task_id',''),row.get('pred_task_id','')
        if not a and not b:raise ValueError('Hàng ghép rỗng.')
        if a:
            if a not in g or a in seen_g:raise ValueError('Gold ghép sai hoặc nhiều lần.')
            seen_g.add(a)
        if b:
            if b not in p or b in seen_p:raise ValueError('Prediction ghép sai hoặc nhiều lần.')
            seen_p.add(b)
        if a and b:
            if g[a]['document_id']!=p[b]['document_id']:raise ValueError('Không ghép task từ hai văn bản khác nhau.')
            if not row.get('reviewer_id') or not row.get('rationale'):raise ValueError('Cặp E5 cần người kiểm tra và lý do.')
            if any(str(row.get(k,'')) not in {'0','1'} for k in MATCH_FIELDS):raise ValueError('Cặp E5 thiếu nhãn đúng/sai trường.')
            if str(row['unit_correct'])=='1':
                assigned=g[a].get('gold_unit','')
                actual=p[b].get('pred_unit','')
                if actual!=assigned or (not assigned and not p[b].get('abstain',False)):
                    raise ValueError('Nhãn unit_correct=1 không khớp phòng/abstention trong prediction.')
            correct=str(row['task_correct'])=='1';task_tp+=correct
            record_tp+=correct and all(str(row[k])=='1' for k in MATCH_FIELDS)
    if seen_g!=set(g) or seen_p!=set(p):
        raise ValueError('Bảng ghép phải bao phủ mọi gold và mọi prediction, gồm cả FN/FP.')
    return dict(scope='E5_COMMUNE_TASKS_ONE_TO_ONE_WITH_ALL_FALSE_POSITIVES',n_gold=len(g),n_predictions=len(p),
        evaluated_documents=sorted(targets),
        task_detection=prf(task_tp,len(p)-task_tp,len(g)-task_tp),
        complete_record_with_unit=prf(record_tp,len(p)-record_tp,len(g)-record_tp),
        full_prediction_inventory_required=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('experiment',choices=['E3','E4','E5'])
    parser.add_argument('--gold',type=Path,required=True,help='Thư mục phiên bản approved xuất từ review_task_gold.py')
    parser.add_argument('--predictions',type=Path,required=True,help='JSON array prediction thật, không dùng bản gold làm prediction')
    parser.add_argument('--prediction-manifest',type=Path,required=True,
                        help='Manifest lượt suy luận thật: predictions_sha256, method, source/model/config hashes và log')
    parser.add_argument('--matches',type=Path,help='CSV người ghép cặp E5, gồm cả FN và FP')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    gold,manifest,cfg=load_gold(args.gold)
    prediction_manifest=review.human.read_json(args.prediction_manifest)
    if (prediction_manifest.get('predictions_sha256')!=review.human.io.sha256(args.predictions)
            or not prediction_manifest.get('method') or not prediction_manifest.get('source_hashes')
            or not prediction_manifest.get('log_path') or prediction_manifest.get('synthetic') is not False
            or prediction_manifest.get('status')!='complete'):
        raise ValueError('Prediction chưa có manifest/log/config của lượt suy luận thực tế.')
    scopes={'E3':'E3_ORACLE_GOLD_TASK_ALIGNMENT','E4':'E4_ORACLE_GOLD_TASK_ROUTING','E5':'E5_RAW_DOCUMENTS_END_TO_END'}
    if prediction_manifest.get('prediction_scope')!=scopes[args.experiment]:
        raise ValueError('Phạm vi prediction không khớp thí nghiệm; oracle không được dùng như E5.')
    if args.experiment=='E5' and (prediction_manifest.get('input_kind')!='raw_documents'
            or prediction_manifest.get('gold_used_for_prediction') is not False
            or set(prediction_manifest.get('document_ids',[]))!=set(manifest['document_ids'])):
        raise ValueError('E5 cần lượt suy luận từ đủ tài liệu gốc, không dùng gold làm đầu vào.')
    for name,digest in prediction_manifest['source_hashes'].items():
        source=(review.ROOT/name).resolve()
        if not source.is_relative_to(review.ROOT) or review.human.io.sha256(source)!=digest:
            raise ValueError('Nguồn/model/config của prediction khác manifest.')
    log=(review.ROOT/prediction_manifest['log_path']).resolve()
    if not log.is_relative_to(review.ROOT) or not log.is_file():
        raise ValueError('Thiếu log suy luận trong workspace.')
    if prediction_manifest.get('log_sha256')!=review.human.io.sha256(log):
        raise ValueError('Log suy luận không khớp manifest.')
    predictions=review.human.read_json(args.predictions)
    if prediction_manifest.get('prediction_count')!=len(predictions):
        raise ValueError('Inventory prediction chưa đủ như manifest lượt chạy.')
    if args.experiment in {'E3','E5'}:
        if args.experiment=='E5' and prediction_manifest.get('source_segments_path'):
            snapshot=(review.ROOT/prediction_manifest['source_segments_path']).resolve()
            if (not snapshot.is_relative_to(review.ROOT/'results') or
                    review.human.io.sha256(snapshot)!=prediction_manifest.get('source_segments_sha256') or
                    prediction_manifest['source_hashes'].get(str(snapshot.relative_to(review.ROOT)))!=prediction_manifest['source_segments_sha256']):
                raise ValueError('Snapshot nguồn mới của E5 thiếu binding/hash.')
            source=review.human.read_json(snapshot)
        else:
            source=review.human.io.read_csv_rows(args.gold.parent.parent/'source_segments.csv',True)[1]
        by_segment={r['segment_id']:r for r in source}
        for prediction in predictions:
            for refs in evidence(prediction).values():
                for ref in refs:
                    segment=by_segment.get(ref.get('segment_id'))
                    if (not segment or segment['document_id']!=prediction['document_id']
                            or not 0<=ref.get('start',-1)<ref.get('end',-1)<=len(segment['segment_text'])):
                        raise ValueError('Span prediction nằm ngoài nguồn/tài liệu đã khóa.')
    if args.experiment=='E3':result=evaluate_e3(gold,predictions)
    elif args.experiment=='E4':result=evaluate_e4(gold,predictions,{u['unit_id'] for u in cfg['units']})
    else:
        if not args.matches:parser.error('E5 cần --matches có người xác nhận và bao phủ toàn bộ output.')
        covered=[k for k,v in manifest['document_checks'].items() if v.get('all_source_pages_checked')]
        result=evaluate_e5(gold,predictions,review.human.io.read_csv_rows(args.matches,True)[1],covered,manifest['document_ids'])
    if args.output.exists():raise ValueError('Không ghi đè kết quả đã có.')
    if review.human.io.sha256(args.predictions)!=prediction_manifest['predictions_sha256']:
        raise ValueError('Prediction thay đổi trong lúc chấm.')
    result.update(gold_manifest_sha256=review.human.io.sha256(args.gold/'approval_manifest.json'),
        predictions_sha256=review.human.io.sha256(args.predictions),created_utc=review.human.now(),
        prediction_manifest_sha256=review.human.io.sha256(args.prediction_manifest),
        annotation_protocol=manifest['annotation_protocol'])
    if args.matches:result['matches_sha256']=review.human.io.sha256(args.matches)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('x',encoding='utf-8') as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
    print(json.dumps(result,ensure_ascii=True,indent=2))


if __name__=='__main__':main()
