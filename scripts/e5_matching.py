"""Đóng băng reference đã review và ghép E5 một-một dạng đề xuất, không tạo metric giả."""
import argparse
import csv
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

import e5_pipeline as pipeline
import evaluate_task_gold as evaluation

ROOT=pipeline.ROOT
MIN_MATCH_SCORE=.25


def reference(output,root=ROOT):
    import e5_coverage_review_core as review
    session=review.Session(root=root)
    if session.progress()['pending']:raise ValueError('Review ngoại lệ chưa đủ.')
    output=Path(output).resolve()
    if not output.is_relative_to(root/'data/annotations/e5_references') or output.exists():raise ValueError('Reference phải mới trong e5_references.')
    expected=session.expected_hash;rows=[]
    for r in session.inherited:
        rows.append(dict(task_id=r['task_id'],document_id=r['document_id'],
            **{k:r.get(k,'') for k in evaluation.FIELDS+['source_text','commune_relevance','gold_unit','routing_status']},
            evidence=evaluation.evidence(r),human_fields_confirmed=True,
            routing_human_confirmed=r['routing_reviewed']=='1',provenance='inherited_approved_61_unchanged'))
    for key,record in session.state['reviews'].items():
        edit=record['edit']
        if edit['action']=='exclude':continue
        session.validate(edit);row=session.row(key);route=edit['routing']
        rows.append(dict(task_id=key,document_id=row['document_id'],**edit['fields'],
            evidence=edit['evidence'],gold_unit=route['gold_unit'],routing_status=route['mode'],
            human_fields_confirmed=True,routing_human_confirmed=route['mode']!='pending',
            reviewer_id=record['reviewer_id'],reviewed_utc=record['updated_utc'],
            provenance='desktop_human_review_kept_new_exception'))
    if len({r['task_id'] for r in rows})!=len(rows):raise ValueError('Trùng task ID khi ghép reference.')
    session.check_sources()
    if pipeline.sha(session.state_path)!=expected:raise ValueError('Review thay đổi trong lúc tạo reference.')
    output.mkdir(parents=True,exist_ok=False);pipeline.write(output/'tasks_REVIEWED_REFERENCE.json',rows)
    manifest=dict(scope='REVIEWED_REFERENCE_NOT_COMPLETE_E5_GOLD_APPROVAL',tasks=len(rows),
        relevant_tasks=sum(r['commune_relevance']=='1' for r in rows),
        routing_pending=[r['task_id'] for r in rows if r['routing_status']=='pending'],
        document_ids=list(session.documents),source_review_state_sha256=expected,
        tasks_sha256=pipeline.sha(output/'tasks_REVIEWED_REFERENCE.json'),
        full_document_coverage_approved=False,gold_originals_modified=False,
        source_hashes={str(p.relative_to(root)):h for p,h in session.bindings.items()})
    pipeline.write(output/'reference_manifest.json',manifest)
    return manifest


def tokens(text):
    return Counter(re.findall(r'\w+',unicodedata.normalize('NFC',text).casefold()))


def pages(row):
    return {m[1] for refs in row.get('evidence',{}).values() for ref in refs
        for m in [re.search(r'page:(\d+)',ref['source_location'])] if m}


def similarity(gold,prediction):
    if gold['document_id']!=prediction['document_id']:return 0.
    a,b=tokens(gold['task_text']),tokens(prediction['task_text'])
    common=sum((a&b).values());size=sum(a.values())+sum(b.values())
    f1=2*common/size if size else 0.
    ga,pb=pages(gold),pages(prediction);union=ga|pb
    page_overlap=len(ga&pb)/len(union) if union else 0.
    return .85*f1+.15*page_overlap


def propose(gold,predictions):
    """Hungarian theo tài liệu; không dùng ID gold làm luật hoặc bỏ output thừa."""
    import numpy as np
    from scipy.optimize import linear_sum_assignment
    gold=[r for r in gold if r['commune_relevance']=='1']
    evaluation.unique(gold,'task_id','Gold');evaluation.unique(predictions,'task_id','Prediction')
    pairs=[];used_g=set();used_p=set()
    for document in sorted({r['document_id'] for r in gold+predictions}):
        g=[r for r in gold if r['document_id']==document];p=[r for r in predictions if r['document_id']==document]
        if not g or not p:continue
        scores=np.array([[similarity(a,b) for b in p] for a in g])
        eligible=np.where(scores>=MIN_MATCH_SCORE,scores,0.)
        # Dummy hàng/cột cho phép cả FN và FP ngay cả khi hai bên có cùng số task.
        padded=np.zeros((len(g)+len(p),len(g)+len(p)));padded[:len(g),:len(p)]=eligible
        ii,jj=linear_sum_assignment(-padded)
        for i,j in zip(ii,jj):
            if i>=len(g) or j>=len(p) or eligible[i,j]<=0:continue
            pairs.append((g[i],p[j],float(scores[i,j])));used_g.add(g[i]['task_id']);used_p.add(p[j]['task_id'])
    result=[]
    for g,p,score in pairs:
        result.append(row(g,p,score))
    result += [row(g,None,0.) for g in gold if g['task_id'] not in used_g]
    result += [row(None,p,0.) for p in predictions if p['task_id'] not in used_p]
    assert_inventory(gold,predictions,result)
    return result


