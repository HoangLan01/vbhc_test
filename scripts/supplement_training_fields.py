"""Bổ sung field-rich TRAIN, kế thừa nhãn cũ/DEV nguyên vẹn; chỉ duyệt các mẫu mới."""
import argparse
import copy
import html
import json
import re
import shutil
import sys
import unicodedata
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import target_field_packet as packet
from target_field_report import render

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PARENT = ROOT/'data/annotations/task_field_packets/20261215_141505_review_2737eb/approved_fields_v1'
FIELDS = ['source_actor', 'deadline_raw', 'deliverable']


def text_key(text):
    return re.sub(r'\s+', ' ', unicodedata.normalize('NFC', text)).strip().casefold()


def support(rows):
    return {field: sum(bool(row['fields'][field]) for row in rows) for field in FIELDS}


def candidates(session, inherited):
    """Chỉ lấy source TRAIN ngoài các unit đã gán, không đụng nhãn âm/DEV/holdout."""
    covered = {segment for unit in session.active_units() for segment in unit['member_segment_ids'].split(';')}
    seen = {text_key(row['fields']['source_text']) for row in inherited}
    found, excluded = [], Counter()
    for source in session.segments.values():
        if session.documents[source['document_id']]['split'] != 'train':
            continue
        if source['segment_id'] in covered:
            excluded['previously_annotated_segment'] += 1
            continue
        text = source['segment_text']
        if not 25 <= len(text) <= 5000:
            continue
        normalized = packet.proposals.rules.normalized(text)
        if (not re.search(r'\b(?:giao|yeu cau|de nghi|chu tri|co trach nhiem)\b', normalized)
                or re.match(r'\s*(?:can cu|noi nhan|kinh gui)\b', normalized)):
            continue
        if text_key(text) in seen:
            excluded['duplicate_quote'] += 1
            continue
        options = packet.rules.field_candidates(text)
        if not any(len(options[field]) == 1 for field in FIELDS):
            continue
        token = packet.digest([source['document_id'], source['segment_id'], 'train_field_supplement_v1'])[:20]
        ref = dict(segment_id=source['segment_id'], start=0, end=len(text),
                   source_location=source['source_location'], coordinate='raw_segment_text')
        fields = dict.fromkeys(packet.core.human.FIELDS, '')
        fields.update(source_text=text, task_text=text)
        task = dict(task_id='TASK_FIELDS_TRAIN_'+token, unit_id='FIELD_TRAIN_'+token,
            document_id=source['document_id'], lifecycle='active', derived_from=[], fields=fields,
            evidence={'source_text': [ref], 'task_text': [ref]}, anchor_segment_ids=[source['segment_id']],
            flags=['ADDITIONAL_TRAIN_PROPOSAL_NOT_GOLD', 'COMMUNE_SCOPE_NOT_ANNOTATED',
                   'TASK_BOUNDARY_AND_FIELD_ABSENCES_REQUIRE_HUMAN_REVIEW'], label_status='machine_suggested')
        row = packet.propose_row(session, task, 'train')
        if not any(row['fields'][field] for field in FIELDS):
            continue
        row['derived_source_segment_ids'] = [source['segment_id']]
        row['selection_kind'] = 'TRAIN_field_cues_only_not_model_scores_or_DEV_errors'
        found.append(row)
    return found, dict(excluded)


def select(rows, inherited, limit=100, per_document=5):
    """Cân độ phủ bằng số field TRAIN đang có; không xem kết quả DEV để chọn mẫu."""
    if limit < 1 or per_document < 1:
        raise ValueError('Giới hạn lấy mẫu phải dương.')
    counts = Counter(support([r for r in inherited if r['split'] == 'train']))
    documents, selected = Counter(), []
    used_quotes = {text_key(r['fields']['source_text']) for r in inherited}
    pending = list(rows)
    while pending and len(selected) < limit:
        eligible = [row for row in pending if documents[row['document_id']] < per_document
                    and text_key(row['fields']['source_text']) not in used_quotes]
        if not eligible:
            break
        def priority(row):
            fields = [field for field in FIELDS if row['fields'][field]]
            return (-sum(1/(counts[field]+1) for field in fields), -len(fields),
                    row['document_id'], row['task_id'])
        chosen = min(eligible, key=priority)
        selected.append(chosen)
        documents[chosen['document_id']] += 1
        used_quotes.add(text_key(chosen['fields']['source_text']))
        counts.update(field for field in FIELDS if chosen['fields'][field])
        pending.remove(chosen)
    return selected


