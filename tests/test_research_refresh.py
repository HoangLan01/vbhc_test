"""Fixture tổng hợp cho tách nhóm và chuẩn bị nhãn trống, không đọc corpus thật."""
import sys
import unittest
import tempfile
import csv
import json
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'apps/govdoc/backend'))
import prepare_research_refresh as refresh
import check_research_refresh as handoff
from holdout_guard import assert_development_documents


def document(key,family='',digest=None):
    return dict(document_id=key,family_id=family,file_sha256=digest or key)


def proposal(key,doc,text='Yêu cầu Sở mẫu rà soát hồ sơ theo nhiệm vụ được giao.'):
    return dict(annotation_unit_id=key,document_id=doc,unit_text=text,member_segment_ids='segment_'+key,
                proposal_status='identity_proposed',eligible_for_expansion='1',task_present='',commune_relevance='')


class RefreshTests(unittest.TestCase):
    def test_metadata_reuses_review_values_without_approving_or_losing_user_edits(self):
        doc=dict(document_id='d',filename='data/raw/test.pdf',file_sha256='hash',family_id='',doc_date='')
        existing=dict(doc,family_id='draft_family',permission_basis='Policy already provided',
                      source_url_or_archive='Existing archive',access_level='internal',anonymized='yes',
                      date_suggestion='2026-01-01',review_status='approved',reviewer_id='old_reviewer')
        result=handoff.metadata_gui_row(doc,dict(proposed_group_id='group'),existing)
        self.assertEqual(result['permission_basis'],'Policy already provided')
        self.assertEqual(result['family_id'],'draft_family')
        self.assertEqual(result['doc_date'],'')
        self.assertEqual(result['date_suggestion'],'2026-01-01')
        self.assertEqual(result['review_status'],'needs_review')
        self.assertEqual(result['reviewer_id'],'')
        current=dict(doc,permission_basis='A later user edit',review_status='needs_review')
        self.assertEqual(handoff.metadata_gui_row(doc,dict(proposed_group_id='group'),existing,current)['permission_basis'],'A later user edit')
        with self.assertRaises(ValueError):handoff.metadata_gui_row(doc,dict(proposed_group_id='group'),dict(existing,file_sha256='wrong'))

    def test_transitive_link_and_exposed_alias_never_enter_new_holdout(self):
        docs=[document('old'),document('alias'),document('near'),document('clean')]
        split=[dict(document_id='old',split='test',split_group_id='old')]
        pairs=[dict(document_id_a='old',document_id_b='alias'),dict(document_id_a='alias',document_id_b='near')]
        groups,by_doc=refresh.build_groups(docs,split,pairs)
        self.assertEqual(by_doc['old'],by_doc['near'])
        chosen=refresh.reserve_holdout(docs,groups,by_doc,{d['document_id']:'ok' for d in docs},1,42)
        self.assertEqual(chosen,{by_doc['clean']})

    def test_reserved_group_is_not_split_and_missing_source_is_excluded(self):
        docs=[document('a','shared'),document('b','shared'),document('missing')]
        groups,by_doc=refresh.build_groups(docs,[],[])
        chosen=refresh.reserve_holdout(docs,groups,by_doc,{'a':'ok','b':'ok','missing':'missing'},2,42)
        self.assertEqual(chosen,{by_doc['a']})
        self.assertEqual(by_doc['a'],by_doc['b'])
        self.assertEqual(refresh.reserve_holdout(docs,groups,by_doc,{'a':'ok','b':'ok','missing':'missing'},1,42),set())

    def test_normalized_duplicate_is_detected_without_labels(self):
        text=' '.join('từ'+str(i) for i in range(50))
        a=dict(document_id='a',segment_text='Yêu cầu kiểm tra số 2025 '+text)
        b=dict(document_id='b',segment_text='Yêu cầu kiểm tra số 2026 '+text)
        links=refresh.near_duplicate_pairs([a,b])
        self.assertEqual(len(links),1)
        self.assertEqual(links[0]['review_status'],'needs_review')

    def test_legacy_split_conflict_is_flagged_not_silently_resplit(self):
        docs=[document('a','same'),document('b','same')]
        split=[dict(document_id='a',split='train'),dict(document_id='b',split='dev')]
        groups,_=refresh.build_groups(docs,split,[])
        self.assertTrue(next(iter(groups.values()))['legacy_split_conflict'])
        self.assertEqual(split[0]['split'],'train')

    def test_training_sampling_excludes_old_labels_members_and_non_training_docs(self):
        items=[proposal('old','train'),proposal('new','train'),proposal('heldout','reserved'),
               proposal('same_member','train'),proposal('fragment','train'),proposal('already_labeled','train')]
        items[3]['member_segment_ids']='segment_old'
        items[4]['proposal_status']='needs_segmentation_review'
        items[5]['task_present']='1'
        chosen=refresh.choose_training_units(items,{'train'},{'old'},{'segment_old'},10,42)
        self.assertEqual([r['annotation_unit_id'] for r in chosen],['new'])
        self.assertEqual(chosen[0]['task_present'],'')

    def test_sampling_is_reproducible_bounded_per_document_and_has_controls(self):
        items=[]
        for i in range(30):
            items.append(proposal(str(i),'d'+str(i%3),('Thông tin chung và địa chỉ liên hệ. ' if i%2 else 'Yêu cầu Sở mẫu kiểm tra. ')+chr(97+i)))
        first=refresh.choose_training_units(items,{'d0','d1','d2'},set(),set(),12,42)
        second=refresh.choose_training_units(items,{'d0','d1','d2'},set(),set(),12,42)
        self.assertEqual(first,second)
        from collections import Counter
        self.assertTrue(all(n<=4 for n in Counter(r['document_id'] for r in first).values()))
        self.assertTrue(any(refresh.stratum(r)=='no_task_keyword_control' for r in first))

    def test_whitespace_alignment_preserves_gold_text_and_rejects_semantic_change(self):
        source=[dict(document_id='d',segment_id='s',segment_text='Thông tin  về hồ sơ.',source_location='page:1/block:1')]
        unit=dict(document_id='d',annotation_unit_id='u',member_segment_ids='s',unit_text='Thông tin về hồ sơ.')
        result=refresh.derive_context(unit,source)
        self.assertEqual(result['task_text'],unit['unit_text'])
        self.assertTrue(result['source_alignment'].startswith('whitespace_equivalent'))
        with self.assertRaises(ValueError):refresh.derive_context(dict(unit,unit_text='Một nội dung khác.'),source)

    def test_preparation_and_handoff_keep_originals_and_reserve_blank_holdout(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            texts={'train':'Tài liệu TRAIN tổng hợp phục vụ kiểm thử phần mềm.',
                   'old_test':'Tài liệu TEST tổng hợp cũ đã được sử dụng.',
                   'fresh_a':'Thông tin giả định thứ nhất để kiểm tra việc giữ riêng dữ liệu.',
                   'fresh_b':'Bản tường trình tổng hợp độc lập dùng cho kiểm thử nhóm.'}
            docs=[]
            for key,text in texts.items():
                p=root/'data/raw'/f'{key}.txt';p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text,encoding='utf-8')
                row=dict(document_id=key,filename=str(p.relative_to(root)),file_sha256=refresh.sha(p),
                         **{k:'' for k in refresh.REQUIRED},doc_type='')
                if key in {'train','old_test'}:
                    row.update(family_id=key,doc_date='2026-01-01',source_url_or_archive='synthetic_archive',permission_basis='synthetic_test_only',access_level='internal',anonymized='yes')
                docs.append(row)
            segments=[dict(document_id=k,segment_id=k,source_location='page:1/block:1',segment_text=v) for k,v in texts.items()]
            for i,text in enumerate(['Yêu cầu Sở mẫu rà soát hồ sơ và tổng hợp báo cáo.', 'Thông tin chung về trụ sở và địa chỉ liên hệ.']):
                segments.append(dict(document_id='train',segment_id='new'+str(i),source_location='page:1/block:'+str(i+2),segment_text=text))
            units=[dict(annotation_unit_id='u'+s['segment_id'],document_id=s['document_id'],source_locations=s['source_location'],
                        member_segment_ids=s['segment_id'],unit_text=s['segment_text'],proposal_status='identity_proposed',eligible_for_expansion='1',task_present='',commune_relevance='') for s in segments]
            gold=[dict(document_id=k,annotation_unit_id='u'+k,source_locations='page:1/block:1',member_segment_ids=k,
                       unit_text=texts[k],task_present='0',commune_relevance='0',label_status='approved') for k in ['train','old_test']]
            mapping=[dict(annotation_unit_id='u'+s['segment_id'],document_id=s['document_id'],segment_id=s['segment_id'],
                          source_location=s['source_location']) for s in segments]
            split=[dict(document_id='train',split='train',split_group_id='train'),dict(document_id='old_test',split='test',split_group_id='old_test')]
            datasets=dict(documents=docs,segments=segments,units=units,mapping=mapping,gold=gold,split=split,pilot=[],family_pairs=[])
            for key,rows in datasets.items():
                path=root/refresh.INPUTS[key];path.parent.mkdir(parents=True,exist_ok=True)
                fields=list(rows[0]) if rows else ['annotation_unit_id','document_id','member_segment_ids'] if key=='pilot' else ['document_id_a','document_id_b']
                with path.open('w',encoding='utf-8-sig',newline='') as f:
                    w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
            gold_path=root/refresh.INPUTS['gold'];split_path=root/refresh.INPUTS['split']
            before=(refresh.sha(gold_path),refresh.sha(split_path))
            gold_path.with_suffix('.manifest.json').write_text(json.dumps(dict(approved_sha256=before[0],split_sha256=before[1])))
            source=root/'scripts/e2_context.py';source.parent.mkdir();source.write_text('SYNTHETIC_CONTEXT_SOURCE')
            batch,summary=refresh.prepare(root,train_count=2,holdout_documents=1,seed=42)
            self.assertEqual(summary['new_train_proposals'],2)
            self.assertEqual(summary['reserved_holdout_documents'],1)
            result=handoff.prepare_review(batch,root)
            self.assertFalse(result['holdout_ready'])
            self.assertEqual((refresh.sha(gold_path),refresh.sha(split_path)),before)
            for person in ['A','B']:
                rows=refresh.read(batch/f'train_refresh_annotator{person}.csv')
                self.assertTrue(all(not r['task_present'] and not r['commune_relevance'] for r in rows))
            self.assertTrue((root/handoff.RESERVATION).is_file())
            reservation=json.loads((root/handoff.RESERVATION).read_text(encoding='utf-8'))
            blocked=reservation['reserved_documents'][0]['document_id']
            with self.assertRaises(ValueError):assert_development_documents([blocked],root)
            assert_development_documents(['train'],root)
            with self.assertRaises(ValueError):refresh.prepare(root,train_count=2,holdout_documents=1)


if __name__=='__main__':unittest.main()
