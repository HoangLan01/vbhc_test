"""Áp receipt phòng đã được người chấp nhận vào reference mới, giữ nguyên fields/ID."""
import argparse
import copy
import json
from pathlib import Path
from collections import Counter

import e5_pipeline as pipeline


def apply_routing(reference_folder,approval_path,output,root=pipeline.ROOT):
    reference_folder=Path(reference_folder).resolve();approval_path=Path(approval_path).resolve();output=Path(output).resolve()
    if not output.is_relative_to(root/'data/annotations/e5_references') or output.exists():raise ValueError('Reference mới phải nằm trong e5_references.')
    manifest=json.loads((reference_folder/'reference_manifest.json').read_text(encoding='utf-8'))
    pipeline.check(manifest['source_hashes'],root)
    if pipeline.sha(reference_folder/'tasks_REVIEWED_REFERENCE.json')!=manifest['tasks_sha256']:raise ValueError('Reference khác hash.')
    approval=json.loads(approval_path.read_text(encoding='utf-8'))
    if (approval.get('scope')!='EXPLICIT_HUMAN_BATCH_ROUTING_APPROVAL' or not approval.get('approved')
            or not approval.get('approved_by') or not approval.get('confirmation')
            or approval['source_review_state_sha256']!=manifest['source_review_state_sha256']):
        raise ValueError('Cần receipt người chấp nhận đúng reference.')
    if pipeline.sha(root/'config/units.json')!=approval['catalog_sha256']:raise ValueError('Danh mục đã đổi.')
    decisions={r['task_id']:r for r in approval['routing_decisions']}
    if set(decisions)!=set(manifest['routing_pending']) or len(decisions)!=len(approval['routing_decisions']):raise ValueError('Gói không đúng các task chờ phòng.')
    catalog=json.loads((root/'config/units.json').read_text(encoding='utf-8'));units={r['unit_id']:r for r in catalog['units']}
    rows=json.loads((reference_folder/'tasks_REVIEWED_REFERENCE.json').read_text(encoding='utf-8'));original=copy.deepcopy(rows)
    for row in rows:
        if row['task_id'] not in decisions:continue
        chosen=decisions[row['task_id']];unit=units[chosen['proposed_unit']]
        if not chosen['human_confirmed'] or chosen['source_sha256']!=unit['source_sha256']:raise ValueError('Phòng chưa được chốt hoặc căn cứ khác hash.')
        row.update(gold_unit=chosen['proposed_unit'],routing_status='assigned',routing_human_confirmed=True,
            routing_confirmation=dict(approved_by=approval['approved_by'],confirmation_kind=approval['confirmation_kind'],
                rationale=chosen['rationale'],authority_source=chosen['authority_source'],routing_as_of=chosen['routing_as_of']))
    for a,b in zip(original,rows):
        for key,value in a.items():
            if key not in {'gold_unit','routing_status','routing_human_confirmed'} and b[key]!=value:raise ValueError('Không được sửa field/ID trong bước chốt phòng.')
        if a['routing_status']!='pending' and a!=b:raise ValueError('Không đổi phòng cũ đã chốt.')
    output.mkdir(parents=True,exist_ok=False);pipeline.write(output/'tasks_REVIEWED_REFERENCE.json',rows)
    revised=dict(manifest,tasks_sha256=pipeline.sha(output/'tasks_REVIEWED_REFERENCE.json'),routing_pending=[],
        routing_approval_path=str(approval_path.relative_to(root)),routing_approval_sha256=pipeline.sha(approval_path),
        routing_counts=dict(Counter(r['gold_unit'] for r in rows if r['commune_relevance']=='1')),
        original_review_state_modified=False,full_document_coverage_approved=False)
    revised['source_hashes']=dict(manifest['source_hashes'])
    revised['source_hashes'][str(approval_path.relative_to(root))]=pipeline.sha(approval_path)
    pipeline.write(output/'reference_manifest.json',revised)
    return dict(tasks=len(rows),routing_pending=0,routing_counts=revised['routing_counts'],full_document_coverage_approved=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference',type=Path,required=True);parser.add_argument('--approval',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();print(json.dumps(apply_routing(args.reference,args.approval,args.output),ensure_ascii=True))


if __name__=='__main__':main()
