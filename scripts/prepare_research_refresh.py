"""Chuẩn bị TRAIN có ngữ cảnh và holdout mới; không sinh nhãn hoặc sửa nguồn."""
import argparse
import csv
import hashlib
import itertools
import json
import random
import re
import sqlite3
import unicodedata
import uuid
from collections import Counter,defaultdict
from datetime import datetime,timezone
from pathlib import Path

from e2_context import build_context,VERSION

ROOT=Path(__file__).resolve().parents[1]
REQUIRED=['family_id','doc_date','source_url_or_archive','permission_basis','access_level','anonymized']
INPUTS={'documents':'data/processed/documents_manifest.csv','segments':'data/processed/candidate_segments.csv',
        'units':'data/annotations/annotation_unit_proposals.csv','mapping':'data/annotations/annotation_unit_mapping_proposals.csv',
        'gold':'data/annotations/gold_batch_01_units_approved_v2.csv','split':'data/splits/batch_01_unit_split.csv',
        'pilot':'data/annotations/pilot_units_approved.csv','family_pairs':'results/quality/family_candidate_pairs.csv'}
LABEL_FIELDS=['task_present','commune_relevance','annotator_id','label_status','notes']
FORM_FIELDS=['document_id','annotation_unit_id','source_locations','member_segment_ids','unit_text',*LABEL_FIELDS]
TASK=re.compile(r'\b(giao|yêu cầu|đề nghị|chủ trì|phối hợp|rà soát|thực hiện|kiểm tra|báo cáo|hoàn thành|tổng hợp|triển khai)\b',re.I)
COMMUNE=re.compile(r'(?:UBND|Ủy ban nhân dân)[^.;:\n]{0,55}\b(?:xã|phường)\b',re.I)
EXTERNAL=re.compile(r'\b(?:Sở|Bộ|CATP|Cục|Công an Thành phố)\b',re.I)


def sha(path):
    digest=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):digest.update(block)
    return digest.hexdigest()


def read(path):
    with Path(path).open(encoding='utf-8-sig',newline='') as stream:return list(csv.DictReader(stream))