def prepare(parent=DEFAULT_PARENT, limit=100, per_document=5, root=ROOT):
    root, parent = Path(root).resolve(), Path(parent).resolve()
    inherited, negatives, parent_approval = packet.load_approved(parent, root)
    parent_manifest = packet.core.human.read_json(parent.parent/'packet_manifest.json')
    source_batch = root/parent_manifest['source_batch']
    session = packet.proposals.TrainDevSession(source_batch/'review_workbench', root=root)
    split_rows = packet.core.human.io.read_csv_rows(root/'data/splits/batch_01_unit_split.csv', True)[1]
    reserved = packet.proposals.reserved_documents(root/'data/splits/research_refresh_holdout_reservation.json')
    packet.verify_partitions(list(session.documents.values()), split_rows, reserved)
    available, excluded = candidates(session, inherited)
    new = select(available, inherited, limit, per_document)
    if not new:
        raise ValueError('Không còn đề xuất TRAIN phù hợp; không tạo nhãn giả để đủ số lượng.')
    bindings = dict(parent_manifest['source_bindings'])
    for path in [parent.parent/'packet_manifest.json', *[parent/name for name in parent_approval['outputs']],
                 parent/'approval_manifest.json', session.state_path, session.manifest_path]:
        bindings[str(path.relative_to(root))] = packet.core.human.io.sha256(path)
    packet.verify_hashes(bindings, root)
    target = root/'data/annotations/task_field_packets'/f'{datetime.now(timezone.utc):%Y%m%d_%H%M%S}_train_supplement_{uuid.uuid4().hex[:6]}'
    target.mkdir(parents=True, exist_ok=False)
    for name in ['source_units.csv','source_segments.csv','source_documents.csv','source_state.json',
                 'excluded_conflicts.csv','additional_dev_lineage.json','field_rules_source.py','field_report_source.py']:
        shutil.copy2(parent.parent/name, target/name)
    shutil.copy2(parent/'negative_units.json', target/'negative_units.json')
    shutil.copy2(parent/'approval_manifest.json', target/'parent_approval_manifest.json')
    shutil.copy2(parent/'tasks_approved.json', target/'reused_tasks_approved.json')
    shutil.copy2(Path(__file__), target/'supplement_source.py')
    combined = copy.deepcopy(inherited)+new
    packet.write(target/'candidates.json', combined)
    packet.write(target/'new_candidates.json', new)
    packet.write(target/'new_train_lineage.json', [dict(task_id=r['task_id'], annotation_unit_id=r['annotation_unit_id'],
        document_id=r['document_id'], split='train', source_refs=r['evidence']['source_text'],
        reason='new_field_annotation_from_unsampled_TRAIN_segment_existing_IDs_and_split_unchanged') for r in new])
    summary = dict(new_TRAIN_proposals=len(new), reused_approved_tasks=len(inherited),
        reused_approved_splits=dict(Counter(r['split'] for r in inherited)),
        merged_proposed_splits=dict(Counter(r['split'] for r in combined)),
        parent_TRAIN_confirmed_field_support=support([r for r in inherited if r['split']=='train']),
        new_proposed_field_support=support(new),
        merged_TRAIN_field_support_if_all_accepted=support([r for r in combined if r['split']=='train']),
        new_documents=len({r['document_id'] for r in new}), per_document_limit=per_document,
        eligible_source_candidates=len(available), excluded_sources=excluded,
        DEV_unchanged=True, reused_negative_units=len(negatives),
        old_records_requiring_review_again=0, training_permitted=False, new_gold_approved=False)
    packet.write(target/'summary.json', summary)
    view_summary = dict(tasks=len(new), positive_units=0, additional_dev_proposals=0,
                        tasks_by_split={'train':len(new)}, excluded_conflicts=0)
    render(target/'review.html', new, [], view_summary)
    report = (target/'review.html').read_text(encoding='utf-8')
    old_counts = html.escape(f"{len(new)} đề xuất task: tái dùng 0 unit dương đã gán, bổ sung 0 nguồn DEV chưa gán; phân bố {{'train': {len(new)}}}")
    new_counts = html.escape(f"Chỉ {len(new)} đề xuất TRAIN mới cần duyệt. Kế thừa nguyên vẹn {len(inherited)} task đã approved; DEV giữ {sum(r['split']=='dev' for r in inherited)} task.")
    report = report.replace(old_counts,new_counts)
    report = report.replace('Gói nhãn trường TRAIN/DEV — chờ người xác nhận','Gói TRAIN bổ sung — chỉ xem mẫu mới')
    report = report.replace('Gói nhãn trường TRAIN/DEV — chờ bạn xác nhận','Gói TRAIN bổ sung — chỉ duyệt mẫu mới')
    report = report.replace('Giữ ID và split cũ; giữ riêng 0 unit âm đã approved (chỉ tái dùng nhãn không có task) và 0 đề xuất mâu thuẫn, không đưa chúng vào lô task.',
        f'Bộ ghép kế thừa {len(negatives)} unit âm cũ. Màn hình này chỉ hiển thị các đề xuất TRAIN mới cần duyệt.')
    report = report.replace('<header><h1>', f'<header><p><b>{len(inherited)} nhãn cũ đã được chấp nhận vẫn được kế thừa; chỉ sửa/duyệt các mẫu mới dưới đây.</b> '
        '<a href="new_candidates.json">Chỉ mẫu mới + span</a> · <a href="parent_approval_manifest.json">Receipt nhãn cũ</a></p><h1>', 1)
    (target/'review.html').write_text(report,encoding='utf-8')
    approved_relative = str((target/'approved_fields_v1').relative_to(root)).replace('\\','/')
    command = ('.\\.venv\\Scripts\\python.exe scripts/finetune_target_fields_balanced.py --approved '+approved_relative+
        ' --checkpoint results/task_extraction/20261215_133103_ota_pilot_fde615/checkpoint --epochs 5 --warmup-epochs 2'+
        ' --input-mode quote --actor-learning-rate 0.0002 --train-layers 2 --threads 4')
    (target/'train_after_approval.txt').write_text(command+'\n',encoding='utf-8')
    manifest = dict(created_utc=packet.core.human.now(),scope='TRAIN_FIELD_SUPPLEMENT_PENDING_HUMAN_CONFIRMATION',
        source_batch=parent_manifest['source_batch'],source_bindings=bindings,
        source_state_sha256=session.expected_hash,parent_approved=str(parent.relative_to(root)),
        parent_approval_sha256=packet.core.human.io.sha256(parent/'approval_manifest.json'),
        reused_records_sha256=packet.digest(inherited),frozen_DEV_sha256=packet.digest([r for r in inherited if r['split']=='dev']),
        new_task_ids=[r['task_id'] for r in new],summary=summary,
        selection_policy='inverse_current_TRAIN_field_support_greedy_source_cues_with_document_cap_exact_quote_dedup',
        requested_limit=limit,source_holdout_accessed=False,source_TEST_accessed=False,
        training_permitted=False,new_human_reviews_created=False,
        outputs={p.name:packet.core.human.io.sha256(p) for p in target.iterdir() if p.is_file()})
    packet.verify_hashes(bindings,root)
    packet.write(target/'packet_manifest.json',manifest)
    check(target,root)
    return target,manifest


