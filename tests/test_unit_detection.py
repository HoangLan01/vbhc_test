"""Kiểm thử chống rò rỉ nhóm và cách tính metric E1/E2."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import unit_detection as runner


class UnitDetectionTests(unittest.TestCase):
    def test_transitive_candidates_and_pilot_stay_in_train(self):
        docs = [dict(document_id=f'd{i}', family_id=f'f{i}', file_sha256=f'h{i}') for i in range(12)]
        gold = [dict(document_id=f'd{i}', annotation_unit_id=f'u{i}', label_status='approved',
                     task_present='0', commune_relevance='0') for i in range(12)]
        pairs = [dict(document_id_a='d0', document_id_b='d1'),
                 dict(document_id_a='d1', document_id_b='d2')]
        result = runner.make_split(docs, gold, [{'document_id': 'd0'}], pairs)
        by_doc = {r['document_id']: r for r in result}
        self.assertEqual({by_doc[k]['split'] for k in ('d0', 'd1', 'd2')}, {'train'})
        groups = {}
        for row in result:
            groups.setdefault(row['split_group_id'], set()).add(row['split'])
        self.assertTrue(all(len(values) == 1 for values in groups.values()))
        self.assertEqual(result, runner.make_split(docs, gold, [{'document_id': 'd0'}], pairs))
        self.assertEqual({r['split'] for r in result}, {'train', 'dev', 'test'})

    def test_counts_and_empty_positive_support(self):
        m = runner.metric(['1', '1', '0', '0'], ['1', '0', '1', '0'])
        self.assertEqual((m['tp'], m['fp'], m['fn'], m['tn']), (1, 1, 1, 1))
        self.assertEqual(m['f1'], .5)
        self.assertEqual(runner.metric([], [])['n'], 0)

    def test_split_rejects_unapproved_gold(self):
        with self.assertRaises(ValueError):
            runner.make_split([{'document_id': 'd1'}], [dict(document_id='d1',
                annotation_unit_id='u1', label_status='draft', task_present='1', commune_relevance='1')], [], [])