def json_new(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x',encoding='utf-8') as stream:json.dump(value,stream,ensure_ascii=False,indent=2)


def csv_new(path,fields,rows):
    with path.open('x',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=fields,extrasaction='ignore');writer.writeheader();writer.writerows(rows)


def canonical(text):
    text=unicodedata.normalize('NFKC',text).casefold()
    text=re.sub(r'\d+','#',text)
    return ' '.join(re.findall(r'[^\W_]+|#',text,re.UNICODE))


def fingerprints(segments):
    by_doc=defaultdict(list)
    for s in segments:
        text=s['segment_text'].strip()
        if len(text)>=40:by_doc[s['document_id']].append(text)
    result={}
    for document,texts in by_doc.items():
        words=canonical(' '.join(texts)).split()
        shingles={int.from_bytes(hashlib.blake2b(' '.join(words[i:i+5]).encode(),digest_size=8).digest(),'big') for i in range(max(0,len(words)-4))}
        result[document]=(hashlib.sha256(' '.join(words).encode()).hexdigest() if len(words)>=30 else '',shingles)
    return result


def near_duplicate_pairs(segments):
    """So văn bản bằng shingle từ, không dùng nhãn/model; liên kết chỉ là ứng viên."""
    features=fingerprints(segments);links=[]
    keys=sorted(features)
    for i,a in enumerate(keys):
        ah,aset=features[a]
        for b in keys[i+1:]:
            bh,bset=features[b]
            if ah and ah==bh:
                links.append(dict(document_id_a=a,document_id_b=b,reason='number_normalized_text_match',jaccard=1.,containment=1.,review_status='needs_review'))
                continue
            if min(len(aset),len(bset))<30:continue
            shared=len(aset & bset)
            if shared<30:continue
            jaccard=shared/(len(aset)+len(bset)-shared)
            containment=shared/min(len(aset),len(bset))
            if jaccard>=.75 or containment>=.95:
                links.append(dict(document_id_a=a,document_id_b=b,reason='word5_shingle_similarity_candidate',
                                  jaccard=jaccard,containment=containment,review_status='needs_review'))
    return links


def build_groups(documents,split,pairs,extra_exposed=None):
    docs={r['document_id']:r for r in documents}
    if len(docs)!=len(documents):raise ValueError('Trùng document_id trong manifest.')
    parent={key:key for key in docs}
    exposed=set(extra_exposed or [])|{r['document_id'] for r in split}
    def find(x):
        while parent[x]!=x:parent[x]=parent[parent[x]];x=parent[x]
        return x
    def union(a,b):
        if a not in parent or b not in parent:raise ValueError('Liên kết nhóm chứa document_id không có trong nguồn.')
        aa,bb=find(a),find(b)
        if aa!=bb:parent[max(aa,bb)]=min(aa,bb)
    for field in ['family_id','file_sha256']:
        first={}
        for d in documents:
            value=d.get(field,'').strip()
            if not value:continue
            if value in first:union(first[value],d['document_id'])
            else:first[value]=d['document_id']
    old_group={}
    for r in split:
        if r['document_id'] not in docs:raise ValueError('Split có tài liệu ngoài manifest.')
        key=r.get('split_group_id','')
        if key:
            if key in old_group:union(old_group[key],r['document_id'])
            else:old_group[key]=r['document_id']
    for pair in pairs:
        if pair.get('review_status') not in {'rejected','different','not_duplicate'}:
            union(pair['document_id_a'],pair['document_id_b'])
    members=defaultdict(list)
    for key in parent:members[find(key)].append(key)
    old={r['document_id']:r['split'] for r in split}
    groups={};by_document={}
    for values in members.values():
        values=sorted(values)
        identifier='PREP_GROUP_'+hashlib.sha256(';'.join(values).encode()).hexdigest()[:16]
        labels={old[d] for d in values if d in old}
        group=dict(group_id=identifier,members=values,exposed=bool(set(values)&exposed),
                   legacy_splits=sorted(labels),legacy_split_conflict=len(labels)>1,group_review_required=True)
        groups[identifier]=group
        for key in values:by_document[key]=identifier
    return groups,by_document


def reserve_holdout(documents,groups,by_document,raw_status,target,seed):
    docs={d['document_id']:d for d in documents}
    candidates=[]
    for group in groups.values():
        real=[d for d in group['members'] if d in docs and not d.startswith('EXPOSURE_')]
        if group['exposed'] or group['legacy_split_conflict'] or not real:continue
        # Giữ cả component, không tách một phần nhóm sang TRAIN.
        if any(raw_status.get(d)!='ok' for d in real):continue
        candidates.append((group['group_id'],real))
    random.Random(seed).shuffle(candidates)
    selected=[];size=0
    for identifier,members in candidates:
        if size+len(members)>target:continue
        selected.append(identifier);size+=len(members)
        if size>=target:break
    return set(selected)


def stratum(unit):
    text=unit['unit_text']
    if not TASK.search(text):return 'no_task_keyword_control'
    if COMMUNE.search(text):return 'commune_or_mixed_actor'
    if EXTERNAL.search(text):return 'external_actor_mention'
    return 'task_implicit_actor'


def derive_context(unit,source):
    """Giữ text gold; chỉ ghi nhận khác khoảng trắng giữa unit và segment nguồn."""
    by_id={s['segment_id']:s for s in source}
    members=unit['member_segment_ids'].split(';')
    if any(k not in by_id for k in members):raise ValueError('Thiếu segment nguồn của unit.')
    raw='\n'.join(by_id[k]['segment_text'] for k in members)
    if raw==unit['unit_text']:
        result=build_context(unit,source)
        result['source_alignment']='exact'
        return result
    if ' '.join(raw.split())!=' '.join(unit['unit_text'].split()):
        raise ValueError('Text unit khác nội dung nguồn, cần review trước khi mở rộng.')
    result=build_context(dict(unit,unit_text=raw),source)
    result['task_text']=unit['unit_text']
    result['source_alignment']='whitespace_equivalent_gold_text_preserved'
    return result


def choose_training_units(units,eligible_documents,excluded_ids,excluded_members,n,seed):
    buckets=defaultdict(list)
    for unit in units:
        if (unit['document_id'] not in eligible_documents or unit['annotation_unit_id'] in excluded_ids
            or set(unit['member_segment_ids'].split(';'))&excluded_members):continue
        if unit['proposal_status']!='identity_proposed' or unit['eligible_for_expansion']!='1':continue
        if unit.get('task_present','').strip() or unit.get('commune_relevance','').strip():continue
        buckets[stratum(unit)].append(unit)
    rng=random.Random(seed)
    for rows in buckets.values():rng.shuffle(rows)
    selected=[];counts=Counter();seen_text=set()
    categories=['external_actor_mention','task_implicit_actor','commune_or_mixed_actor','no_task_keyword_control']
    while len(selected)<n:
        added=False
        for key in categories:
            pool=buckets[key]
            while pool:
                row=pool.pop()
                # Không để một tài liệu hoặc đoạn lặp chiếm lô review.
                text=canonical(row['unit_text'])
                if counts[row['document_id']]>=4 or text in seen_text:continue
                selected.append(row);counts[row['document_id']]+=1;seen_text.add(text);added=True;break
            if len(selected)>=n:break
        if not added:break
    return selected


def operational_exposures(root):
    """Chỉ đọc hồ sơ đã được AI phân tích, không đọc mật khẩu hoặc sửa DB."""
    db=root/'data/operational/operations.sqlite3'
    extra=[];segments=[]
    if db.is_file():
        with sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True) as connection:
            rows=connection.execute('SELECT d.source_sha256,d.blocks_json FROM documents d JOIN analyses a ON a.document_id=d.id').fetchall()
        for digest,blocks in rows:
            key='EXPOSURE_'+digest[:24]
            extra.append(dict(document_id=key,file_sha256=digest,family_id=''))
            for i,block in enumerate(json.loads(blocks)):
                segments.append(dict(document_id=key,segment_id=key+f'_{i}',segment_text=block['text'],source_location=block['location']))
    for path in (root/'data/annotations/task_workbench').glob('*/session_manifest.json'):
        meta=json.loads(path.read_text(encoding='utf-8'));digest=meta['source_sha256'];key='EXPOSURE_'+digest[:24]
        extra.append(dict(document_id=key,file_sha256=digest,family_id=''))
        source=path.parent/'source_segments.csv'
        if source.is_file():
            for row in read(source):segments.append(dict(row,document_id=key))
    # Cùng hash chỉ cần một exposure node; các text snapshot giữ lại cho so trùng.
    return list({r['document_id']:r for r in extra}.values()),segments