def row(g,p,score):
    flags={name:'' for name in evaluation.MATCH_FIELDS}
    proposed={name:'' for name in evaluation.MATCH_FIELDS}
    if g and p:
        equal=lambda field:evaluation.normalize(g.get(field,''))==evaluation.normalize(p.get(field,''))
        proposed.update(task_correct=str(int(equal('task_text'))),actor_correct=str(int(equal('source_actor'))),
            deadline_correct=str(int(all(equal(f) for f in ['deadline_raw','deadline_iso','deadline_type']))),
            deliverable_correct=str(int(equal('deliverable'))))
        if g['routing_status']!='pending':
            proposed['unit_correct']=str(int(p.get('pred_unit','')==g.get('gold_unit','') and
                (bool(g.get('gold_unit')) or p.get('abstain',False))))
    return dict(gold_task_id=g['task_id'] if g else '',pred_task_id=p['task_id'] if p else '',
        document_id=(g or p)['document_id'],suggested_pair_score=score,
        kind='proposed_pair' if g and p else 'proposed_FN' if g else 'proposed_FP',
        proposed_flags=proposed,**flags,reviewer_id='',rationale='',human_confirmed=False)


def assert_inventory(gold,predictions,matches):
    g=[r['task_id'] for r in gold if r['commune_relevance']=='1'];p=[r['task_id'] for r in predictions]
    a=[r['gold_task_id'] for r in matches if r['gold_task_id']];b=[r['pred_task_id'] for r in matches if r['pred_task_id']]
    if sorted(g)!=sorted(a) or sorted(p)!=sorted(b):raise ValueError('Matching thiếu/thừa/trùng gold hoặc prediction.')
    gd={r['task_id']:r['document_id'] for r in gold};pd={r['task_id']:r['document_id'] for r in predictions}
    for r in matches:
        if r['gold_task_id'] and r['pred_task_id'] and gd[r['gold_task_id']]!=pd[r['pred_task_id']]:raise ValueError('Ghép khác tài liệu.')


def draft(reference_folder,run,output,root=ROOT):
    reference_folder=Path(reference_folder).resolve();run=Path(run).resolve();output=Path(output).resolve()
    if not output.is_relative_to(root/'results') or output.exists():raise ValueError('Output matching phải mới trong results.')
    meta=json.loads((reference_folder/'reference_manifest.json').read_text(encoding='utf-8'))
    if pipeline.sha(reference_folder/'tasks_REVIEWED_REFERENCE.json')!=meta['tasks_sha256']:raise ValueError('Reference đã đổi.')
    pipeline.check(meta['source_hashes'],root)
    manifest=json.loads((run/'prediction_manifest.json').read_text(encoding='utf-8'))
    if (manifest['status']!='complete' or manifest['input_kind']!='raw_documents' or manifest['gold_used_for_prediction'] is not False
            or set(manifest['document_ids'])!=set(meta['document_ids'])):raise ValueError('Không phải pipeline đủ tài liệu gốc.')
    if pipeline.sha(run/'predictions.json')!=manifest['predictions_sha256']:raise ValueError('Prediction đã đổi.')
    pipeline.check(manifest['source_hashes'],root)
    gold=json.loads((reference_folder/'tasks_REVIEWED_REFERENCE.json').read_text(encoding='utf-8'))
    predictions=json.loads((run/'predictions.json').read_text(encoding='utf-8'))
    matches=propose(gold,predictions)
    output.mkdir(parents=True,exist_ok=False);pipeline.write(output/'matches_PENDING.json',matches)
    pipeline.write(output/'gold_reference.json',gold);pipeline.write(output/'predictions.json',predictions)
    with (output/'matches_PENDING.csv').open('x',encoding='utf-8-sig',newline='') as f:
        columns=['gold_task_id','pred_task_id','document_id','kind','suggested_pair_score',*evaluation.MATCH_FIELDS,'reviewer_id','rationale','human_confirmed']
        writer=csv.DictWriter(f,fieldnames=columns);writer.writeheader()
        for r in matches:writer.writerow({k:r[k] for k in columns})
    report=dict(scope='MACHINE_PROPOSED_MATCHING_PENDING_HUMAN_CONFIRMATION_NO_METRICS',
        relevant_gold=sum(r['commune_relevance']=='1' for r in gold),predictions=len(predictions),
        proposed_pairs=sum(r['kind']=='proposed_pair' for r in matches),
        proposed_FN=sum(r['kind']=='proposed_FN' for r in matches),proposed_FP=sum(r['kind']=='proposed_FP' for r in matches),
        matching_threshold=MIN_MATCH_SCORE,score_formula='.85_token_multiset_F1_plus_.15_page_Jaccard',
        reference_manifest_sha256=pipeline.sha(reference_folder/'reference_manifest.json'),
        prediction_manifest_sha256=pipeline.sha(run/'prediction_manifest.json'),
        routing_gold_pending=len(meta['routing_pending']),full_document_coverage_approved=meta['full_document_coverage_approved'],
        E5_metrics_created=False,outputs={p.name:pipeline.sha(p) for p in output.iterdir() if p.is_file()})
    pipeline.write(output/'matching_manifest.json',report);return report


def main():
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='action',required=True)
    a=sub.add_parser('reference');a.add_argument('--output',type=Path,required=True)
    a=sub.add_parser('draft');a.add_argument('--reference',type=Path,required=True);a.add_argument('--run',type=Path,required=True);a.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    result=reference(args.output) if args.action=='reference' else draft(args.reference,args.run,args.output)
    print(json.dumps(result,ensure_ascii=True))


if __name__=='__main__':main()
