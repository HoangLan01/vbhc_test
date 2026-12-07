"""Kiểm tra phiên bản nhãn mới giữ ID/split và bất biến prediction."""
import sys
import unittest
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import gold_v2_dev as revision


class GoldV2Tests(unittest.TestCase):
    def setUp(self):
        self.gold = [dict(annotation_unit_id='u1', document_id='d1',
                         unit_text='Nội dung kiểm thử', member_segment_ids='s1',
                         task_present='1', commune_relevance='1', label_status='approved',
                         label_origin='independent_AB_agreement')]
        self.decisions = [dict(annotation_unit_id='u1', document_id='d1',
            old_task_present='1', old_commune_relevance='1', decision='change',
            new_task_present='0', new_commune_relevance='0', reviewer_id='R01',
            rationale='Chỉ có chức danh ký.', updated_utc='2026-12-02T00:00:00+00:00')]
        self.splits = [dict(document_id='d1', split='dev')]

    def test_apply_changes_without_mutating_v1_or_identity(self):
        before = deepcopy(self.gold)
        rows, changes = revision.build_v2(self.gold, self.decisions, self.splits, 'user', 'now')
        self.assertEqual(self.gold, before)
        self.assertEqual(rows[0]['annotation_unit_id'], before[0]['annotation_unit_id'])
        self.assertEqual(rows[0]['member_segment_ids'], 's1')
        self.assertEqual(rows[0]['task_present'], '0')
        self.assertEqual(rows[0]['label_origin'], 'human_dev_label_review')
        self.assertEqual(len(changes), 1)

    def test_pending_review_and_test_corrections_are_rejected(self):
        for action in ['', 'needs_merge', 'needs_source_check']:
            self.decisions[0]['decision'] = action
            with self.assertRaises(ValueError):
                revision.build_v2(self.gold, self.decisions, self.splits, 'user', 'now')
        self.decisions[0]['decision'] = 'change'
        with self.assertRaises(ValueError):
            revision.build_v2(self.gold, self.decisions, [dict(document_id='d1', split='test')], 'user', 'now')

    def test_keep_and_unreviewed_rows_preserve_original_labels(self):
        self.decisions[0].update(decision='keep', new_task_present='1', new_commune_relevance='1')
        rows, changes = revision.build_v2(self.gold, self.decisions, self.splits, 'user', 'now')
        self.assertEqual(changes, [])
        self.assertEqual(rows[0]['task_present'], '1')
        self.assertEqual(rows[0]['label_origin'], self.gold[0]['label_origin'])

    def test_prediction_drift_or_mismatched_ids_rejected(self):
        prev = [dict(annotation_unit_id='u1', document_id='d1', pred_task_present='0', pred_commune_relevance='0')]
        result = revision.evaluate_predictions(self.gold, prev, lambda text: ('0', '0'))
        self.assertEqual(result[0]['gold_task_present'], '1')
        with self.assertRaises(ValueError):
            revision.evaluate_predictions(self.gold, prev, lambda text: ('1', '0'))
        with self.assertRaises(ValueError):
            revision.evaluate_predictions(self.gold, [], lambda text: ('0', '0'))
