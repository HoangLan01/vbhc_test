"""Kiểm tra bảo toàn nguồn và điều kiện chốt nhãn batch."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import adjudicate_batch as batch
import freeze_batch


class BatchTests(unittest.TestCase):
    def test_gold_uses_human_resolution_and_rejects_incomplete_queue(self):
        source = dict(document_id='d1', annotation_unit_id='u1', source_locations='page:1',
                      member_segment_ids='s1', unit_text='Nội dung kiểm thử.',
                      task_present='0', commune_relevance='0', notes='', annotator_id='A')
        other = dict(source, task_present='1', commune_relevance='1', annotator_id='B')
        queue, _ = batch.compare([source], [other], [source])
        with self.assertRaises(ValueError):
            freeze_batch.approve([source], [other], [source], queue, 'user', 'timestamp')
        batch.resolve(queue[0], '1', '0', 'R01', 'Nhiệm vụ ngoài phạm vi xã.')
        gold = freeze_batch.approve([source], [other], [source], queue, 'user', 'timestamp')
        self.assertEqual(gold[0]['task_present'], '1')
        self.assertEqual(gold[0]['commune_relevance'], '0')
        self.assertEqual(gold[0]['label_status'], 'approved')
        self.assertEqual(source['task_present'], '0')
        with self.assertRaises(ValueError):
            freeze_batch.approve([source], [other], [source], [], 'user', 'timestamp')

    def test_compare_checks_source_identity_and_detects_conflict(self):
        unit = dict(document_id='d1', annotation_unit_id='u1', source_locations='page:1',
                    member_segment_ids='s1', unit_text='Nội dung tổng hợp kiểm thử.',
                    task_present='0', commune_relevance='0', notes='')
        other = dict(unit, task_present='1', commune_relevance='1')
        queue, metrics = batch.compare([unit], [other], [unit])
        self.assertEqual(len(queue), 1)
        self.assertEqual(metrics[0]['agreement'], 0)
        with self.assertRaises(ValueError):
            batch.compare([unit], [dict(other, unit_text='Nguồn khác')], [unit])

    def test_resolve_requires_rationale_and_preserves_draft(self):
        row = {'research_status': 'BATCH_ADJUDICATION_DRAFT_NOT_GOLD'}
        with self.assertRaises(ValueError):
            batch.resolve(row, '1', '1', 'R01', '')
        with self.assertRaises(ValueError):
            batch.resolve(row, '0', '1', 'R01', 'Lý do')
        batch.resolve(row, '1', '1', 'R01', 'Đã kiểm tra ngữ cảnh.')
        self.assertEqual(row['resolved_task_present'], '1')
        self.assertEqual(row['research_status'], 'BATCH_ADJUDICATION_DRAFT_NOT_GOLD')
