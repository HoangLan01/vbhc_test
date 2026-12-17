"""Tạo gói ngoại lệ độ phủ E5 từ span nguồn đã rà; không sửa hoặc phê duyệt gold."""
import argparse
import csv
import hashlib
import html
import json
from pathlib import Path
from collections import Counter

import target_field_rules as fields
import task_extraction_model as projection

ROOT=Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_csv(path):
    with Path(path).open(encoding='utf-8-sig',newline='') as stream:
        return list(csv.DictReader(stream))


def literal(refs, segments, document_id):
    values=[]
    for ref in refs:
        source=segments[ref['segment_id']]
        if (source['document_id']!=document_id or ref.get('coordinate')!='raw_segment_text'
                or ref.get('source_location')!=source['source_location']
                or not isinstance(ref['start'],int) or not isinstance(ref['end'],int)
                or not 0<=ref['start']<ref['end']<=len(source['segment_text'])):
            raise ValueError('Span sai tài liệu/tọa độ/nguồn.')
        values.append(source['segment_text'][ref['start']:ref['end']])
    return '\n'.join(values)


def build(spec_path,output,root=ROOT):
    root=Path(root).resolve();spec_path=Path(spec_path).resolve();output=Path(output).resolve()
    if not spec_path.is_relative_to(root) or not output.is_relative_to(root/'data/annotations/e5_coverage_packets'):
        raise ValueError('Spec phải trong workspace, output phải thuộc e5_coverage_packets.')
    if output.exists():raise ValueError('Không ghi đè gói đã có.')
    specification=json.loads(spec_path.read_text(encoding='utf-8-sig'))
    inputs={key:(root/value).resolve() for key,value in specification['inputs'].items()}
    if any(not path.is_relative_to(root) for path in inputs.values()):raise ValueError('Nguồn nằm ngoài workspace.')
    def verify():
        for key,path in inputs.items():
            if sha(path)!=specification['input_hashes'][key]:raise ValueError('Nguồn khác fingerprint: '+key)
    verify()
    documents={r['document_id']:r for r in read_csv(inputs['documents'])}
    segments={r['segment_id']:r for r in read_csv(inputs['segments'])}
    units=read_csv(inputs['units']);gold=read_csv(inputs['gold'])
    approval=json.loads(inputs['gold_manifest'].read_text(encoding='utf-8'))
    if (not approval.get('approved') or approval.get('scope')!='E3_TASK_FIELDS_AND_E4_ROUTING'
            or approval['output_hashes']['tasks_gold.csv']!=sha(inputs['gold'])):
        raise ValueError('Cần gold approved khớp hash; không dùng nhãn máy làm gold.')
    proposals=[];seen=set()
    for item in specification['proposals']:
        if item.get('scope_suggestion','') not in {'','0','1'}:
            raise ValueError('Đề xuất phạm vi phải là0/1 hoặc chưa rõ.')
        doc=item['document_id'];refs=item['source_refs']
        quote=literal(refs,segments,doc)
        key=hashlib.sha256(json.dumps([doc,refs],sort_keys=True,ensure_ascii=False).encode('utf-8')).hexdigest()[:16]
        if key in seen:raise ValueError('Hai đề xuất trùng toàn bộ span nguồn; cần gộp hoặc giải thích tách.')
        seen.add(key)
        values=dict(source_text=quote,task_text=quote,source_actor='',actor_role='',deadline_raw='',
                    deadline_iso='',deadline_type='',deliverable='',commune_relevance=item.get('scope_suggestion',''))
        evidence={'source_text':refs,'task_text':refs}
        alternatives=fields.field_candidates(quote)
        for field,candidates in alternatives.items():
            if len(candidates)==1:
                candidate=candidates[0]
                projected=projection.project_spans(refs,{field:[[candidate['start'],candidate['end']]]},{})[field]
                values[field]=literal(projected,segments,doc);evidence[field]=projected
        for field,selected in item.get('field_refs',{}).items():
            if field not in {'source_actor','deadline_raw','deliverable'}:raise ValueError('Field override không được hỗ trợ.')
            values[field]=literal(selected,segments,doc);evidence[field]=selected
        values['deadline_type'],values['deadline_iso']=fields.normalize_deadline(values['deadline_raw'])
        related=sorted({u['annotation_unit_id'] for u in units if u['document_id']==doc and
                       set(u['member_segment_ids'].split(';')) & {r['segment_id'] for r in refs}})
        if not related:raise ValueError('Đề xuất chưa có mapping về annotation unit cũ.')
        overlap=[]
        for task in gold:
            if task['document_id']!=doc:continue
            previous=json.loads(task['evidence_json']).get('source_text',[])
            if any(a['segment_id']==b['segment_id'] and max(a['start'],b['start'])<min(a['end'],b['end']) for a in refs for b in previous):
                overlap.append(task['task_id'])
        if overlap:raise ValueError('Đề xuất chồng task gold cũ; cần đối soát thay vì thêm trùng.')
        for field,selected in evidence.items():
            if literal(selected,segments,doc)!=values[field]:raise ValueError('Field khác span nguồn.')
        source=(root/documents[doc]['filename']).resolve()
        if not source.is_file():source=(root/'data/raw'/documents[doc]['filename']).resolve()
        if (not source.is_relative_to(root) or not source.is_file()
                or sha(source)!=documents[doc]['file_sha256']):raise ValueError('PDF nguồn thiếu hoặc khác hash.')
        proposals.append(dict(proposal_id='E5P_'+key,document_id=doc,title=item['title'],
            group=item['group'],rationale=item['rationale'],fields=values,evidence=evidence,
            unit_ids=related,source_file=str(source.relative_to(root)),source_sha256=sha(source),
            alternatives=alternatives,label_status='machine_proposed_pending_human_confirmation',
            human_confirmed=False,field_absences_confirmed=False,routing_status='pending',gold_unit='',
            existing_task_ids_modified=[],normalization_or_segmentation_changes=[]))
    verify()
    output.mkdir(parents=True,exist_ok=False)
    def write(name,value):
        with (output/name).open('x',encoding='utf-8') as stream:json.dump(value,stream,ensure_ascii=False,indent=2)
    write('proposals_PENDING.json',proposals)
    write('document_screening.json',specification['document_screening'])
    summary=dict(status='PENDING_HUMAN_REVIEW_NOT_GOLD',source_documents=len(documents),
        preserved_approved_tasks=len(gold),proposals=len(proposals),groups=dict(Counter(p['group'] for p in proposals)),
        proposed_scope_counts=dict(Counter(p['fields']['commune_relevance'] or 'unknown' for p in proposals)),
        reviewed_semantic_coverage_complete=False,human_confirmations_created=0,gold_modified=False,
        input_hashes=specification['input_hashes'],spec_sha256=sha(spec_path),code_sha256=sha(__file__))
    write('packet_manifest.json',summary)
    # HTML chỉ đọc cục bộ, không script/network hoặc thao tác phê duyệt ngầm.
    cards=[]
    for proposal in proposals:
        values=proposal['fields'];first=proposal['evidence']['source_text'][0]
        import re
        page=re.search(r'page:(\d+)',first['source_location'])
        link=(root/proposal['source_file']).as_uri()+('#page='+page[1] if page else '')
        cells=''.join('<dt>'+html.escape(key)+'</dt><dd>'+html.escape(values[key] or '(chưa đề xuất; không có nghĩa đã xác nhận vắng)')+'</dd>'
            for key in ['source_actor','deadline_raw','deadline_iso','deliverable','commune_relevance'])
        cards.append('<article><small>'+html.escape(proposal['proposal_id']+' | '+proposal['group'])+'</small><h2>'+html.escape(proposal['title'])+
            '</h2><p>'+html.escape(proposal['rationale'])+'</p><a href="'+html.escape(link,quote=True)+'">Mở PDF đúng trang</a><pre>'+html.escape(values['source_text'])+
            '</pre><dl>'+cells+'</dl><small>'+html.escape('; '.join(proposal['unit_ids']))+'</small></article>')
    page='<!doctype html><meta charset="utf-8"><title>Rà ngoại lệ E5</title><style>body{font:16px/1.55 system-ui;max-width:1050px;margin:30px auto;background:#f4f6fa;color:#182536;padding:18px}article{background:white;border:1px solid #ccd7e2;padding:24px;margin:18px 0;border-radius:10px}pre{white-space:pre-wrap;background:#f0f4f8;padding:15px;font:inherit}dt{font-weight:bold}dd{margin-bottom:10px}h2{font-size:20px}small{overflow-wrap:anywhere}</style><h1>Gói ngoại lệ độ phủ E5</h1><p>'+str(len(proposals))+' đề xuất mới. Giữ nguyên '+str(len(gold))+' task cũ. Đây là đề xuất máy, chưa phải gold; chưa chốt vắng field hoặc phòng. Không cần duyệt lại nhãn cũ. Có thể chốt bằng mã đề xuất hoặc theo nhóm sau khi xem nguồn.</p>'+''.join(cards)
    (output/'review.html').write_text(page,encoding='utf-8')
    with (output/'summary.csv').open('x',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=['proposal_id','document_id','group','title','scope_suggestion','source_location'])
        writer.writeheader()
        for p in proposals:writer.writerow({k:p[k] for k in ['proposal_id','document_id','group','title']}|
            dict(scope_suggestion=p['fields']['commune_relevance'],source_location=';'.join(r['source_location'] for r in p['evidence']['source_text'])))
    verify()
    return summary


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--spec',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();print(json.dumps(build(args.spec,args.output),ensure_ascii=True))


if __name__=='__main__':main()
