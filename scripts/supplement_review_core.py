"""Lưu review desktop riêng cho mẫu TRAIN mới: lock, backup, audit, resume và ghép cuối."""
import copy
import json
import re
import shutil
import uuid
from datetime import datetime,timezone
from pathlib import Path

import supplement_training_fields as supplement

packet=supplement.packet
ROOT=supplement.ROOT
DEFAULT_PACKET=ROOT/'data/annotations/task_field_packets/20261216_005417_train_supplement_e1145a'
DIRECTORY='desktop_review'
FIELD_NAMES=dict(source_text='Quote nguồn',task_text='Nội dung nhiệm vụ',source_actor='Chủ thể',
                 actor_role='Vai trò',deadline_raw='Thời hạn nguyên văn',deliverable='Sản phẩm')


class FieldSourceError(ValueError):
    def __init__(self,field,occurrences):
        self.field,self.occurrences=field,occurrences
        label='Ô “'+FIELD_NAMES[field]+'”' if field in FIELD_NAMES else 'Cụm chữ'
        reason=(f'xuất hiện {occurrences} lần trong context nguồn' if occurrences else 'chưa khớp nguyên văn ở context nguồn')
        hint='Bôi chọn đúng chữ trong NGUỒN CHỮ, chọn tên ô rồi bấm Chọn nguồn → Điền.'
        if field=='actor_role' and not occurrences:hint+=' Nếu nguồn không nêu vai trò thì để trống ô Vai trò.'
        if field=='task_text' and not occurrences:hint+=' Nếu bạn chủ động diễn đạt lại, tick ô Nội dung là diễn đạt lại.'
        super().__init__(label+' '+reason+'.\n\n'+hint+'\nCác phần đang sửa vẫn được giữ trong cửa sổ.')


def initialize(folder=DEFAULT_PACKET,root=ROOT):
    folder,root=Path(folder).resolve(),Path(root).resolve()
    _,_,new,_=supplement.check(folder,root)
    path=folder/DIRECTORY
    lock=packet.core.human.io.acquire_lock(path)
    try:
        if path.exists():return path
        stage=folder/('.desktop_review_'+uuid.uuid4().hex+'.tmp');stage.mkdir()
        state=dict(version=1,revision=0,reviews={},drafts={},last_task_id=new[0]['task_id'],preferred_reviewer='')
        packet.core.human.write_json(stage/'state.json',state)
        packet.write(stage/'working_manifest.json',dict(created_utc=packet.core.human.now(),
            packet_manifest_sha256=packet.core.human.io.sha256(folder/'packet_manifest.json'),
            initial_state_sha256=packet.core.human.io.sha256(stage/'state.json'),new_task_ids=[r['task_id'] for r in new]))
        stage.rename(path)
    finally:packet.core.human.io.release_lock(lock)
    return path


