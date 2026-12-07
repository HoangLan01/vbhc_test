"""Kiểm tra review DEV không ghi đè gold hoặc tự gán nhãn cho lỗi nguồn."""
import sys
import unittest
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import review_dev_units as review


class DevLabelReviewTests(unittest.TestCase):
    def setUp(self):
        self.gold = [dict(annotation_unit_id='u1', document_id='d1',
            source_locations='page:1', member_segment_ids='s1', unit_text='Nội dung kiểm thử.',
            label_status='approved', task_present='1', commune_relevance='1')]
        self.flags = [dict(annotation_unit_id='u1', gold_review_required='yes')]
        self.context = deepcopy(self.gold)
        self.splits = [dict(document_id='d1', split='dev')]

    def queue(self):
        return review.build_queue(self.gold, self.flags, self.context, self.splits)

    def test_queue_does_not_inherit_model_labels_or_mutate_gold(self):
        before = deepcopy(self.gold)
        rows = self.queue()
        self.assertEqual(rows[0]['decision'], '')
        self.assertEqual(rows[0]['new_task_present'], '')
        self.assertEqual(rows[0]['old_task_present'], '1')
        self.assertEqual(before, self.gold)

    def test_test_and_mismatched_context_are_rejected(self):
        self.splits[0]['split'] = 'test'
        with self.assertRaises(ValueError):
            self.queue()
        self.splits[0]['split'] = 'dev'
        self.context[0]['unit_text'] = 'Khác nguồn'
        with self.assertRaises(ValueError):
            self.queue()

    def test_keep_change_and_pending_have_distinct_semantics(self):
        row = self.queue()[0]
        review.decide(row, 'keep', ('', ''), 'R01', 'Kiểm tra ngữ cảnh.')
        self.assertEqual((row['new_task_present'], row['new_commune_relevance']), ('1', '1'))
        review.decide(row, 'change', ('0', '0'), 'R01', 'Chỉ là chức danh ký.')
        self.assertEqual(row['new_task_present'], '0')
        review.decide(row, 'needs_merge', ('1', '1'), 'R01', 'Tiêu đề và hành động ở hai unit.')
        self.assertEqual(row['new_task_present'], '')
        self.assertEqual(row['new_commune_relevance'], '')
        review.validate_saved([row], self.queue())

    def test_invalid_decision_leaves_row_unchanged(self):
        row = self.queue()[0]
        before = dict(row)
        for action, pair, reason in [('change', ('0', '1'), 'Lý do'),
                                     ('change', ('1', '1'), 'Lý do'), ('keep', ('', ''), '')]:
            with self.assertRaises(ValueError):
                review.decide(row, action, pair, 'R01', reason)
            self.assertEqual(row, before)

    def test_resume_rejects_changed_old_label_and_invalid_new_label(self):
        rows = self.queue()
        review.decide(rows[0], 'change', ('0', '0'), 'R01', 'Nhãn đã kiểm tra.')
        review.validate_saved(rows, self.queue())
        rows[0]['new_commune_relevance'] = '1'
        with self.assertRaises(ValueError):
            review.validate_saved(rows, self.queue())
        rows = self.queue()
        rows[0]['old_task_present'] = '0'
        with self.assertRaises(ValueError):
            review.validate_saved(rows, self.queue())
