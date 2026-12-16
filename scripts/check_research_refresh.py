"""Kiểm tra lô refresh, tạo biểu review và giữ riêng ứng viên holdout; không duyệt gold."""
import argparse
import json
from pathlib import Path

from prepare_research_refresh import ROOT,INPUTS,REQUIRED,read,sha,csv_new,json_new,operational_exposures

RESERVATION='data/splits/research_refresh_holdout_reservation.json'
CONTEXT_FIELDS=['document_id','annotation_unit_id','source_locations','member_segment_ids','unit_text']
METADATA_FIELDS=['document_id','filename','file_sha256','family_id','family_suggestions','doc_date','date_suggestion',
                 'date_suggestion_source','doc_type','source_url_or_archive','permission_basis','access_level','anonymized',
                 'reviewer_id','review_status','review_notes','research_status']


def metadata_gui_row(document,holdout,existing=None,current=None):
    """Tái dùng giá trị đã điền; không tự áp dụng hoặc duyệt metadata."""
    existing=existing or {};current=current or {}
    for values in [existing,current]:
        if values and any(values.get(k,'')!=document.get(k,'') for k in ['document_id','filename','file_sha256']):
            raise ValueError('Biểu metadata không cùng identity/hash nguồn.')
    item=dict.fromkeys(METADATA_FIELDS,'')
    for key in ['document_id','filename','file_sha256','doc_type',*REQUIRED]:
        # Giá trị người dùng đã sửa trong biểu hiện hành được ưu tiên; chỉ bổ sung ô trống.
        item[key]=current.get(key,'').strip() or existing.get(key,'').strip() or document.get(key,'')
    for key in ['date_suggestion','date_suggestion_source']:
        item[key]=current.get(key,'').strip() or existing.get(key,'').strip()
    item.update(family_suggestions=current.get('family_suggestions','') or holdout['proposed_group_id']+' (nhóm đề xuất, chưa xác nhận)',
                reviewer_id=current.get('reviewer_id',''),review_notes=current.get('review_notes',''),
                review_status=current.get('review_status','needs_review') or 'needs_review',
                research_status='RESERVED_HOLDOUT_METADATA_REVIEW_NOT_GOLD')
    return item


def validate_batch(batch,root=ROOT):
    root=Path(root).resolve();batch=Path(batch).resolve()
    if not batch.is_relative_to(root/'data/annotations/research_refresh'):raise ValueError('Lô nằm ngoài thư mục chuẩn bị.')
    manifest=json.loads((batch/'preparation_manifest.json').read_text(encoding='utf-8'))
    from review_manifest_metadata import verified_reserved_metadata_update
    for key,digest in manifest['source_hashes'].items():
        if sha(root/manifest['source_paths'][key])!=digest:
            if key!='documents' or not verified_reserved_metadata_update(root,digest):
                raise ValueError('Nguồn chuẩn bị đã đổi: '+key)
    metadata_prepared=verified_reserved_metadata_update(root,manifest['source_hashes']['documents'])
    for name,digest in manifest['output_hashes'].items():
        if sha(batch/name)!=digest:raise ValueError('Output chuẩn bị đã đổi: '+name)
    a,b=read(batch/'train_review_A.csv'),read(batch/'train_review_B.csv')
    if a!=b:raise ValueError('Hai biểu A/B không cùng tập nhãn trống.')
    for row in a:
        if any(row.get(k,'').strip() for k in ['task_present','commune_relevance','annotator_id','label_status','notes']):
            raise ValueError('Biểu mới đã có nhãn; không tạo lại review từ mẫu đã sửa.')
    if len({r['annotation_unit_id'] for r in a})!=len(a):raise ValueError('Trùng TRAIN unit mới.')
    partition=read(batch/'document_partition_proposal.csv')
    by_doc={r['document_id']:r for r in partition}
    holdout=read(batch/'holdout_metadata_review.csv')
    holdout_docs={r['document_id'] for r in holdout};holdout_groups={r['proposed_group_id'] for r in holdout}
    if holdout_groups!=set(manifest['reserved_groups']):raise ValueError('Tập nhóm holdout không khớp manifest.')
    if any(r['preparation_role']!='reserved_new_holdout' for r in partition if r['proposed_group_id'] in holdout_groups):
        raise ValueError('Một nhóm holdout bị chia sang luồng khác.')
    if {r['document_id'] for r in partition if r['preparation_role']=='reserved_new_holdout'}!=holdout_docs:
        raise ValueError('Danh sách holdout và partition không khớp.')
    if any(r['document_id'] in holdout_docs or by_doc[r['document_id']]['preparation_role']!='legacy_train' for r in a):
        raise ValueError('TRAIN bổ sung chứa văn bản ngoài TRAIN cũ hoặc thuộc holdout.')
    existing=read(root/INPUTS['gold']);pilot=read(root/INPUTS['pilot'])
    old_ids={r['annotation_unit_id'] for r in existing+pilot}
    if old_ids & {r['annotation_unit_id'] for r in a}:raise ValueError('Bắt người dùng gán lại nhãn cũ.')
    reuse=[json.loads(line) for line in (batch/'train_existing_with_context.jsonl').read_text(encoding='utf-8').splitlines()]
    by_gold={r['annotation_unit_id']:r for r in existing}
    for row in reuse:
        original=by_gold[row['annotation_unit_id']]
        if (row['task_text'],row['task_present'],row['commune_relevance'])!=(original['unit_text'],original['task_present'],original['commune_relevance']):
            raise ValueError('Text hoặc nhãn TRAIN gốc đã bị thay đổi.')
    documents={r['document_id']:r for r in read(root/INPUTS['documents'])}
    for row in a+holdout:
        doc=documents[row['document_id']]
        path=(root/doc['filename']).resolve()
        if not path.is_relative_to(root) or not path.is_file() or sha(path)!=doc['file_sha256']:
            raise ValueError('Nguồn lô review thiếu hoặc sai hash.')
    extra,_=operational_exposures(root)
    if {d['file_sha256'] for d in extra}&{documents[k]['file_sha256'] for k in holdout_docs}:
        raise ValueError('Holdout có nguồn đã được phân tích bằng AI.')
    return dict(status='passed',train_forms_blank=True,existing_gold_preserved=True,holdout_train_groups_disjoint=True,
                train_existing_units=len(reuse),train_new_proposals=len(a),reserved_holdout_documents=len(holdout),
                holdout_ready=False,requires_metadata_and_group_review=not metadata_prepared,
                holdout_metadata_synchronized=metadata_prepared,requires_holdout_annotation_and_qc=True)


