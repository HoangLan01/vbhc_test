"""Matching fixture: sửa cặp giữ đủ inventory, xác nhận/khóa/lưu riêng, không metric."""
import json
import tempfile
import unittest
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))

import e5_pipeline as pipeline
import e5_matching as matching
import e5_match_review_core as review
from test_e5_pipeline import task


class MatchReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.folder=self.root/'results/synthetic/matching';self.folder.mkdir(parents=True)
        self.gold=[task('G1','alpha beta gamma'),task('G2','delta epsilon zeta')]
        for r in self.gold:r.update(human_fields_confirmed=True,routing_human_confirmed=True)
        self.pred=[dict(task('P1','alpha beta gamma'),pred_unit='KT'),dict(task('P2','delta epsilon zeta'),pred_unit='KT')]
        pipeline.write(self.folder/'gold_reference.json',self.gold);pipeline.write(self.folder/'predictions.json',self.pred)
        rows=matching.propose(self.gold,self.pred);pipeline.write(self.folder/'matches_PENDING.json',rows)
        pipeline.write(self.folder/'matching_manifest.json',dict(outputs={p.name:pipeline.sha(p) for p in self.folder.iterdir() if p.is_file()}))
        source=self.root/'data/raw/synthetic.pdf';source.parent.mkdir(parents=True);source.write_bytes(b'SYNTHETIC SOURCE FOR HASH TEST ONLY')
        pipeline.write(self.folder.parent/'selection_lock.json',dict(documents=[dict(document_id='D',filename='data/raw/synthetic.pdf',file_sha256=pipeline.sha(source))]))

    def tearDown(self):self.temp.cleanup()

    def test_reassignment_invalidates_only_changed_rows_and_never_loses_inventory(self):
        s=review.Session(self.folder,self.root);s.open()
        try:
            s.save('G:G1',{f:'1' for f in matching.evaluation.MATCH_FIELDS},'SYNTHETIC','Đã rà fixture.',True)
            s.set_pair('G2','P1','SYNTHETIC')
            self.assertEqual(s.state['links'],{'G1':'','G2':'P1'})
            self.assertEqual(s.progress()['FP'],1);self.assertEqual(s.progress()['FN'],1)
            self.assertEqual(s.progress()['reviewed'],0)
            matching.assert_inventory(self.gold,self.pred,list(s.rows().values()))
        finally:s.close()
        reopened=review.Session(self.folder,self.root)
        self.assertEqual(reopened.state['links'],s.state['links'])

    def test_requires_human_check_and_export_does_not_create_metric(self):
        s=review.Session(self.folder,self.root);s.open()
        try:
            flags={f:'1' for f in matching.evaluation.MATCH_FIELDS}
            with self.assertRaises(ValueError):s.save('G:G1',flags,'SYNTHETIC','fixture',False)
            s.save('G:G1',flags,'SYNTHETIC','Đã rà fixture.',True)
            folder=s.export();manifest=json.loads((folder/'manifest.json').read_text(encoding='utf-8'))
            self.assertFalse(manifest['E5_metrics_created'])
            self.assertEqual(manifest['progress']['reviewed'],1)
            self.assertEqual(len(list((s.path/'backups').glob('*.json'))),1)
        finally:s.close()

    def test_changed_files_and_duplicate_prediction_assignment_rejected(self):
        s=review.Session(self.folder,self.root)
        state=dict(s.state,links={'G1':'P1','G2':'P1'})
        with self.assertRaises(ValueError):s.validate_state(state)
        (self.folder/'predictions.json').write_text('[]',encoding='utf-8')
        with self.assertRaises(ValueError):s.open()

    def test_batch_unmatched_is_one_explicit_action_and_score_requires_full_coverage(self):
        s=review.Session(self.folder,self.root);s.open()
        try:
            s.set_pair('G1','','SYNTHETIC')
            s.confirm_unmatched_document('D','SYNTHETIC','Đã rà danh sách fixture.',True)
            self.assertEqual(s.progress()['reviewed'],2)
            events=[json.loads(line) for line in (s.path/'audit.jsonl').read_text(encoding='utf-8').splitlines()]
            self.assertEqual(events[-1]['action'],'human_batch_confirm_unmatched_document')
            self.assertEqual(len(events[-1]['ids']),2)
            s.save('G:G2',{f:'1' for f in matching.evaluation.MATCH_FIELDS},'SYNTHETIC','Đã rà cặp fixture.',True)
            with self.assertRaises(ValueError):s.score()
            s.confirm_document_coverage('D','SYNTHETIC','Đã rà nguồn fixture.',True)
            folder=s.score();m=json.loads((folder/'metrics.json').read_text(encoding='utf-8'))
            self.assertFalse(m['independent_test'])
            self.assertEqual(m['task_detection']['tp'],1)
            self.assertEqual(m['task_detection']['fp'],1)
            self.assertEqual(m['task_detection']['fn'],1)
        finally:s.close()

    def test_GUI_compares_and_saves_only_synthetic_fixture(self):
        import tkinter as tk
        from unittest.mock import patch
        from review_e5_matching import Workbench
        s=review.Session(self.folder,self.root);s.open();root=tk.Tk();root.withdraw()
        try:
            app=Workbench(root,s);app.reviewer.set('SYNTHETIC_GUI');root.update()
            with patch.object(app.box,'showinfo'),patch.object(app.box,'showerror') as error:
                app.quick_save()
                self.assertEqual(s.progress()['reviewed'],1);error.assert_not_called()
        finally:root.destroy();s.close()

    def test_batch_coverage_requires_explicit_check_and_never_confirms_matching(self):
        s=review.Session(self.folder,self.root);s.open()
        try:
            with self.assertRaises(ValueError):s.confirm_coverage_batch('SYNTHETIC','Fixture.',False)
            self.assertEqual(s.progress()['documents_checked'],0)
            s.confirm_coverage_batch('SYNTHETIC','Đã kiểm đủ nguồn fixture.',True)
            self.assertEqual(s.progress()['documents_checked'],1)
            self.assertEqual(s.progress()['reviewed'],0)
            self.assertEqual(s.state['revision'],1)
            self.assertIn('batch',s.state['document_checks']['D']['confirmation_kind'])
            with self.assertRaises(ValueError):s.score()
        finally:s.close()

    def test_GUI_can_select_document_without_matching_rows(self):
        import tkinter as tk
        from unittest.mock import patch
        from review_e5_matching import Workbench
        lock=self.folder.parent/'selection_lock.json';data=json.loads(lock.read_text(encoding='utf-8'))
        data['documents'].append(dict(data['documents'][0],document_id='NEGATIVE'))
        lock.write_text(json.dumps(data),encoding='utf-8')
        s=review.Session(self.folder,self.root);s.open();root=tk.Tk();root.withdraw()
        try:
            app=Workbench(root,s);app.document.set('NEGATIVE');app.change_document()
            self.assertIsNone(app.current);self.assertEqual(app.active_document(),'NEGATIVE')
            with patch.object(app.box,'showinfo'):app.quick_save()
            self.assertEqual(s.progress()['reviewed'],0)
        finally:root.destroy();s.close()


if __name__=='__main__':unittest.main()
