"""Gói23 phòng và nghiệm thu theo xác nhận cụ thể; không tạo review GUI giả."""
import argparse
import json
from pathlib import Path
from datetime import datetime, timezone

import e5_coverage_review_core as core
from e5_pipeline import sha,write


def prepare(spec_path,output,session=None):
    session=session or core.Session();output=Path(output).resolve()
    if not output.is_relative_to(session.root/'data/annotations/e5_routing_packets') or output.exists():raise ValueError('Gói phòng phải mới trong e5_routing_packets.')
    specification=json.loads(Path(spec_path).read_text(encoding='utf-8'))
    pending={k for k,r in session.state['reviews'].items() if r['edit']['action']=='keep' and r['edit']['routing']['mode']=='pending'}
    proposals=specification['proposals']
    if len({p['task_id'] for p in proposals})!=len(proposals) or {p['task_id'] for p in proposals}!=pending:
        raise ValueError('Gói phải chứa đúng các task còn chờ phòng; không đổi quyết định cũ.')
    for p in proposals:
        unit=session.catalog[p['proposed_unit']]
        if not p['rationale'].strip():raise ValueError('Cần căn cứ giải thích cho từng đề xuất.')
        p.update(title=session.rows[p['task_id']]['title'],unit_name=unit['unit_name'],
            authority_source=unit['authority_source'],source_sha256=unit['source_sha256'],
            mode='assigned',routing_as_of='2026-12-15',human_confirmed=False)
    session.check_sources();output.mkdir(parents=True,exist_ok=False)
    write(output/'routing_PROPOSED.json',proposals)
    manifest=dict(scope='PROPOSED_INTERNAL_COORDINATION_ROUTING_NOT_SOURCE_ACTOR_REASSIGNMENT',
        source_review_state_sha256=session.expected_hash,catalog_sha256=sha(session.root/'config/units.json'),
        proposals=len(proposals),proposal_sha256=sha(output/'routing_PROPOSED.json'),
        preserved_confirmed_routes=sum(r['edit']['action']=='keep' and r['edit']['routing']['mode']=='assigned' for r in session.state['reviews'].values()),
        human_confirmed=False,original_state_modified=False)
    write(output/'packet_manifest.json',manifest)
    lines=['# Phương án phòng cho các task còn chờ','',
        'Đây là đề xuất đầu mối xử lý nội bộ theo danh mục5 phòng, chưa là gold. '
        'Không thay chủ thể thực hiện được nêu trong văn bản; các trường hợp trường học/Trung tâm/Ban QLDA vẫn giữ source_actor gốc.',
        '', '| STT | Task | Phòng đề xuất | Căn cứ nội dung |','|---|---|---|---|']
    for i,p in enumerate(proposals,1):lines.append(f'| {i} | {p["title"]} (`{p["task_id"]}`) | {p["unit_name"]} | {p["rationale"]} |')
    lines += ['','Giữ nguyên27 quyết định phòng đã xác nhận. Chỉ áp gói mới sau khi người dùng chấp nhận đúng fingerprint.']
    (output/'REVIEW_ROUTING.md').write_text('\n'.join(lines),encoding='utf-8')
    return manifest


def accept(folder,expected_sha,reviewer,confirmation,session=None):
    session=session or core.Session();folder=Path(folder).resolve()
    if not folder.is_relative_to(session.root/'data/annotations/e5_routing_packets'):raise ValueError('Sai nơi lưu gói.')
    if not reviewer.strip() or not confirmation.strip():raise ValueError('Cần người xác nhận và lời chấp nhận cụ thể gói.')
    if sha(folder/'packet_manifest.json')!=expected_sha:raise ValueError('Gói khác fingerprint được chấp nhận.')
    manifest=json.loads((folder/'packet_manifest.json').read_text(encoding='utf-8'))
    if manifest['source_review_state_sha256']!=session.expected_hash or manifest['catalog_sha256']!=sha(session.root/'config/units.json'):
        raise ValueError('Review/danh mục đã đổi, không áp gói cũ.')
    if sha(folder/'routing_PROPOSED.json')!=manifest['proposal_sha256']:raise ValueError('Phương án đã đổi.')
    proposals=json.loads((folder/'routing_PROPOSED.json').read_text(encoding='utf-8'))
    pending={k for k,r in session.state['reviews'].items() if r['edit']['action']=='keep' and r['edit']['routing']['mode']=='pending'}
    if {p['task_id'] for p in proposals}!=pending:raise ValueError('Không còn đúng danh sách chờ phòng.')
    for p in proposals:
        row=session.row(p['task_id']);edit={k:row[k] for k in ['task_id','fields','evidence','role_evidence','action','human_normalized_task_text']}
        edit['routing']=dict(mode='assigned',gold_unit=p['proposed_unit'],checked=True,routing_as_of=p['routing_as_of'])
        session.validate(edit)
    session.check_sources()
    if sha(session.state_path)!=session.expected_hash:raise ValueError('Review vừa đổi.')
    destination=folder/'acceptances'/datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f')
    destination.mkdir(parents=True,exist_ok=False)
    confirmed=[dict(p,human_confirmed=True,confirmed_by=reviewer.strip()) for p in proposals]
    receipt=dict(scope='EXPLICIT_HUMAN_BATCH_ROUTING_APPROVAL',approved=True,approved_by=reviewer.strip(),
        approved_utc=core.human.now(),
        confirmation=confirmation.strip(),packet_manifest_sha256=expected_sha,source_review_state_sha256=session.expected_hash,
        catalog_sha256=manifest['catalog_sha256'],routing_decisions=confirmed,
        confirmation_kind='explicit_user_batch_confirmation_not_individual_GUI_events',
        original_review_state_modified=False,old_routes_modified=False)
    write(destination/'routing_approval.json',receipt)
    return destination/'routing_approval.json'


def main():
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='action',required=True)
    a=sub.add_parser('prepare');a.add_argument('--spec',type=Path,required=True);a.add_argument('--output',type=Path,required=True)
    a=sub.add_parser('accept');a.add_argument('--packet',type=Path,required=True);a.add_argument('--expected-sha',required=True)
    a.add_argument('--reviewer',required=True);a.add_argument('--confirmation',required=True)
    args=parser.parse_args()
    result=prepare(args.spec,args.output) if args.action=='prepare' else str(accept(args.packet,args.expected_sha,args.reviewer,args.confirmation))
    print(json.dumps(result,ensure_ascii=True))


if __name__=='__main__':main()