class Session:
    def __init__(self,folder=DEFAULT_PACKET,root=ROOT):
        self.folder,self.root=Path(folder).resolve(),Path(root).resolve()
        self.manifest,self.inherited,self.new,self.segments=supplement.check(self.folder,self.root)
        self.rows={r['task_id']:r for r in self.new}
        self.documents={r['document_id']:r for r in packet.core.human.io.read_csv_rows(self.folder/'source_documents.csv',True)[1]}
        self.path=self.folder/DIRECTORY
        self.state_path=self.path/'state.json'
        self.working=packet.core.human.read_json(self.path/'working_manifest.json')
        self.working_hash=packet.core.human.io.sha256(self.path/'working_manifest.json')
        self.packet_hash=packet.core.human.io.sha256(self.folder/'packet_manifest.json')
        self.expected_hash=packet.core.human.io.sha256(self.state_path)
        self.state=packet.core.human.read_json(self.state_path)
        self.lock=None
        self.check_sources(full=True)
        if set(self.working['new_task_ids'])!=set(self.rows):raise ValueError('Review không khớp 100 ID mới.')
        committed=[]
        if (self.path/'audit.jsonl').exists():
            committed=[json.loads(line) for line in (self.path/'audit.jsonl').read_text(encoding='utf-8').splitlines()
                       if line.strip() and json.loads(line).get('phase')=='committed']
        recorded=committed[-1]['after_sha256'] if committed else self.working['initial_state_sha256']
        if recorded!=self.expected_hash:raise ValueError('Review state khác nhật ký, không tự ghi đè.')
        for key,review in self.state['reviews'].items():
            if key not in self.rows or not review.get('source_checked') or not review.get('reviewer_id'):
                raise ValueError('Review chứa ID ngoài lô hoặc thiếu xác nhận người.')
            row=self.row(key)
            if row['action']=='keep':packet.validate_record(row,self.segments)

    def dependency_stats(self):
        paths=[self.root/name for name in self.manifest['source_bindings']]
        paths += [self.folder/name for name in self.manifest['outputs']]
        paths += [self.folder/'packet_manifest.json']
        return {str(path):(path.stat().st_size,path.stat().st_mtime_ns,path.stat().st_ctime_ns,path.stat().st_ino) for path in paths}

    def check_sources(self,full=False):
        if (packet.core.human.io.sha256(self.folder/'packet_manifest.json')!=self.working['packet_manifest_sha256']
                or packet.core.human.io.sha256(self.path/'working_manifest.json')!=self.working_hash):
            raise ValueError('Gói/manifest đã thay đổi, mở lại để kiểm tra.')
        before=self.dependency_stats()
        # Save nhanh khi snapshot bất biến; vẫn kiểm SHA state mỗi giao dịch,
        # kiểm toàn bộ source hash lúc mở/hoàn tất hoặc khi metadata file đổi.
        if full or before!=getattr(self,'_source_stats',None):
            supplement.check(self.folder,self.root)
            after=self.dependency_stats()
            if before!=after:raise ValueError('Nguồn thay đổi trong lúc kiểm, chưa lưu review.')
            self._source_stats=after

    def open(self):
        self.lock=packet.core.human.io.acquire_lock(self.state_path)
        try:
            self.check_sources()
            if packet.core.human.io.sha256(self.state_path)!=self.expected_hash:raise ValueError('Phiên đã đổi, mở lại tool.')
        except Exception:
            self.close();raise

    def close(self):
        packet.core.human.io.release_lock(self.lock);self.lock=None

    def source(self,document_id):
        doc=self.documents[document_id];path=(self.root/doc['filename']).resolve()
        if not path.is_relative_to(self.root) or not path.is_file() or packet.core.human.io.sha256(path)!=doc['file_sha256']:
            raise ValueError('Bản gốc thiếu hoặc khác hash.')
        return path

    def row(self,key):
        row=copy.deepcopy(self.rows[key])
        saved=self.state['reviews'].get(key) or self.state['drafts'].get(key)
        if saved:
            edit=saved['edit']
            row['fields'].update(edit['fields']);row['evidence'].update(edit['evidence'])
            for field in ['role_evidence','action','human_normalized_task_text']:
                if field in edit:row[field]=copy.deepcopy(edit[field])
        return row

    @staticmethod
    def apply_edit(row,edit):
        if set(edit)-{'task_id','fields','evidence','role_evidence','action','human_normalized_task_text'}:
            raise ValueError('Không sửa ID/split/nguồn ngoài các trường cho phép.')
        if set(edit.get('fields',{}))-set(packet.core.human.FIELDS):raise ValueError('Field ngoài schema.')
        row=copy.deepcopy(row)
        row['fields'].update(edit.get('fields',{}));row['evidence'].update(edit.get('evidence',{}))
        for field in ['role_evidence','action','human_normalized_task_text']:
            if field in edit:row[field]=copy.deepcopy(edit[field])
        return row

    def progress(self):
        reviewed=self.state['reviews']
        return dict(tasks=len(self.rows),reviewed=len(reviewed),pending=len(self.rows)-len(reviewed),
            kept=sum(r['edit']['action']=='keep' for r in reviewed.values()),
            excluded=sum(r['edit']['action']=='exclude' for r in reviewed.values()),
            reused_old=len(self.inherited),DEV=sum(r['split']=='dev' for r in self.inherited),revision=self.state['revision'])

    def selection(self,key,start,end):
        row=self.row(key);text=row['context_text']
        if not 0<=start<end<=len(text):raise ValueError('Vùng chọn nằm ngoài context nguồn.')
        while start<end and text[start].isspace():start+=1
        while end>start and text[end-1].isspace():end-=1
        if start==end:raise ValueError('Bôi chọn cụm có nội dung.')
        refs=packet.external.project_spans(row['context_refs'],{'chosen':[[start,end]]},self.segments)['chosen']
        return packet.literal(refs,self.segments),refs

    def locate(self,key,value,case_insensitive=False,field=None):
        if not value:return []
        text=self.rows[key]['context_text']
        matches=list(re.finditer(re.escape(value),text,re.I if case_insensitive else 0))
        if len(matches)!=1:raise FieldSourceError(field,len(matches))
        return self.selection(key,*matches[0].span())[1]

    def make_edit(self,key,fields,chosen_evidence=None,role_evidence=None,action='keep',normalized=False):
        if key not in self.rows:raise ValueError('Chỉ review mẫu mới, không sửa nhãn cũ/DEV.')
        current=self.row(key)
        fields={field:str(fields.get(field,current['fields'].get(field,''))) for field in packet.core.human.FIELDS}
        for field in ['actor_role','deadline_iso','deadline_type','commune_relevance']:fields[field]=fields[field].strip()
        if action=='exclude':
            return dict(task_id=key,fields=fields,evidence=copy.deepcopy(current['evidence']),
                role_evidence=copy.deepcopy(current.get('role_evidence',[])),action=action,human_normalized_task_text=normalized)
        evidence={};chosen_evidence=chosen_evidence or {}
        for field in packet.rules.LITERAL:
            value=fields[field]
            if not value:evidence[field]=[];continue
            refs=chosen_evidence.get(field) or current['evidence'].get(field,[])
            if refs and packet.literal(refs,self.segments)==value:
                evidence[field]=copy.deepcopy(refs)
            elif field=='task_text' and normalized:
                evidence[field]=[]
            else:evidence[field]=self.locate(key,value,field=field)
        role=fields['actor_role']
        role_refs=role_evidence or current.get('role_evidence',[])
        if not role:role_refs=[]
        elif not role_refs or packet.literal(role_refs,self.segments).lower()!=role:
            role_refs=self.locate(key,role,True,field='actor_role')
        edit=dict(task_id=key,fields=fields,evidence=evidence,role_evidence=role_refs,action=action,
                  human_normalized_task_text=normalized)
        candidate=copy.deepcopy(current);candidate.update(edit)
        if action not in {'keep','exclude'}:raise ValueError('Chọn giữ hoặc loại mẫu.')
        if action=='keep':packet.validate_record(candidate,self.segments)
        return edit

    def commit(self,state,action,ids,reviewer):
        if not self.lock or not self.lock.is_file():raise ValueError('Chưa khóa phiên ghi.')
        if (self.folder/'approved_fields_v1/approval_manifest.json').exists():raise ValueError('Bộ này đã chốt; giữ phiên bản nhãn đã khóa.')
        self.check_sources()
        if packet.core.human.io.sha256(self.state_path)!=self.expected_hash:raise ValueError('Có phiên khác vừa lưu; mở lại, không ghi đè.')
        stamp=f'{datetime.now(timezone.utc):%Y%m%d_%H%M%S_%f}_{uuid.uuid4().hex[:6]}'
        backup=self.path/'backups'/(stamp+'.json');backup.parent.mkdir(exist_ok=True)
        shutil.copy2(self.state_path,backup)
        if packet.core.human.io.sha256(backup)!=self.expected_hash:raise ValueError('Backup khác state trước lưu.')
        state['revision']=self.state['revision']+1
        event=dict(utc=packet.core.human.now(),action=action,ids=ids,reviewer_id=reviewer,
                   before_sha256=self.expected_hash,backup=backup.name,revision=state['revision'])
        packet.core.human.io.append_audit(self.path/'audit.jsonl',dict(event,phase='before_write'))
        packet.core.human.write_json(self.state_path,state)
        self.state,self.expected_hash=state,packet.core.human.io.sha256(self.state_path)
        packet.core.human.io.append_audit(self.path/'audit.jsonl',dict(event,phase='committed',after_sha256=self.expected_hash))

    def save(self,edit,reviewer,rationale,checked):
        if not checked or not reviewer.strip() or not rationale.strip():
            raise ValueError('Nhập mã người duyệt, lý do và xác nhận đã rà nguồn/các trường.')
        key=edit['task_id']
        if key not in self.rows:raise ValueError('ID không thuộc các mẫu mới.')
        row=self.apply_edit(self.rows[key],edit)
        if row['action'] not in {'keep','exclude'}:raise ValueError('Chọn giữ hoặc loại mẫu.')
        if row['action']=='keep':packet.validate_record(row,self.segments)
        state=copy.deepcopy(self.state)
        state['reviews'][key]=dict(edit=copy.deepcopy(edit),reviewer_id=reviewer.strip(),rationale=rationale.strip(),
            source_checked=True,updated_utc=packet.core.human.now())
        state['drafts'].pop(key,None);state['last_task_id']=key;state['preferred_reviewer']=reviewer.strip()
        self.commit(state,'review_new_TRAIN_task_fields',[key],reviewer.strip())

    def import_draft(self,path,reviewer=''):
        data=packet.core.human.read_json(Path(path))
        if data.get('candidate_sha256')!=self.manifest['outputs']['candidates.json']:
            raise ValueError('File sửa không thuộc gói này.')
        state=copy.deepcopy(self.state);seen=set()
        for edit in data['edits']:
            key=edit['task_id']
            if key not in self.rows or key in seen:raise ValueError('File sửa chứa ID ngoài mẫu mới hoặc trùng.')
            seen.add(key)
            if key in state['reviews']:raise ValueError('Đã có review lưu tại '+key+'; không tự ghi đè bằng file nháp.')
            if set(edit)-{'task_id','fields','evidence','role_evidence','action','human_normalized_task_text'}:
                raise ValueError('File sửa chứa trường ngoài schema.')
            candidate=self.apply_edit(self.rows[key],edit)
            if candidate['action'] not in {'keep','exclude'}:raise ValueError('Chọn giữ hoặc loại mẫu.')
            if candidate['action']=='keep':packet.validate_record(candidate,self.segments)
            state['drafts'][key]=dict(edit=edit)
        self.commit(state,'import_HTML_edits_as_draft_not_review',sorted(seen),reviewer.strip())

    def export(self):
        if self.progress()['pending']:raise ValueError('Cần chốt hết các mẫu mới trước khi xuất bản đã rà.')
        if not self.lock or not self.lock.is_file():raise ValueError('Chưa khóa phiên ghi.')
        self.check_sources(full=True)
        if packet.core.human.io.sha256(self.state_path)!=self.expected_hash:raise ValueError('State vừa thay đổi.')
        folder=self.path/'exports'/f'{datetime.now(timezone.utc):%Y%m%d_%H%M%S_%f}'
        folder.mkdir(parents=True,exist_ok=False)
        decisions=folder/'review_decisions.json'
        packet.write(decisions,dict(candidate_sha256=self.manifest['outputs']['candidates.json'],
            edits=[self.state['reviews'][r['task_id']]['edit'] for r in self.new]))
        provenance=folder/'review_provenance.json'
        packet.write(provenance,dict(packet_manifest_sha256=self.packet_hash,state_sha256=self.expected_hash,
            decisions_sha256=packet.core.human.io.sha256(decisions),reviews=self.state['reviews']))
        return decisions,provenance

    def finish(self,reviewer,rationale):
        if not reviewer.strip() or not rationale.strip():raise ValueError('Cần mã người nghiệm thu và lý do.')
        decisions,provenance=self.export()
        result=supplement.accept(self.folder,self.packet_hash,reviewer,rationale,
            'Người duyệt bấm chốt bộ nhãn sau khi đã lưu review đủ mọi mẫu mới trong tool desktop.',
            decisions=decisions,root=self.root,gui_review=provenance)
        return result
