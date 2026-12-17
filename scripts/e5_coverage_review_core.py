"""Phiên review ngoại lệ E5 riêng, có lock/backup/audit; không sửa gold gốc."""
import copy
import json
import re
import shutil
import uuid
from datetime import date, datetime, timezone
from pathlib import Path

import prepare_e5_coverage_packet as packet
import holdout_annotation_core as human
import target_field_packet as spans
from supplement_review_core import FieldSourceError
from task_gold_core import validate_deadline

ROOT=packet.ROOT
DEFAULT_PACKET=ROOT/'data/annotations/e5_coverage_packets/20261216_source_review_v1'
DEFAULT_SPEC=ROOT/'evidence/e5_coverage_audits/20261216_visual_findings/coverage_spec_PENDING.json'
DIRECTORY='desktop_review'


class Session:
    def __init__(self,folder=DEFAULT_PACKET,spec_path=DEFAULT_SPEC,root=ROOT):
        self.root=Path(root).resolve();self.folder=Path(folder).resolve();self.spec_path=Path(spec_path).resolve()
        if not self.spec_path.is_relative_to(self.root):raise ValueError('Spec nằm ngoài workspace.')
        if not self.folder.is_relative_to(self.root/'data/annotations/e5_coverage_packets'):
            raise ValueError('Chỉ mở gói ngoại lệ E5, không mở lô TRAIN.')
        self.manifest=json.loads((self.folder/'packet_manifest.json').read_text(encoding='utf-8'))
        self.spec=json.loads(self.spec_path.read_text(encoding='utf-8-sig'))
        self.bindings={(self.root/path).resolve():self.manifest['input_hashes'][key] for key,path in self.spec['inputs'].items()}
        self.bindings[self.spec_path]=self.manifest['spec_sha256']
        self.bindings[self.folder/'packet_manifest.json']=packet.sha(self.folder/'packet_manifest.json')
        receipt=self.root/'evidence/e5_coverage_audits/20261216_visual_findings/packet_verification.json'
        if receipt.exists():
            record=json.loads(receipt.read_text(encoding='utf-8'))
            if (self.root/record['packet']).resolve()==self.folder:
                for name,digest in record['artifact_hashes'].items():
                    if Path(name).name!=name or packet.sha(self.folder/name)!=digest:
                        raise ValueError('Gói không khớp receipt đã kiểm: '+name)
        # Đóng băng gói thực khi khởi tạo phiên; từ lần mở sau đối chiếu manifest phiên.
        for name in ['proposals_PENDING.json','summary.csv','document_screening.json','review.html']:
            path=self.folder/name
            if path.exists():self.bindings[path]=packet.sha(path)
        self.check_sources()
        inputs={k:self.root/v for k,v in self.spec['inputs'].items()}
        self.documents={r['document_id']:r for r in packet.read_csv(inputs['documents'])}
        self.segments={r['segment_id']:r for r in packet.read_csv(inputs['segments'])}
        self.units=packet.read_csv(inputs['units']);self.inherited=packet.read_csv(inputs['gold'])
        self.rows={}
        for original in json.loads((self.folder/'proposals_PENDING.json').read_text(encoding='utf-8')):
            row=copy.deepcopy(original);key=row['proposal_id'];doc=row['document_id']
            refs=[dict(segment_id=s['segment_id'],start=0,end=len(s['segment_text']),
                source_location=s['source_location'],coordinate='raw_segment_text') for s in self.segments.values()
                if s['document_id']==doc and s['segment_text']]
            row.update(task_id=key,action='keep',role_evidence=[],human_normalized_task_text=False,
                context_refs=refs,context_text=spans.literal(refs,self.segments),
                routing=dict(mode='pending',gold_unit='',checked=False))
            if key in self.rows:raise ValueError('Trùng proposal ID.')
            self.rows[key]=row
        config=self.root/'config/units.json'
        self.config=json.loads(config.read_text(encoding='utf-8')) if config.exists() else {'units':[]}
        self.catalog={u['unit_id']:u for u in self.config['units']}
        if config.exists():self.bindings[config]=packet.sha(config)
        for unit in self.catalog.values():
            if unit.get('source_file'):
                path=(self.root/unit['source_file']).resolve()
                self.bindings[path]=unit['source_sha256']
        self.check_sources()
        self.path=self.folder/DIRECTORY;self.state_path=self.path/'state.json';self.lock=None
        self.packet_hash=packet.sha(self.folder/'packet_manifest.json')
        if self.path.exists():
            working=json.loads((self.path/'working_manifest.json').read_text(encoding='utf-8'))
            if working['packet_sha256']!=self.packet_hash:raise ValueError('Phiên thuộc bản gói khác.')
            self.bindings={self.root/name:digest for name,digest in working['source_hashes'].items()}
            self.check_sources()
            self.state=json.loads(self.state_path.read_text(encoding='utf-8'))
            self.expected_hash=packet.sha(self.state_path)
            audit=self.path/'audit.jsonl'
            events=[json.loads(s) for s in audit.read_text(encoding='utf-8').splitlines()] if audit.exists() else []
            committed=[e for e in events if e.get('phase')=='committed']
            expected=committed[-1]['after_sha256'] if committed else working['initial_state_sha256']
            if self.expected_hash!=expected:raise ValueError('State khác audit; không ghi đè.')
        else:
            self.path.mkdir(parents=False,exist_ok=False)
            self.state=dict(revision=0,reviews={},preferred_reviewer='',last_task_id=None)
            human.write_json(self.state_path,self.state);self.expected_hash=packet.sha(self.state_path)
            human.write_json(self.path/'working_manifest.json',dict(packet_sha256=self.packet_hash,
                initial_state_sha256=self.expected_hash,
                source_hashes={str(p.relative_to(self.root)):h for p,h in self.bindings.items()},
                purpose='E5_COVERAGE_REVIEW_ONLY_NOT_GOLD',human_reviews_created=0))
        for key,record in self.state['reviews'].items():
            if key not in self.rows or not record.get('reviewer_id') or not record.get('source_checked'):
                raise ValueError('Review thiếu reviewer/xác nhận hoặc ID ngoài gói.')
            self.validate(record['edit'])

    def check_sources(self):
        for path,digest in self.bindings.items():
            if not path.is_relative_to(self.root) or packet.sha(path)!=digest:
                raise ValueError('Nguồn/gói đã đổi: '+path.name)

    def open(self):
        self.lock=human.io.acquire_lock(self.state_path)
        try:self.check_sources()
        except Exception:self.close();raise

    def close(self):
        human.io.release_lock(self.lock);self.lock=None

    def source(self,document_id):
        document=self.documents[document_id];path=(self.root/document['filename']).resolve()
        if not path.is_file():path=(self.root/'data/raw'/document['filename']).resolve()
        if not path.is_relative_to(self.root) or packet.sha(path)!=document['file_sha256']:
            raise ValueError('PDF nguồn thiếu/khác hash.')
        return path

    def row(self,key):
        row=copy.deepcopy(self.rows[key])
        if key in self.state['reviews']:row.update(copy.deepcopy(self.state['reviews'][key]['edit']))
        return row

    def progress(self):
        records=list(self.state['reviews'].values())
        return dict(tasks=len(self.rows),reviewed=len(records),pending=len(self.rows)-len(records),
            kept=sum(r['edit']['action']=='keep' for r in records),excluded=sum(r['edit']['action']=='exclude' for r in records),
            reused_old=len(self.inherited),revision=self.state['revision'],
            routing_pending=sum(r['edit']['action']=='keep' and r['edit']['fields']['commune_relevance']=='1'
                and r['edit']['routing']['mode']=='pending' for r in records))

    def selection(self,key,start,end):
        row=self.row(key);text=row['context_text']
        if not 0<=start<end<=len(text):raise ValueError('Vùng chọn ngoài nguồn.')
        while start<end and text[start].isspace():start+=1
        while end>start and text[end-1].isspace():end-=1
        if start==end:raise ValueError('Chọn vùng có chữ.')
        refs=spans.external.project_spans(row['context_refs'],{'selected':[[start,end]]},{})['selected']
        return spans.literal(refs,self.segments),refs

    def make_edit(self,key,fields,chosen=None,role_refs=None,action='keep',normalized=False,routing=None):
        current=self.row(key)
        if set(fields)-set(human.FIELDS):raise ValueError('Field ngoài schema.')
        values={k:str(fields.get(k,current['fields'].get(k,''))) for k in human.FIELDS}
        edit=dict(task_id=key,fields=values,evidence={},role_evidence=[],action=action,
            human_normalized_task_text=bool(normalized),routing=routing or current['routing'])
        if action=='exclude':self.validate(edit);return edit
        chosen=chosen or {}
        def locate(value,field,old_refs):
            if not value:return []
            if old_refs and packet.literal(old_refs,self.segments,current['document_id'])==value:return copy.deepcopy(old_refs)
            matches=list(re.finditer(re.escape(value),current['context_text']))
            if len(matches)!=1:raise FieldSourceError(field,len(matches))
            return self.selection(key,*matches[0].span())[1]
        for field in packet.fields.LITERAL:
            if field=='task_text' and normalized:edit['evidence'][field]=[];continue
            edit['evidence'][field]=locate(values[field],field,chosen.get(field) or current['evidence'].get(field,[]))
        if values['actor_role'] in {'chủ trì','phối hợp'}:
            refs=role_refs or current.get('role_evidence',[])
            if refs and spans.literal(refs,self.segments).lower()==values['actor_role']:edit['role_evidence']=refs
            else:
                matches=list(re.finditer(re.escape(values['actor_role']),current['context_text'],re.I))
                if len(matches)!=1:raise FieldSourceError('actor_role',len(matches))
                edit['role_evidence']=self.selection(key,*matches[0].span())[1]
        self.validate(edit);return edit

    def validate(self,edit):
        key=edit['task_id']
        if key not in self.rows or set(edit)-{'task_id','fields','evidence','role_evidence','action','human_normalized_task_text','routing'}:
            raise ValueError('ID/schema review không hợp lệ.')
        if edit['action'] not in {'keep','exclude'}:raise ValueError('Chọn giữ hoặc loại.')
        if edit['action']=='exclude':return
        values=edit['fields'];document=self.rows[key]['document_id']
        if set(values)!=set(human.FIELDS):raise ValueError('Review thiếu/thừa field trong schema.')
        if not values['source_text'].strip() or not values['task_text'].strip():raise ValueError('Cần quote và nội dung task.')
        if values['commune_relevance'] not in {'0','1'}:raise ValueError('Chọn phạm vi0 hoặc1 trước khi giữ task.')
        for field in packet.fields.LITERAL:
            if field=='task_text' and edit['human_normalized_task_text']:continue
            if packet.literal(edit['evidence'].get(field,[]),self.segments,document)!=values[field]:
                raise ValueError('Field/span không khớp: '+field)
        if values['actor_role'] not in packet.fields.ROLES:raise ValueError('Vai trò ngoài danh sách.')
        if values['actor_role'] and not values['source_actor']:raise ValueError('Có vai trò thì phải xác định chủ thể liên kết.')
        if values['actor_role'] in {'chủ trì','phối hợp'}:
            raw_role=packet.literal(edit['role_evidence'],self.segments,document)
            if raw_role.lower()!=values['actor_role']:raise ValueError('Vai trò không khớp chữ nguồn.')
        if values['deadline_type'] not in packet.fields.TYPES:raise ValueError('Loại hạn ngoài danh sách.')
        validate_deadline(values)
        route=edit['routing'];mode=route['mode'];unit=route.get('gold_unit','')
        if mode not in {'pending','assigned','abstain','outside_scope'}:raise ValueError('Trạng thái phòng không hợp lệ.')
        if values['commune_relevance']=='0' and (unit or mode!='outside_scope'):raise ValueError('Ngoài cấp xã phải để ngoài phạm vi, không gán phòng.')
        if values['commune_relevance']=='1' and mode=='outside_scope':raise ValueError('Task cấp xã không chọn ngoài phạm vi.')
        if mode=='assigned':
            if unit not in self.catalog or not route.get('checked'):raise ValueError('Chọn phòng hợp lệ và xác nhận đã rà căn cứ.')
            when=route.get('routing_as_of','');date.fromisoformat(when)
            department=self.catalog[unit]
            if (not self.config.get('confirmed') or not department.get('valid_from') or when<department['valid_from']
                    or department.get('valid_to') and when>department['valid_to']):
                raise ValueError('Danh mục/phòng chưa có hiệu lực ở thời điểm phân luồng.')
        elif unit:raise ValueError('Chưa giao phòng thì không lưu mã phòng.')

    def save(self,edit,reviewer,rationale,checked):
        if not self.lock or not self.lock.is_file():raise ValueError('Chưa khóa phiên ghi.')
        if not checked or not reviewer.strip() or not rationale.strip():raise ValueError('Cần mã người duyệt, lý do và xác nhận rà nguồn.')
        self.validate(edit);self.check_sources()
        if packet.sha(self.state_path)!=self.expected_hash:raise ValueError('Phiên đã đổi; không ghi đè.')
        stamp=datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f')+'_'+uuid.uuid4().hex[:6]
        backup=self.path/'backups'/(stamp+'.json');backup.parent.mkdir(exist_ok=True)
        shutil.copy2(self.state_path,backup)
        if packet.sha(backup)!=self.expected_hash:raise ValueError('Backup không khớp state.')
        state=copy.deepcopy(self.state);key=edit['task_id']
        state['reviews'][key]=dict(edit=copy.deepcopy(edit),reviewer_id=reviewer.strip(),rationale=rationale.strip(),
            source_checked=True,field_absences_checked=edit['action']=='keep',updated_utc=human.now())
        state.update(revision=state['revision']+1,last_task_id=key,preferred_reviewer=reviewer.strip())
        event=dict(action='save_E5_exception_human_review',ids=[key],reviewer_id=reviewer.strip(),utc=human.now(),
            before_sha256=self.expected_hash,backup=backup.name,revision=state['revision'])
        human.io.append_audit(self.path/'audit.jsonl',dict(event,phase='before_write'))
        human.write_json(self.state_path,state);self.state=state;self.expected_hash=packet.sha(self.state_path)
        human.io.append_audit(self.path/'audit.jsonl',dict(event,phase='committed',after_sha256=self.expected_hash))

    def export(self):
        self.check_sources()
        if not self.lock or packet.sha(self.state_path)!=self.expected_hash:raise ValueError('Phiên chưa khóa hoặc đã thay đổi.')
        folder=self.path/'exports'/datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f')
        folder.mkdir(parents=True,exist_ok=False)
        human.write_json(folder/'review_decisions.json',dict(scope='E5_REVIEW_DECISIONS_NOT_MERGED_GOLD',
            packet_sha256=self.packet_hash,state_sha256=self.expected_hash,progress=self.progress(),
            reviews=self.state['reviews'],original_gold_modified=False,semantic_coverage_approved=False))
        return folder
