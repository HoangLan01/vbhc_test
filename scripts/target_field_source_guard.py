"""Kết hợp prediction neural với cú pháp nguồn rõ; không nhận nhãn đáp án hoặc ID làm luật."""
import re

import target_field_rules as rules
import target_field_packet as packet
import task_extraction_model as source


def guarded_decode(item, neural):
    text=item['source_text']
    options=rules.field_candidates(text)
    fields=dict(task_text=text,source_actor='',actor_role='',deadline_raw='',deadline_iso='',deadline_type='',deliverable='')
    evidence={'task_text':item['source_refs']}
    provenance={}
    actor_position=None
    for field in ['source_actor','deadline_raw','deliverable']:
        candidates=options[field]
        choice=candidates[0] if len(candidates)==1 else None
        if len(candidates)>1 and neural.get(field):
            ranges=packet.context_spans(neural.get('evidence',{}).get(field,[]),item['source_refs'])
            overlapping=[c for c in candidates if any(c['start']<b and c['end']>a for a,b in ranges)]
            if len(overlapping)==1:choice=overlapping[0]
        if choice:
            refs=source.project_spans(item['source_refs'],{field:[[choice['start'],choice['end']]]},{})[field]
            fields[field]=choice['value']
            evidence[field]=refs
            provenance[field]='explicit_source_syntax' if len(candidates)==1 else 'neural_anchor_resolves_source_candidates'
            if field=='source_actor':actor_position=[choice['start'],choice['end']]
            continue
        value=neural.get(field,'')
        allowed=bool(value)
        if field=='source_actor':
            allowed=allowed and bool(re.search(rules.ORG,value,re.I)) and not bool(re.search(r'\b(?:yêu cầu|đề nghị|thực hiện|triển khai)\b',value,re.I))
        elif field=='deadline_raw':
            allowed=allowed and bool(re.search(rules.CALENDAR+r'|\d+\s+(?:ngày|tháng|quý)',value,re.I))
        else:
            # Không biến mention báo cáo viện dẫn thành sản phẩm phải tạo/nộp.
            allowed=False if not candidates else allowed
        if allowed and not candidates:
            refs=neural.get('evidence',{}).get(field,[])
            ranges=packet.context_spans(refs,item['source_refs'])
            if '\n'.join(text[a:b] for a,b in ranges)!=value:
                raise ValueError('Neural fallback không khớp quote nguồn.')
            fields[field],evidence[field]=value,refs
            provenance[field]='neural_literal_with_source_type_guard'
        else:
            evidence[field]=[]
            provenance[field]='abstained_no_unambiguous_grounded_field'
    fields['deadline_type'],fields['deadline_iso']=rules.normalize_deadline(fields['deadline_raw'])
    fields['actor_role'],_=rules.role_candidate(text,actor_position)
    return dict(task_id=item['task_id'],document_id=item['document_id'],**fields,evidence=evidence,
                field_provenance=provenance)
