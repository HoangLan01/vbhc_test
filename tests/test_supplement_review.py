"""Review desktop trên fixture: lưu/resume/span/lock/gate, không gán dữ liệu thật."""
import copy
import json
import re
import unittest

import test_training_field_supplement as fixtures
import supplement_review_core as tool


class ReviewTests(unittest.TestCase):
    setUp_fixture=fixtures.SupplementTests.setUp
    parent=fixtures.SupplementTests.parent
    prepare=fixtures.SupplementTests.prepare
    make=fixtures.SupplementTests.make
    write=fixtures.SupplementTests.write

    def setUp(self):
        self.setUp_fixture()
        self.folder,_=self.prepare()
        tool.initialize(self.folder,self.root)
        self.session=tool.Session(self.folder,self.root);self.session.open()
        self.key=self.session.new[0]['task_id']

    def tearDown(self):
        self.session.close();self.temp.cleanup()

    def save(self,key=None,reviewer='SYNTHETIC_UI',**kwargs):
        key=key or self.key;row=self.session.row(key)
        edit=self.session.make_edit(key,row['fields'],**kwargs)
        self.session.save(edit,reviewer,'Đã rà trường và nguồn fixture.',True)
        return edit

    def test_initial_pending_and_save_resume_are_separate_from_packet_and_parent(self):
        before=tool.packet.core.human.io.sha256(self.folder/'packet_manifest.json')
        self.assertEqual(self.session.progress()['reviewed'],0)
        self.save()
        self.assertEqual(self.session.progress()['reviewed'],1)
        self.assertEqual(self.session.state['revision'],1)
        self.session.close();self.session=tool.Session(self.folder,self.root);self.session.open()
        self.assertEqual(self.session.state['preferred_reviewer'],'SYNTHETIC_UI')
        self.assertEqual(self.session.progress()['reviewed'],1)
        self.assertEqual(before,tool.packet.core.human.io.sha256(self.folder/'packet_manifest.json'))
        self.assertTrue(all(tool.packet.core.human.io.sha256(p)==h for p,h in self.before.items()))

    def test_confirmation_identity_and_full_completion_are_required(self):
        row=self.session.row(self.key);edit=self.session.make_edit(self.key,row['fields'])
        for reviewer,checked in [('',True),('SYNTHETIC_UI',False)]:
            with self.assertRaises(ValueError):self.session.save(edit,reviewer,'Fixture.',checked)
        with self.assertRaises(ValueError):self.session.export()
        with self.assertRaises(ValueError):self.session.finish('SYNTHETIC_UI','Chưa rà.')
        self.assertEqual(self.session.state['revision'],0)

    def test_repeated_literal_requires_selection_and_exact_ref_is_preserved(self):
        row=self.session.row(self.key);text=row['context_text']
        with self.assertRaises(ValueError):self.session.locate(self.key,'Phòng mẫu')
        start=text.rfind('Phòng mẫu');value,refs=self.session.selection(self.key,start,start+len('Phòng mẫu'))
        fields=dict(row['fields'],source_actor=value)
        edit=self.session.make_edit(self.key,fields,chosen_evidence={'source_actor':refs})
        self.assertEqual(edit['evidence']['source_actor'],refs)
        self.session.save(edit,'SYNTHETIC_UI','Chọn đúng lần xuất hiện thứ hai.',True)
        self.assertEqual(self.session.row(self.key)['evidence']['source_actor'],refs)

    def test_missing_literal_names_the_field_and_does_not_change_review_state(self):
        row=self.session.row(self.key);before=self.session.expected_hash
        with self.assertRaises(tool.FieldSourceError) as caught:
            self.session.make_edit(self.key,dict(row['fields'],source_actor='Cơ quan không tồn tại trong fixture'))
        self.assertEqual(caught.exception.field,'source_actor')
        self.assertEqual(caught.exception.occurrences,0)
        self.assertIn('Chủ thể',str(caught.exception))
        self.assertIn('chưa khớp nguyên văn',str(caught.exception))
        self.assertEqual(self.session.expected_hash,before)

    def test_ambiguous_literal_names_the_field_and_counts_occurrences(self):
        row=self.session.row(self.key)
        with self.assertRaises(tool.FieldSourceError) as caught:
            self.session.make_edit(self.key,dict(row['fields'],deliverable='Phòng mẫu'))
        self.assertEqual(caught.exception.field,'deliverable')
        self.assertGreater(caught.exception.occurrences,1)
        self.assertIn('Sản phẩm',str(caught.exception))

    def test_single_writer_lock_and_stale_state_cannot_overwrite(self):
        second=tool.Session(self.folder,self.root)
        with self.assertRaises(ValueError):second.open()
        self.session.state_path.write_bytes(self.session.state_path.read_bytes()+b' ')
        with self.assertRaises(ValueError):self.save()

    def test_source_cache_detects_changed_frozen_snapshot_before_save(self):
        self.session.check_sources()
        before=self.session.expected_hash
        source=self.folder/'source_segments.csv'
        source.write_bytes(source.read_bytes()+b' ')
        with self.assertRaises(ValueError):self.save()
        self.assertEqual(self.session.expected_hash,before)
        self.assertEqual(self.session.progress()['reviewed'],0)

    def test_import_HTML_edits_preserves_draft_and_never_counts_as_human_review(self):
        row=self.session.row(self.key)
        path=self.root/'edits.json';path.write_text(json.dumps(dict(candidate_sha256=self.session.manifest['outputs']['candidates.json'],
            edits=[dict(task_id=self.key,fields={'deliverable':''},evidence={'deliverable':[]})])),encoding='utf-8')
        self.session.import_draft(path)
        self.assertEqual(self.session.progress()['reviewed'],0)
        self.assertEqual(self.session.row(self.key)['fields']['deliverable'],'')
        self.save()
        with self.assertRaises(ValueError):self.session.import_draft(path)

    def test_all_reviews_can_merge_without_relabeling_parent_or_losing_reviewer_provenance(self):
        old,_,_=tool.packet.load_approved(self.base,self.root)
        for index,row in enumerate(self.session.new):self.save(row['task_id'],reviewer='SYNTHETIC_UI_'+str(index))
        approved=self.session.finish('SYNTHETIC_FINAL','Duyệt sau khi rà fixture.')
        merged,_,receipt=tool.supplement.verify_merged(approved,self.root)
        self.assertEqual(merged[:len(old)],old)
        self.assertTrue(receipt['individual_GUI_reviews_created'])
        self.assertFalse(receipt['human_batch_confirmation'])
        self.assertEqual(receipt['GUI_reviews'],len(self.session.new))
        self.assertEqual([r['reviewer_id'] for r in merged[len(old):]],['SYNTHETIC_UI_0','SYNTHETIC_UI_1'])
        self.assertTrue((approved/'train_command.txt').is_file())
        with self.assertRaises(ValueError):self.save()

    def batch_snapshot(self):
        folder=self.root/'batch_snapshot';folder.mkdir()
        decisions=folder/'decisions.json'
        tool.packet.write(decisions,dict(candidate_sha256=self.session.manifest['outputs']['candidates.json'],
            edits=[r['edit'] for r in self.session.state['reviews'].values()]))
        prior=folder/'prior.json'
        tool.packet.write(prior,dict(packet_manifest_sha256=self.session.packet_hash,
            decisions_sha256=tool.packet.core.human.io.sha256(decisions),
            review_state_path=str(self.session.state_path.relative_to(self.root)),
            review_state_sha256=self.session.expected_hash,reviews=self.session.state['reviews']))
        return decisions,prior

    def test_user_batch_acceptance_preserves_partial_GUI_review_without_faking_remaining_clicks(self):
        self.save(reviewer='SYNTHETIC_REAL_GUI')
        decisions,prior=self.batch_snapshot()
        approved=tool.supplement.accept(self.folder,self.session.packet_hash,'SYNTHETIC_BATCH',
            'Người dùng yêu cầu chốt phần còn lại theo lô.','Chấp nhận gói mới fixture.',
            decisions=decisions,prior_gui_review=prior,root=self.root)
        rows,_,receipt=tool.supplement.verify_merged(approved,self.root)
        self.assertTrue(receipt['human_batch_confirmation'])
        self.assertFalse(receipt['individual_GUI_reviews_created'])
        self.assertEqual(receipt['saved_GUI_reviews_reused'],1)
        self.assertEqual(receipt['remaining_proposals_accepted_by_user_batch_request'],1)
        self.assertEqual(next(r for r in rows if r['task_id']==self.key)['reviewer_id'],'SYNTHETIC_REAL_GUI')
        other=next(r for r in self.session.new if r['task_id']!=self.key)
        self.assertEqual(next(r for r in rows if r['task_id']==other['task_id'])['reviewer_id'],'SYNTHETIC_BATCH')
        self.assertEqual(self.session.progress()['reviewed'],1)

    def test_batch_snapshot_rejects_GUI_changes_after_snapshot(self):
        self.save();decisions,prior=self.batch_snapshot()
        self.session.state_path.write_bytes(self.session.state_path.read_bytes()+b' ')
        with self.assertRaisesRegex(ValueError,'Review GUI đã thay đổi'):
            tool.supplement.accept(self.folder,self.session.packet_hash,'SYNTHETIC_BATCH','Fixture.','Chấp nhận fixture.',
                decisions=decisions,prior_gui_review=prior,root=self.root)
        self.assertFalse((self.folder/'approved_fields_v1').exists())

    def test_outside_quote_actor_keeps_true_label_and_selects_context_training_command(self):
        row=self.session.row(self.key);text=row['context_text']
        quoted={r['segment_id'] for r in row['evidence']['source_text']}
        options=[self.session.selection(self.key,m.start(),m.end()) for m in re.finditer('Phòng mẫu',text)]
        value,refs=next((v,r) for v,r in options if r[0]['segment_id'] not in quoted)
        edit=self.session.make_edit(self.key,dict(row['fields'],source_actor=value),{'source_actor':refs})
        self.session.save(edit,'SYNTHETIC_UI','Chủ thể từ context fixture.',True)
        for other in self.session.new:
            if other['task_id']!=self.key:self.save(other['task_id'])
        approved=self.session.finish('SYNTHETIC_UI','Giữ field context sau rà nguồn.')
        receipt=tool.packet.core.human.read_json(approved/'approval_manifest.json')
        self.assertEqual(receipt['training_input_mode'],'context')
        self.assertIn('--input-mode context',(approved/'train_command.txt').read_text(encoding='utf-8'))

    def test_excluded_task_does_not_need_valid_field_edits_and_preserves_ID(self):
        row=self.session.row(self.key)
        edit=self.session.make_edit(self.key,dict(row['fields'],source_actor='Chữ ngoài nguồn'),action='exclude')
        self.session.save(edit,'SYNTHETIC_UI','Loại fixture, không dùng để train.',True)
        self.assertEqual(self.session.progress()['excluded'],1)
        self.assertEqual(self.session.row(self.key)['task_id'],self.key)


if __name__=='__main__':unittest.main()
