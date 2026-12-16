"""Fixture tổng hợp cho đề xuất máy TRAIN/DEV, không gán nhãn holdout hoặc gold."""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import propose_train_dev_tasks as tool


class ProposalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        examples = [('train', 'positive', 'Giao Phòng mẫu rà soát hồ sơ, gửi báo cáo trước ngày 20/12/2026.', '1', '1'),
                    ('train', 'negative', 'Thông tin chung về địa chỉ trụ sở.', '0', '0'),
                    ('dev', 'implicit', 'Danh sách tài liệu cần bổ sung.', '1', '0'),
                    ('dev', 'conflict', 'Báo cáo kết quả đã thực hiện trong năm qua.', '0', '0')]
        self.units, self.segments, documents = [], [], []
        for doc in ['train', 'dev', 'test', 'heldout']:
            path = self.root / 'data/raw' / (doc + '.txt')
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('SYNTHETIC SOURCE FILE ' + doc, encoding='utf-8')
            documents.append(dict(document_id=doc, filename=str(path.relative_to(self.root)),
                file_sha256=tool.human.io.sha256(path), family_id=doc, doc_date='2026-01-01'))
        for doc, key, text, task, commune in examples:
            self.units.append(dict(document_id=doc, annotation_unit_id='u_' + key,
                source_locations='page:1/' + key, member_segment_ids='s_' + key,
                unit_text=text, task_present=task, commune_relevance=commune,
                label_status='approved', approval_id='synthetic_old', approved_by='SYNTHETIC_OLD_APPROVER'))
            self.segments.append(dict(document_id=doc, segment_id='s_' + key,
                source_location='page:1/' + key, segment_text=text))
        self.write(self.root / 'data/processed/documents_manifest.csv', documents)
        self.write(self.root / 'data/processed/candidate_segments.csv', self.segments)
        self.write(self.root / 'data/splits/batch_01_unit_split.csv', [dict(document_id=d,split=d) for d in ['train','dev','test']])
        reservation = self.root / 'data/splits/research_refresh_holdout_reservation.json'
        reservation.write_text(json.dumps(dict(reserved_documents=[{k:documents[-1][k] for k in ['document_id','file_sha256']}])))
        self.write(self.root / 'data/annotations/gold_batch_01_units_approved_v2.csv', self.units)
        (self.root / 'data/annotations/gold_batch_01_units_approved_v2.manifest.json').write_text('{}')
        self.approved = self.root / 'data/annotations/research_refresh/synthetic/approved_train_v1'
        self.approved.mkdir(parents=True)
        (self.approved / 'approval_manifest.json').write_text('{}')
        self.write(self.approved / 'train_combined_units_approved.csv', self.units[:2])
        self.original = {p:tool.human.io.sha256(p) for p in self.root.rglob('*') if p.is_file()}

    def tearDown(self):
        self.temp.cleanup()

    def write(self, path, rows):
        tool.human.io.write_csv_atomic(path, list(rows[0]), rows)

    def make(self, data=None):
        data = data or {'train':self.units[:2], 'dev':self.units[2:]}
        with patch.object(tool, 'load_train_dev', return_value=(data, {'synthetic':'hash'})):
            return tool.prepare(self.approved, self.root)

    def test_batch_prefills_machine_fields_and_leaves_human_review_empty(self):
        output, manifest = self.make()
        self.assertEqual(manifest['positive_units'], 2)
        self.assertEqual(manifest['proposals'], 3)
        self.assertEqual(manifest['positive_units_seeded'], 1)
        self.assertEqual(manifest['conflict_units'], 1)
        self.assertEqual(manifest['reused_existing_negative_units'], 2)
        self.assertEqual(manifest['primary_review_proposals'], 2)
        self.assertEqual(manifest['excluded_rule_conflicts'], 1)
        self.assertFalse(manifest['holdout_accessed'])
        self.assertEqual(manifest['human_reviewed_tasks'], 0)
        session = tool.TrainDevSession(output / 'review_workbench', root=self.root)
        self.assertEqual(session.progress()['tasks_reviewed'], 0)
        self.assertTrue(all(t['reviewer_id']=='' and t['label_status']=='machine_suggested' for t in session.tasks()))
        first = next(t for t in session.tasks() if t['unit_id']=='u_positive')
        self.assertEqual(first['fields']['deadline_iso'], '2026-12-20')
        self.assertEqual(first['fields']['source_actor'], 'Phòng mẫu')
        self.assertTrue(all(tool.human.io.sha256(p)==h for p,h in self.original.items()))

    def test_all_literal_fields_have_correct_source_spans_and_no_gold_status(self):
        output, _ = self.make()
        tasks = tool.human.read_json(output / 'machine_proposals.json')['tasks']
        source = {s['segment_id']:s for s in self.segments}
        for task in tasks:
            for field, refs in task['evidence'].items():
                if refs:
                    self.assertEqual('\n'.join(source[x['segment_id']]['segment_text'][x['start']:x['end']] for x in refs), task['fields'][field])
            self.assertNotIn('approved_by', task)
        self.assertFalse(tool.human.read_json(output / 'batch_manifest.json')['gold_approved'])

    def test_human_confirmation_is_separate_and_preserves_machine_snapshot(self):
        output, _ = self.make()
        initial = tool.human.io.sha256(output / 'machine_proposals.json')
        session = tool.TrainDevSession(output / 'review_workbench', root=self.root)
        session.open()
        try:
            task = next(t for t in session.tasks() if t['unit_id']=='u_positive')
            session.save_task(task['unit_id'], task['fields'], task['anchor_segment_ids'],
                'SYNTHETIC_HUMAN', 'Đối chiếu nguồn fixture.', task['task_id'], task['evidence'])
            self.assertEqual(session.progress()['tasks_reviewed'], 1)
            self.assertEqual(session.progress()['pending_machine_tasks'], 1)
            self.assertEqual(tool.human.io.sha256(output / 'machine_proposals.json'), initial)
            with self.assertRaises(ValueError):
                session.mark_document('train', 'R', 'Không được coi là đầy đủ toàn văn.')
        finally:
            session.close()

    def test_holdout_or_test_scope_rejected_before_proposals(self):
        for doc in ['heldout','test']:
            bad = dict(self.units[0], document_id=doc)
            with self.assertRaises(ValueError):
                self.make({'train':[bad], 'dev':self.units[2:]})

    def test_machine_output_tampering_prevents_review(self):
        output, _ = self.make()
        p = output / 'machine_proposals.csv'
        p.write_bytes(p.read_bytes()+b'\n')
        with self.assertRaises(ValueError):
            tool.TrainDevSession(output / 'review_workbench', root=self.root)


if __name__ == '__main__':
    unittest.main()