def check(folder, root=ROOT):
    folder,root=Path(folder).resolve(),Path(root).resolve()
    manifest,combined,segments=packet.verify_packet(folder,root)
    if manifest.get('scope')!='TRAIN_FIELD_SUPPLEMENT_PENDING_HUMAN_CONFIRMATION':
        raise ValueError('Không phải lô TRAIN bổ sung.')
    inherited,_,_=packet.load_approved(root/manifest['parent_approved'],root)
    if packet.digest(inherited)!=manifest['reused_records_sha256']:
        raise ValueError('Nhãn cũ đã thay đổi sau khi lập gói.')
    by_id={row['task_id']:row for row in combined}
    if any(by_id.get(row['task_id'])!=row for row in inherited):
        raise ValueError('Gói bổ sung đã sửa/thiếu quyết định cũ.')
    new=packet.core.human.read_json(folder/'new_candidates.json')
    old_ids={r['task_id'] for r in inherited}
    if (old_ids & set(manifest['new_task_ids']) or {r['task_id'] for r in new}!=set(manifest['new_task_ids'])
            or len(new)!=len(manifest['new_task_ids']) or any(r['split']!='train' for r in new)
            or any(by_id[r['task_id']]!=r for r in new)):
        raise ValueError('Mẫu mới trùng ID, sai split hoặc khác candidate.')
    if len(combined)!=len(inherited)+len(new):
        raise ValueError('Inventory gói thiếu/thừa task.')
    if packet.digest([r for r in combined if r['split']=='dev'])!=manifest['frozen_DEV_sha256']:
        raise ValueError('DEV đã bị thay đổi.')
    return manifest,inherited,new,segments


