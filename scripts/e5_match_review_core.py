"""Review matching E5 một-một; giữ inventory, backup/audit và không tự tính metric."""
import copy
import csv
import json
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

import e5_matching as matching
import e5_pipeline as pipeline
import holdout_annotation_core as human

ROOT=pipeline.ROOT
DEFAULT=ROOT/'results/e5_pipeline/20261217_frozen_v1/matching_final_reference'


class Session:
    def __init__(self,folder=DEFAULT,root=ROOT):
        self.root=Path(root).resolve();self.folder=Path(folder).resolve();self.lock=None
        if not self.folder.is_relative_to(self.root/'results'):raise ValueError('Matching ngoài results.')
        manifest=self.folder/'matching_manifest.json';self.manifest=json.loads(manifest.read_text(encoding='utf-8'))
        self.bindings={str(manifest.relative_to(self.root)):pipeline.sha(manifest)}
        self.bindings.update({str((self.folder/n).relative_to(self.root)):h for n,h in self.manifest['outputs'].items()})
        pipeline.check(self.bindings,self.root)
        self.gold={r['task_id']:r for r in json.loads((self.folder/'gold_reference.json').read_text(encoding='utf-8')) if r['commune_relevance']=='1'}
        self.pred={r['task_id']:r for r in json.loads((self.folder/'predictions.json').read_text(encoding='utf-8'))}
        initial=json.loads((self.folder/'matches_PENDING.json').read_text(encoding='utf-8'))
        matching.assert_inventory(list(self.gold.values()),list(self.pred.values()),initial)
        self.path=self.folder/'desktop_review';self.state_path=self.path/'state.json'
        if self.path.exists():
            self.state=json.loads(self.state_path.read_text(encoding='utf-8'))
            self.expected=pipeline.sha(self.state_path)
            w=json.loads((self.path/'working_manifest.json').read_text(encoding='utf-8'))
            if w['bindings']!=self.bindings:raise ValueError('Matching/reference khác phiên đang rà.')
            audit=self.path/'audit.jsonl'
            events=[json.loads(s) for s in audit.read_text(encoding='utf-8').splitlines()] if audit.exists() else []
            committed=[e for e in events if e['phase']=='committed']
            if self.expected!=(committed[-1]['after_sha256'] if committed else w['initial_sha256']):raise ValueError('State khác audit.')
        else:
            self.path.mkdir()
            preferred=next((r.get('reviewer_id') for r in self.gold.values() if r.get('reviewer_id')),'')
            self.state=dict(revision=0,links={r['gold_task_id']:r['pred_task_id'] for r in initial if r['gold_task_id']},
                reviews={},document_checks={},preferred_reviewer=preferred,last_row=None)
            human.write_json(self.state_path,self.state);self.expected=pipeline.sha(self.state_path)
            human.write_json(self.path/'working_manifest.json',dict(bindings=self.bindings,initial_sha256=self.expected,human_reviews_created=0))
        self.validate_state(self.state)
        lock_path=self.folder.parent/'selection_lock.json'
        self.documents={d['document_id']:d for d in json.loads(lock_path.read_text(encoding='utf-8'))['documents']} if lock_path.exists() else {}
        prediction_manifest=self.folder.parent/'prediction_manifest.json';self.pipeline_manifest=None
        if prediction_manifest.exists():
            if pipeline.sha(prediction_manifest)!=self.manifest['prediction_manifest_sha256']:raise ValueError('Manifest suy luận đã đổi.')
            self.pipeline_manifest=json.loads(prediction_manifest.read_text(encoding='utf-8'))
            if pipeline.sha(lock_path)!=self.pipeline_manifest['selection_lock_sha256']:raise ValueError('Lock suy luận đã đổi.')

    def open(self):
        self.lock=human.io.acquire_lock(self.state_path)
        try:pipeline.check(self.bindings,self.root)
        except Exception:self.close();raise

    def close(self):human.io.release_lock(self.lock);self.lock=None

    def rows(self,state=None):
        state=state or self.state;rows={};used=set()
        for gid,pid in state['links'].items():
            g=self.gold[gid];p=self.pred.get(pid)
            rows['G:'+gid]=matching.row(g,p,matching.similarity(g,p) if p else 0.)
            if pid:used.add(pid)
        for pid,p in self.pred.items():
            if pid not in used:rows['P:'+pid]=matching.row(None,p,0.)
        return rows

    def validate_state(self,state):
        if set(state['links'])!=set(self.gold):raise ValueError('Thiếu/thừa gold trong links.')
        values=[p for p in state['links'].values() if p]
        if len(values)!=len(set(values)) or any(p not in self.pred for p in values):raise ValueError('Prediction bị dùng lặp/không tồn tại.')
        for gid,pid in state['links'].items():
            if pid and self.gold[gid]['document_id']!=self.pred[pid]['document_id']:raise ValueError('Ghép khác văn bản.')
        rows=self.rows(state);matching.assert_inventory(list(self.gold.values()),list(self.pred.values()),list(rows.values()))
        if set(state['reviews'])-set(rows):raise ValueError('Review có row đã không còn tồn tại.')

    def commit(self,state,action,ids,reviewer):
        if not self.lock:raise ValueError('Chưa khóa phiên ghi.')
        pipeline.check(self.bindings,self.root)
        if pipeline.sha(self.state_path)!=self.expected:raise ValueError('Phiên đã thay đổi.')
        self.validate_state(state)
        stamp=datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f')+'_'+uuid.uuid4().hex[:6]
        backup=self.path/'backups'/(stamp+'.json');backup.parent.mkdir(exist_ok=True);shutil.copy2(self.state_path,backup)
        if pipeline.sha(backup)!=self.expected:raise ValueError('Backup không khớp.')
        state['revision']=self.state['revision']+1;state['preferred_reviewer']=reviewer.strip()
        event=dict(action=action,ids=ids,reviewer_id=reviewer.strip(),before_sha256=self.expected,revision=state['revision'],backup=backup.name)
        human.io.append_audit(self.path/'audit.jsonl',dict(event,phase='before_write'))
        human.write_json(self.state_path,state);self.state=state;self.expected=pipeline.sha(self.state_path)
        human.io.append_audit(self.path/'audit.jsonl',dict(event,phase='committed',after_sha256=self.expected))

    def set_pair(self,gid,pid,reviewer):
        if not reviewer.strip():raise ValueError('Nhập mã người duyệt.')
        if gid not in self.gold or pid and pid not in self.pred:raise ValueError('ID ghép sai.')
        if pid and self.gold[gid]['document_id']!=self.pred[pid]['document_id']:raise ValueError('Không ghép khác văn bản.')
        state=copy.deepcopy(self.state);before=self.rows(state)
        for other,value in list(state['links'].items()):
            if pid and value==pid and other!=gid:state['links'][other]=''
        state['links'][gid]=pid;after=self.rows(state)
        changed={k for k in set(before)|set(after) if before.get(k)!=after.get(k)}
        for key in changed:state['reviews'].pop(key,None)
        state['last_row']='G:'+gid
        self.commit(state,'human_edit_pair_invalidate_changed_reviews',sorted(changed),reviewer)

    def save(self,key,flags,reviewer,rationale,checked):
        if not reviewer.strip() or not rationale.strip() or not checked:raise ValueError('Cần reviewer/lý do và xác nhận đã đối chiếu.')
        row=self.rows()[key];paired=bool(row['gold_task_id'] and row['pred_task_id'])
        if set(flags)!=set(matching.evaluation.MATCH_FIELDS):raise ValueError('Thiếu tiêu chí đánh giá.')
        if paired:
            for field,value in flags.items():
                if field=='unit_correct' and self.gold[row['gold_task_id']]['routing_status']=='pending':
                    if value!='':raise ValueError('Phòng gold đang chờ, chưa chốt đúng/sai phòng.')
                elif value not in {'0','1'}:raise ValueError('Chọn đúng/sai cho đủ tiêu chí.')
            if flags['unit_correct']=='1':
                g=self.gold[row['gold_task_id']];p=self.pred[row['pred_task_id']]
                if p.get('pred_unit','')!=g.get('gold_unit','') or (not g.get('gold_unit') and not p.get('abstain')):
                    raise ValueError('Phòng prediction khác phòng gold; không đánh dấu đúng phòng.')
        state=copy.deepcopy(self.state)
        state['reviews'][key]=dict(flags=flags,reviewer_id=reviewer.strip(),rationale=rationale.strip(),source_checked=True,
            gold_task_id=row['gold_task_id'],pred_task_id=row['pred_task_id'],reviewed_utc=human.now())
        state['last_row']=key
        self.commit(state,'human_confirm_pair_or_unmatched_output',[key],reviewer)

    def progress(self):
        rows=self.rows();records=self.state['reviews']
        waiting=sum(bool(rows[k]['gold_task_id'] and rows[k]['pred_task_id'] and r['flags']['unit_correct']=='') for k,r in records.items())
        return dict(rows=len(rows),reviewed=len(records),pending=len(rows)-len(records),waiting_gold_unit=waiting,
            pairs=sum(bool(r['gold_task_id'] and r['pred_task_id']) for r in rows.values()),
            FN=sum(bool(r['gold_task_id'] and not r['pred_task_id']) for r in rows.values()),
            FP=sum(bool(r['pred_task_id'] and not r['gold_task_id']) for r in rows.values()),revision=self.state['revision'],
            documents_checked=len(self.state.get('document_checks',{})),documents=len(self.documents))

    def confirm_unmatched_document(self,document,reviewer,rationale,checked):
        if not reviewer.strip() or not rationale.strip() or not checked:raise ValueError('Cần xác nhận đã đối chiếu toàn bộ danh sách chưa ghép của văn bản.')
        rows=self.rows();keys=[k for k,r in rows.items() if r['document_id']==document and
            not(r['gold_task_id'] and r['pred_task_id']) and k not in self.state['reviews']]
        if not keys:raise ValueError('Không còn hàng chưa ghép cần xác nhận trong văn bản.')
        state=copy.deepcopy(self.state)
        for key in keys:
            row=rows[key];state['reviews'][key]=dict(flags={f:'' for f in matching.evaluation.MATCH_FIELDS},
                reviewer_id=reviewer.strip(),rationale=rationale.strip(),source_checked=True,
                gold_task_id=row['gold_task_id'],pred_task_id=row['pred_task_id'],reviewed_utc=human.now(),
                confirmation_kind='explicit_human_batch_unmatched_review_not_individual_clicks')
        self.commit(state,'human_batch_confirm_unmatched_document',keys,reviewer)

    def confirm_document_coverage(self,document,reviewer,rationale,checked):
        if not checked or not reviewer.strip() or not rationale.strip():raise ValueError('Cần xác nhận đủ trang/đủ nhiệm vụ với reviewer và lý do.')
        d=self.documents[document];source=(self.root/d['filename']).resolve()
        if not source.is_relative_to(self.root) or pipeline.sha(source)!=d['file_sha256']:raise ValueError('Nguồn PDF khác hash.')
        state=copy.deepcopy(self.state)
        state.setdefault('document_checks',{})[document]=dict(all_source_pages_checked=True,
            task_inventory_checked=True,reviewer_id=reviewer.strip(),rationale=rationale.strip(),
            source_sha256=d['file_sha256'],confirmed_utc=human.now())
        self.commit(state,'human_confirm_full_document_coverage',[document],reviewer)

    def confirm_coverage_batch(self,reviewer,rationale,checked):
        if not checked or not reviewer.strip() or not rationale.strip():raise ValueError('Cần xác nhận cụ thể đã rà đủ nguồn và danh sách nhiệm vụ của toàn bộ tài liệu.')
        state=copy.deepcopy(self.state)
        for document,d in self.documents.items():
            source=(self.root/d['filename']).resolve()
            if not source.is_relative_to(self.root) or pipeline.sha(source)!=d['file_sha256']:raise ValueError('Nguồn PDF đã đổi.')
            state.setdefault('document_checks',{})[document]=dict(all_source_pages_checked=True,task_inventory_checked=True,
                reviewer_id=reviewer.strip(),rationale=rationale.strip(),source_sha256=d['file_sha256'],confirmed_utc=human.now(),
                confirmation_kind='explicit_user_batch_coverage_confirmation_not_individual_GUI_checks')
        self.commit(state,'human_explicit_batch_full_document_coverage',list(self.documents),reviewer)

    def score(self):
        p=self.progress()
        if not self.lock or p['pending'] or p['waiting_gold_unit']:raise ValueError('Chưa rà đủ matching/phòng gold, chưa chấm.')
        if not self.documents or p['documents_checked']!=len(self.documents):raise ValueError('Chưa xác nhận đủ trang/đủ task của mọi văn bản, kể cả văn bản âm.')
        if any(r['routing_status']=='pending' or not r.get('human_fields_confirmed') or not r.get('routing_human_confirmed') for r in self.gold.values()):
            raise ValueError('Reference chưa đủ nhãn trường/phòng được xác nhận.')
        pipeline.check(self.bindings,self.root)
        if pipeline.sha(self.state_path)!=self.expected:raise ValueError('State vừa thay đổi.')
        if self.pipeline_manifest:pipeline.check(self.pipeline_manifest['source_hashes'],self.root)
        for doc,d in self.documents.items():
            check=self.state['document_checks'][doc]
            if not check.get('task_inventory_checked') or pipeline.sha(self.root/d['filename'])!=check['source_sha256']:raise ValueError('Coverage thiếu căn cứ/nguồn đã đổi.')
        rows=[]
        for key,row in self.rows().items():
            record=self.state['reviews'][key]
            row.update(record['flags'],reviewer_id=record['reviewer_id'],rationale=record['rationale']);rows.append(row)
        result=matching.evaluation.evaluate_e5(list(self.gold.values()),list(self.pred.values()),rows,
            self.state['document_checks'],self.documents)
        folder=self.path/'scores'/datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f');folder.mkdir(parents=True,exist_ok=False)
        result.update(independent_test=False,exploratory_previously_examined_documents=True,
            matching_review_state_sha256=self.expected,matching_source_bindings=self.bindings,
            scoring_code_hashes={str(Path(__file__).relative_to(ROOT)):pipeline.sha(__file__),
                str(Path(matching.evaluation.__file__).relative_to(ROOT)):pipeline.sha(matching.evaluation.__file__)},
            full_document_coverage=self.state['document_checks'])
        pipeline.write(folder/'metrics.json',result);pipeline.write(folder/'matches.json',rows)
        return folder

    def export(self):
        if not self.lock or not self.lock.is_file():raise ValueError('Chưa khóa phiên ghi.')
        pipeline.check(self.bindings,self.root)
        if pipeline.sha(self.state_path)!=self.expected:raise ValueError('State thay đổi.')
        folder=self.path/'exports'/datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f');folder.mkdir(parents=True,exist_ok=False)
        rows=[]
        for key,row in self.rows().items():
            record=self.state['reviews'].get(key)
            if record:row.update(record['flags'],reviewer_id=record['reviewer_id'],rationale=record['rationale'],human_confirmed=True)
            rows.append(row)
        pipeline.write(folder/'matches_REVIEW_STATE.json',rows)
        columns=['gold_task_id','pred_task_id','document_id',*matching.evaluation.MATCH_FIELDS,'reviewer_id','rationale','human_confirmed']
        with (folder/'matches_REVIEW_STATE.csv').open('x',encoding='utf-8-sig',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=columns);writer.writeheader()
            for r in rows:writer.writerow({k:r[k] for k in columns})
        pipeline.write(folder/'manifest.json',dict(progress=self.progress(),state_sha256=self.expected,
            E5_metrics_created=False,full_document_coverage_approved=False))
        return folder