def prepare_review(batch,root=ROOT):
    root=Path(root).resolve();batch=Path(batch).resolve()
    checked=validate_batch(batch,root)
    lock=root/RESERVATION
    if lock.exists():raise ValueError('Đã có reservation; không ghi đè/chọn lại holdout.')
    holdout=read(batch/'holdout_metadata_review.csv')
    docs={r['document_id']:r for r in read(root/INPUTS['documents'])}
    existing_review_path=root/'data/annotations/manifest_metadata_review.csv'
    existing_review={r['document_id']:r for r in read(existing_review_path)} if existing_review_path.is_file() else {}
    gui=[]
    for row in holdout:
        doc=docs[row['document_id']]
        original=existing_review.get(row['document_id'],{})
        gui.append(metadata_gui_row(doc,row,original))
    csv_new(batch/'holdout_metadata_gui.csv',METADATA_FIELDS,gui)
    # Context cho GUI chỉ có văn bản của lô TRAIN, không có nhãn/heuristic.
    training_docs={r['document_id'] for r in read(batch/'train_review_A.csv')}
    context=[r for r in read(root/INPUTS['units']) if r['document_id'] in training_docs]
    csv_new(batch/'train_context_units.csv',CONTEXT_FIELDS,context)
    active_forms=[]
    for person in ['A','B']:
        name='train_refresh_annotator'+person+'.csv'
        with (batch/name).open('xb') as stream:stream.write((batch/('train_review_'+person+'.csv')).read_bytes())
        active_forms.append(name)
    reservation=dict(status='CANDIDATES_RESERVED_PENDING_METADATA_NOT_FINAL_SPLIT',batch=str(batch.relative_to(root)),
        preparation_manifest_sha256=sha(batch/'preparation_manifest.json'),
        reserved_documents=[dict(document_id=r['document_id'],file_sha256=r['file_sha256'],proposed_group_id=r['proposed_group_id']) for r in holdout],
        required_before_final_holdout=['permission/source/date/access/anonymization review','family/near-duplicate group review',
                                      'annotation and independent QC','final model locked before TEST access'],
        no_training_or_prediction_on_reserved_documents=True)
    json_new(lock,reservation)
    json_new(batch/'review_handoff_manifest.json',dict(validation=checked,reservation=str(lock.relative_to(root)),
        reservation_sha256=sha(lock),additional_outputs={name:sha(batch/name) for name in ['holdout_metadata_gui.csv','train_context_units.csv',*active_forms]},
        code_sha256=sha(Path(__file__))))
    print(json.dumps(dict(output=str(batch.relative_to(root)),**checked),ensure_ascii=True,indent=2))
    return checked


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch',type=Path,required=True)
    parser.add_argument('--prepare-review',action='store_true')
    args=parser.parse_args()
    if args.prepare_review:prepare_review(args.batch)
    else:print(json.dumps(validate_batch(args.batch),ensure_ascii=True,indent=2))