def accept(folder,expected_hash,reviewer,rationale,confirmation,decisions=None,root=ROOT,gui_review=None,prior_gui_review=None):
    folder,root=Path(folder).resolve(),Path(root).resolve()
    if not reviewer.strip() or not rationale.strip() or not confirmation.strip():
        raise ValueError('Cần xác nhận thật cho nhãn mới của đúng gói bổ sung.')
    if packet.core.human.io.sha256(folder/'packet_manifest.json')!=expected_hash:
        raise ValueError('Fingerprint gói khác bản người đã xem.')
    manifest,inherited,new,segments=check(folder,root)
    gui=None
    prior=None
    if gui_review and prior_gui_review:raise ValueError('Chọn provenance GUI đầy đủ hoặc reuse review cũ khi duyệt theo lô.')
    if prior_gui_review:
        prior=packet.core.human.read_json(Path(prior_gui_review))
        if (not decisions or prior.get('packet_manifest_sha256')!=expected_hash
                or prior.get('decisions_sha256')!=packet.core.human.io.sha256(Path(decisions))
                or not set(prior.get('reviews',{})).issubset(manifest['new_task_ids'])
                or any(not r.get('reviewer_id') or not r.get('source_checked') or not r.get('rationale')
                       or not r.get('updated_utc') for r in prior['reviews'].values())):
            raise ValueError('Review GUI đã lưu không khớp gói/file sửa hoặc thiếu nguồn xác nhận.')
        state_path=(root/prior['review_state_path']).resolve()
        if not state_path.is_relative_to(folder/'desktop_review') or packet.core.human.io.sha256(state_path)!=prior['review_state_sha256']:
            raise ValueError('Review GUI đã thay đổi; đọc snapshot mới trước khi duyệt theo lô.')
    if gui_review:
        gui=packet.core.human.read_json(Path(gui_review))
        if (not decisions or gui.get('packet_manifest_sha256')!=expected_hash
                or gui.get('decisions_sha256')!=packet.core.human.io.sha256(Path(decisions))
                or set(gui.get('reviews',{}))!=set(manifest['new_task_ids'])
                or any(not r.get('reviewer_id') or not r.get('source_checked') or not r.get('rationale')
                       or not r.get('updated_utc') for r in gui['reviews'].values())):
            raise ValueError('Provenance GUI chưa đủ review hoặc không khớp file sửa/gói.')
    by_id={r['task_id']:r for r in new}
    if decisions:
        edits=packet.core.human.read_json(Path(decisions))
        if edits.get('candidate_sha256')!=manifest['outputs']['candidates.json']:
            raise ValueError('File sửa thuộc gói khác.')
        seen=set()
        for edit in edits['edits']:
            key=edit['task_id']
            if key not in by_id or key in seen:
                raise ValueError('Chỉ được sửa mẫu TRAIN mới; giữ nhãn cũ và DEV.')
            seen.add(key)
            if set(edit)-{'task_id','fields','evidence','role_evidence','action','human_normalized_task_text'}:
                raise ValueError('Không sửa ID/split/nguồn.')
            row=by_id[key]
            if set(edit.get('fields',{}))-set(packet.core.human.FIELDS):
                raise ValueError('Trường ngoài schema.')
            row['fields'].update(edit.get('fields',{}));row['evidence'].update(edit.get('evidence',{}))
            for key in ['role_evidence','action','human_normalized_task_text']:
                if key in edit:row[key]=edit[key]
    if prior:
        for key,review in prior['reviews'].items():
            edit=review['edit'];row=by_id[key]
            if (any(row['fields'].get(f)!=v for f,v in edit.get('fields',{}).items())
                    or any(row['evidence'].get(f)!=v for f,v in edit.get('evidence',{}).items())
                    or any(row.get(f)!=edit[f] for f in ['role_evidence','action','human_normalized_task_text'] if f in edit)):
                raise ValueError('File sửa không giữ nguyên quyết định GUI đã lưu.')
    accepted=[]
    for row in new:
        if row['action'] not in {'keep','exclude'}:
            raise ValueError('Mẫu mới còn chưa chốt giữ/loại.')
        if row['action']=='keep':
            packet.validate_record(row,segments)
            human_review=gui['reviews'][row['task_id']] if gui else prior['reviews'].get(row['task_id'],{}) if prior else {}
            row.update(label_status='approved',reviewer_id=human_review.get('reviewer_id',reviewer.strip()),field_absences_checked=True,
                task_boundary_checked=True,confirmation_kind='individual_GUI_review_then_final_merge' if gui else
                'saved_GUI_review_reused_then_user_batch_confirmation' if human_review else
                'explicit_supplement_batch_confirmation_only_new_records')
            if human_review:
                row.update(review_rationale=human_review['rationale'],reviewed_utc=human_review['updated_utc'])
            accepted.append(row)
    if not accepted:
        raise ValueError('Không có mẫu mới được giữ; chưa tạo bộ TRAIN bổ sung.')
    destination=folder/'approved_fields_v1'
    lock=packet.core.human.io.acquire_lock(destination)
    try:
        if destination.exists():raise ValueError('Gói bổ sung đã approved; không ghi đè.')
        stage=folder/('.accepting_'+uuid.uuid4().hex);stage.mkdir()
        packet.write(stage/'tasks_approved.json',inherited+accepted)
        packet.write(stage/'new_review_decisions.json',new)
        shutil.copy2(folder/'negative_units.json',stage/'negative_units.json')
        shutil.copy2(folder/'reused_tasks_approved.json',stage/'reused_original_labels.json')
        if gui_review:shutil.copy2(gui_review,stage/'gui_review_provenance.json')
        if prior_gui_review:shutil.copy2(prior_gui_review,stage/'prior_GUI_review_provenance.json')
        shutil.copy2(Path(__file__),stage/'approval_source.py')
        outside=0
        for row in inherited+accepted:
            for field in FIELDS+['actor_role']:
                refs=row.get('role_evidence',[]) if field=='actor_role' else row['evidence'].get(field,[])
                try:packet.context_spans(refs,row['evidence']['source_text'])
                except ValueError:outside+=1
        input_mode='context' if outside else 'quote'
        command=('.\\.venv\\Scripts\\python.exe scripts/finetune_target_fields_balanced.py --approved '+
            str(destination.relative_to(root)).replace('\\','/')+
            ' --checkpoint results/task_extraction/20261215_133103_ota_pilot_fde615/checkpoint'+
            ' --epochs 5 --warmup-epochs 2 --input-mode '+input_mode+
            ' --actor-learning-rate 0.0002 --train-layers 2 --threads 4')
        (stage/'train_command.txt').write_text(command+'\n',encoding='utf-8')
        receipt=dict(scope=packet.SCOPE,approved=True,training_permitted=True,synthetic=False,
            approved_utc=packet.core.human.now(),approved_by=reviewer.strip(),rationale=rationale.strip(),confirmation=confirmation.strip(),
            packet_manifest_sha256=expected_hash,source_bindings=manifest['source_bindings'],
            reused_parent_approval_sha256=manifest['parent_approval_sha256'],reused_approved_records=len(inherited),
            new_approved_TRAIN_records=len(accepted),new_excluded_records=len(new)-len(accepted),
            reused_records_unchanged=True,DEV_unchanged=True,frozen_DEV_sha256=manifest['frozen_DEV_sha256'],
            split_counts=dict(Counter(r['split'] for r in inherited+accepted)),
            field_absences_confirmed=True,human_batch_confirmation=not bool(gui),individual_GUI_reviews_created=bool(gui),
            GUI_reviews=len(gui['reviews']) if gui else 0,
            saved_GUI_reviews_reused=len(prior['reviews']) if prior else 0,
            remaining_proposals_accepted_by_user_batch_request=len(new)-len(prior['reviews']) if prior else len(new) if not gui else 0,
            independent_annotation_claimed=False,
            approval_code_sha256=packet.core.human.io.sha256(Path(__file__)),
            training_input_mode=input_mode,outside_quote_field_count=outside,
            outputs={p.name:packet.core.human.io.sha256(p) for p in stage.iterdir() if p.is_file()})
        check(folder,root)
        if prior and packet.core.human.io.sha256(state_path)!=prior['review_state_sha256']:
            raise ValueError('Có review GUI mới trong lúc ghép; chưa phát hành bản approved.')
        packet.write(stage/'approval_manifest.json',receipt)
        stage.rename(destination)
    finally:packet.core.human.io.release_lock(lock)
    verify_merged(destination,root)
    return destination