def prepare(root=ROOT,train_count=120,holdout_documents=24,seed=20261207):
    root=Path(root).resolve()
    if (root/'data/splits/research_refresh_holdout_reservation.json').exists():
        raise ValueError('Đã có lô holdout dự kiến được giữ riêng; tiếp tục review lô hiện có, không tự chọn lại.')
    hashes={k:sha(root/v) for k,v in INPUTS.items()}
    data={k:read(root/v) for k,v in INPUTS.items()}
    documents=data['documents'];split=data['split'];gold=data['gold']
    locked=json.loads((root/INPUTS['gold']).with_suffix('.manifest.json').read_text(encoding='utf-8'))
    if hashes['gold']!=locked['approved_sha256'] or hashes['split']!=locked['split_sha256']:
        raise ValueError('Gold/split hiện tại không khớp bản khóa.')
    raw_status={}
    for d in documents:
        path=(root/d['filename']).resolve()
        raw_status[d['document_id']]='outside_root' if not path.is_relative_to(root) else 'missing' if not path.is_file() else 'ok' if sha(path)==d['file_sha256'] else 'hash_mismatch'
    print(json.dumps(dict(stage='verified_sources',counts=dict(Counter(raw_status.values())))),flush=True)
    extra,extra_segments=operational_exposures(root)
    all_docs=documents+extra
    # Bảo vệ cả pilot và các phiên dự đoán trước, kể cả tài liệu ngoài split 79.
    exposed={r['document_id'] for r in data['pilot']}|{r['document_id'] for r in extra}
    candidates=near_duplicate_pairs(data['segments']+extra_segments)
    groups,by_doc=build_groups(all_docs,split,data['family_pairs']+candidates,exposed)
    reserved=reserve_holdout(documents,groups,by_doc,raw_status,holdout_documents,seed)
    old_split={r['document_id']:r['split'] for r in split}
    ready={d['document_id'] for d in documents if raw_status[d['document_id']]=='ok' and all(d.get(k,'').strip() for k in REQUIRED)}
    training_docs={d['document_id'] for d in documents if old_split.get(d['document_id'])=='train'
                   and d['document_id'] in ready and not groups[by_doc[d['document_id']]]['legacy_split_conflict']}
    excluded_ids={r['annotation_unit_id'] for r in gold+data['pilot']}
    excluded_members={k for r in gold+data['pilot'] for k in r['member_segment_ids'].split(';')}
    selected=choose_training_units(data['units'],training_docs,excluded_ids,excluded_members,train_count,seed)
    selected_ids={r['annotation_unit_id'] for r in selected}
    selected_mapping=[r for r in data['mapping'] if r['annotation_unit_id'] in selected_ids]
    for unit in selected:
        mapped=[r for r in selected_mapping if r['annotation_unit_id']==unit['annotation_unit_id']]
        if {r['segment_id'] for r in mapped}!=set(unit['member_segment_ids'].split(';')) or any(r['document_id']!=unit['document_id'] for r in mapped):
            raise ValueError('Mapping unit mới không khớp nguồn.')
    by_source=defaultdict(list)
    for s in data['segments']:
        if old_split.get(s['document_id'])=='train':by_source[s['document_id']].append(s)
    reused=[r for r in gold if old_split.get(r['document_id'])=='train']
    reuse_context=[dict(**derive_context(r,by_source[r['document_id']]),task_present=r['task_present'],commune_relevance=r['commune_relevance'],
        original_label_status=r['label_status'],group_review_required=groups[by_doc[r['document_id']]]['legacy_split_conflict'],
        research_status='DERIVED_CONTEXT_FROM_EXISTING_TRAIN_GOLD_NOT_NEW_GOLD') for r in reused]
    new_context=[derive_context(r,by_source[r['document_id']]) for r in selected]
    stamp=f'{datetime.now(timezone.utc):%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:8]}'
    output=root/'data/annotations/research_refresh'/stamp
    output.mkdir(parents=True,exist_ok=False)
    forms=[{k:r.get(k,'') if k not in LABEL_FIELDS else '' for k in FORM_FIELDS} for r in selected]
    csv_new(output/'train_review_A.csv',FORM_FIELDS,forms)
    csv_new(output/'train_review_B.csv',FORM_FIELDS,forms)
    csv_new(output/'train_sampling_audit.csv',['annotation_unit_id','document_id','sampling_stratum','research_status'],
            [dict(annotation_unit_id=r['annotation_unit_id'],document_id=r['document_id'],sampling_stratum=stratum(r),research_status='SAMPLING_HEURISTIC_NOT_LABEL') for r in selected])
    csv_new(output/'train_unit_mapping.csv',list(data['mapping'][0]),selected_mapping)
    for name,rows in [('train_existing_with_context.jsonl',reuse_context),('train_new_context.jsonl',new_context)]:
        with (output/name).open('x',encoding='utf-8') as f:
            for row in rows:f.write(json.dumps(row,ensure_ascii=False)+'\n')
    holdout=[]
    for d in documents:
        group=by_doc[d['document_id']]
        if group in reserved:
            holdout.append(dict(document_id=d['document_id'],filename=d['filename'],file_sha256=d['file_sha256'],
                proposed_group_id=group,raw_status=raw_status[d['document_id']],
                **{k:d.get(k,'') for k in REQUIRED},reviewer_id='',review_status='needs_review',
                missing_fields=';'.join(k for k in REQUIRED if not d.get(k,'').strip()),
                group_review_status='needs_review',research_status='RESERVED_HOLDOUT_CANDIDATE_NOT_GOLD_NOT_READY'))
    holdout_fields=['document_id','filename','file_sha256','proposed_group_id','raw_status',*REQUIRED,'reviewer_id','review_status',
                    'missing_fields','group_review_status','research_status']
    csv_new(output/'holdout_metadata_review.csv',holdout_fields,holdout)
    partition=[]
    for d in documents:
        group=groups[by_doc[d['document_id']]]
        role=('legacy_'+old_split[d['document_id']] if d['document_id'] in old_split else
              'reserved_new_holdout' if group['group_id'] in reserved else
              'exposed_or_linked_group' if group['exposed'] else 'development_pool_pending_metadata')
        partition.append(dict(document_id=d['document_id'],proposed_group_id=group['group_id'],preparation_role=role,
            raw_status=raw_status[d['document_id']],metadata_ready=str(int(d['document_id'] in ready)),
            legacy_split_conflict=str(int(group['legacy_split_conflict'])),group_review_status='needs_review'))
    csv_new(output/'document_partition_proposal.csv',list(partition[0]),partition)
    csv_new(output/'near_duplicate_review.csv',['document_id_a','document_id_b','reason','jaccard','containment','review_status'],candidates)
    group_rows=[dict(proposed_group_id=g['group_id'],members=';'.join(g['members']),legacy_splits=';'.join(g['legacy_splits']),
                     conflict=str(int(g['legacy_split_conflict'])),group_review_status='needs_review') for g in groups.values() if g['legacy_split_conflict']]
    csv_new(output/'group_conflict_review.csv',['proposed_group_id','members','legacy_splits','conflict','group_review_status'],group_rows)
    summary=dict(research_status='DRAFT_RESEARCH_REFRESH_NOT_GOLD_NOT_FINAL_SPLIT',documents=len(documents),
        raw_source_counts=dict(Counter(raw_status.values())),legacy_split_documents=len(split),
        metadata_ready_documents=len(ready),metadata_ready_outside_legacy_split=sum(d not in old_split for d in ready),
        new_near_duplicate_candidate_pairs=len(candidates),legacy_group_conflicts=len(group_rows),
        reused_train_units=len(reused),reused_train_needing_group_review=sum(r['group_review_required'] for r in reuse_context),
        reused_train_whitespace_alignment=sum(r['source_alignment']!='exact' for r in reuse_context),
        requested_train_proposals=train_count,new_train_proposals=len(forms),new_train_documents=len({r['document_id'] for r in forms}),
        requested_holdout_documents=holdout_documents,reserved_holdout_documents=len(holdout),
        reserved_holdout_groups=len(reserved),holdout_metadata_ready=sum(not r['missing_fields'] for r in holdout),
        holdout_gold_units=0,new_approved_train_labels=0,
        train_sampling_strata=dict(Counter(stratum(r) for r in selected)),
        caveat='Similarity/group/sample sizes are proposals; human review and permission verification required before promotion.')
    json_new(output/'summary.json',summary)
    manifest=dict(created_utc=datetime.now(timezone.utc).isoformat(),seed=seed,source_paths=INPUTS,source_hashes=hashes,
        context_policy=VERSION,code_sha256=sha(Path(__file__)),context_code_sha256=sha(root/'scripts/e2_context.py'),
        exposure_nodes=len(extra),grouping='family + raw hash + old split groups + existing links + normalized word5 near-duplicate candidates',
        sampling_policy='DRAFT 120 train units max 4/doc, 4 heuristic strata; DRAFT 24 holdout docs by complete groups',
        groups_pending_human_review=True,no_models_run=True,old_test_used_for_new_training=False,
        reserved_groups=sorted(reserved),output_hashes={p.name:sha(p) for p in output.iterdir() if p.is_file()})
    # Kiểm tra lại mọi CSV/nguồn đã đọc; không đè lại output nếu trạng thái đã đổi.
    if any(sha(root/v)!=hashes[k] for k,v in INPUTS.items()):raise ValueError('Nguồn thay đổi khi chuẩn bị; không nghiệm thu proposal.')
    for d in documents:
        if d['document_id'] in {r['document_id'] for r in forms+holdout} and sha(root/d['filename'])!=d['file_sha256']:
            raise ValueError('Nguồn của lô review đã đổi hash.')
    json_new(output/'preparation_manifest.json',manifest)
    print(json.dumps(dict(output=str(output.relative_to(root)),**summary),ensure_ascii=True,indent=2),flush=True)
    return output,summary


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--train-units',type=int,default=120)
    parser.add_argument('--holdout-documents',type=int,default=24)
    parser.add_argument('--seed',type=int,default=20261207)
    args=parser.parse_args()
    if min(args.train_units,args.holdout_documents)<1:parser.error('Số mẫu phải dương.')
    prepare(train_count=args.train_units,holdout_documents=args.holdout_documents,seed=args.seed)