def verify_merged(folder,root=ROOT):
    rows,negative,receipt=packet.load_approved(folder,root)
    manifest,inherited,_,_=check(Path(folder).parent,root)
    by_id={r['task_id']:r for r in rows}
    if len(by_id)!=len(rows) or any(by_id.get(r['task_id'])!=r for r in inherited):
        raise ValueError('Bộ ghép đã làm thay đổi nhãn cũ.')
    if packet.digest([r for r in rows if r['split']=='dev'])!=manifest['frozen_DEV_sha256']:
        raise ValueError('DEV bộ ghép đã đổi.')
    return rows,negative,receipt


def main():
    for stream in [sys.stdout,sys.stderr]:
        if hasattr(stream,'reconfigure'):stream.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='action',required=True)
    p=sub.add_parser('prepare');p.add_argument('--parent',type=Path,default=DEFAULT_PARENT)
    p.add_argument('--limit',type=int,default=100);p.add_argument('--per-document',type=int,default=5)
    p=sub.add_parser('check');p.add_argument('--packet',type=Path,required=True)
    p=sub.add_parser('accept');p.add_argument('--packet',type=Path,required=True)
    p.add_argument('--packet-manifest-sha256',required=True);p.add_argument('--reviewer-id',required=True)
    p.add_argument('--rationale',required=True);p.add_argument('--confirmation',required=True);p.add_argument('--decisions',type=Path)
    args=parser.parse_args()
    if args.action=='prepare':
        folder,manifest=prepare(args.parent,args.limit,args.per_document)
        print(json.dumps(dict(packet=str(folder),packet_manifest_sha256=packet.core.human.io.sha256(folder/'packet_manifest.json'),**manifest['summary']),ensure_ascii=False,indent=2))
    elif args.action=='check':
        manifest,_,_,_=check(args.packet);print(json.dumps(manifest['summary'],ensure_ascii=False,indent=2))
    else:
        print(accept(args.packet,args.packet_manifest_sha256,args.reviewer_id,args.rationale,args.confirmation,args.decisions))


if __name__=='__main__':main()
