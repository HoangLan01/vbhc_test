"""Kiểm tra bảo toàn nguồn và điều kiện chốt nhãn batch."""
import sys
import json
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import adjudicate_batch as batch
import freeze_batch


class BatchTests(unittest.TestCase):
    def test_review_candidate_uses_only_saved_human_labels_and_never_marks_approved(self):
        first = dict(document_id='d', annotation_unit_id='u1', source_locations='page:1',
                     member_segment_ids='s1', unit_text='Nguồn tổng hợp một.',
                     task_present='0', commune_relevance='0', notes='', annotator_id='A')
        second = dict(first, annotation_unit_id='u2', member_segment_ids='s2', unit_text='Nguồn tổng hợp hai.')
        a = [first, second]
        b = [dict(first, annotator_id='B', task_present='1', commune_relevance='1'), dict(second, annotator_id='B')]
        decisions, _ = batch.compare(a, b, a)
        with self.assertRaises(ValueError):
            batch.build_review_candidate(a, b, a, decisions)
        batch.resolve(decisions[0], '1', '0', 'SYNTHETIC_R', 'Lý do tổng hợp.')
        result = batch.build_review_candidate(a, b, a, decisions)
        self.assertEqual([(r['task_present'], r['commune_relevance']) for r in result], [('1', '0'), ('0', '0')])
        self.assertEqual([r['label_origin'] for r in result], ['human_adjudication', 'independent_AB_agreement'])
        self.assertTrue(all(r['label_status'] == 'reviewed_draft' and 'approved_by' not in r for r in result))
        self.assertEqual(first['task_present'], '0')

    def test_refresh_paths_are_separate_from_legacy_and_reject_outside_root(self):
        root = Path(tempfile.gettempdir()) / 'synthetic_research_root'
        inputs, output, qc = batch.review_paths(root, Path('data/annotations/research_refresh/synthetic'))
        self.assertEqual(output.name, 'train_refresh_adjudication.csv')
        self.assertEqual(inputs['context'].name, 'train_context_units.csv')
        self.assertEqual(output.parent, qc.parent)
        _, old_output, _ = batch.review_paths(root)
        self.assertNotEqual(output, old_output)
        self.assertEqual(old_output.name, 'gold_batch_01_adjudication.csv')
        with self.assertRaises(ValueError):
            batch.review_paths(root, Path('../outside'))

    def test_saved_queue_keeps_resolutions_and_rejects_changed_identity(self):
        source = dict(document_id='d', annotation_unit_id='u', source_locations='page:1',
                      member_segment_ids='s', unit_text='Nguồn tổng hợp.',
                      task_present='0', commune_relevance='0', notes='')
        expected, _ = batch.compare([source], [dict(source, task_present='1', commune_relevance='1')], [source])
        resolved = [dict(expected[0])]
        batch.resolve(resolved[0], '1', '0', 'SYNTHETIC_R', 'Căn cứ tổng hợp.')
        batch.validate_saved_queue(resolved, expected)
        self.assertEqual(resolved[0]['resolved_task_present'], '1')
        for changed in [[], [dict(resolved[0], label_a_task='1')],
                        [dict(resolved[0], resolved_commune_relevance='')]]:
            with self.assertRaises(ValueError):
                batch.validate_saved_queue(changed, expected)

    def test_refresh_rejects_holdout_and_changed_units_or_same_annotator(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / 'data/annotations/research_refresh/synthetic'
            folder.mkdir(parents=True)
            unit = dict(document_id='train', annotation_unit_id='u', source_locations='page:1',
                        member_segment_ids='s', unit_text='Nguồn tổng hợp.',
                        task_present='0', commune_relevance='0', notes='', annotator_id='A')
            def write(path, rows):
                batch.storage.write_csv_atomic(path, list(rows[0]), rows)
            write(folder / 'train_review_A.csv', [unit])
            split_path = root / 'data/splits/batch_01_unit_split.csv'
            write(split_path, [dict(document_id='train', split='train'), dict(document_id='heldout', split='test')])
            reservation = root / 'data/splits/research_refresh_holdout_reservation.json'
            reservation.write_text(json.dumps(dict(batch=str(folder.relative_to(root)), reserved_documents=[dict(document_id='heldout')])))
            other = dict(unit, annotator_id='B')
            batch.validate_refresh_sources(root, folder, [unit], [other])
            for invalid in [dict(other, document_id='heldout'), dict(other, unit_text='Nội dung khác'),
                            dict(other, annotator_id='A'), dict(other, annotator_id='')]:
                with self.assertRaises(ValueError):
                    batch.validate_refresh_sources(root, folder, [unit], [invalid])

    def test_refresh_qc_is_read_only_on_check_and_prepare_preserves_sources_and_resolutions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            relative = Path('data/annotations/research_refresh/synthetic')
            folder = root / relative
            folder.mkdir(parents=True)
            unit = dict(document_id='train', annotation_unit_id='u', source_locations='page:1',
                        member_segment_ids='s', unit_text='Nguồn tổng hợp.',
                        task_present='0', commune_relevance='0', notes='', annotator_id='A')
            for name, row in [('train_review_A.csv', unit), ('train_refresh_annotatorA.csv', unit),
                              ('train_refresh_annotatorB.csv', dict(unit, annotator_id='B', task_present='1', commune_relevance='1')),
                              ('train_context_units.csv', unit)]:
                batch.storage.write_csv_atomic(folder / name, list(row), [row])
            batch.storage.write_csv_atomic(root / 'data/splits/batch_01_unit_split.csv',
                                           ['document_id', 'split'], [dict(document_id='train', split='train')])
            (root / 'data/splits/research_refresh_holdout_reservation.json').write_text(json.dumps(
                dict(batch=str(relative), reserved_documents=[])))
            initial = {p: batch.storage.sha256(p) for p in root.rglob('*') if p.is_file()}
            output = folder / 'train_refresh_adjudication.csv'
            with patch.object(batch.storage, 'ROOT', root):
                with patch.object(sys, 'argv', ['adjudicate_batch.py', '--batch', str(relative), '--check']):
                    batch.main()
                self.assertFalse(output.exists())
                self.assertEqual(set(initial), {p for p in root.rglob('*') if p.is_file()})
                with patch.object(sys, 'argv', ['adjudicate_batch.py', '--batch', str(relative), '--prepare']):
                    batch.main()
                rows = batch.storage.read_csv_rows(output)[1]
                self.assertEqual(len(rows), 1)
                batch.resolve(rows[0], '1', '0', 'SYNTHETIC_R', 'Lý do tổng hợp.')
                batch.storage.write_csv_atomic(output, batch.COLUMNS, rows)
                resolved_hash = batch.storage.sha256(output)
                with patch.object(sys, 'argv', ['adjudicate_batch.py', '--batch', str(relative), '--prepare']):
                    batch.main()
                self.assertEqual(batch.storage.sha256(output), resolved_hash)
                self.assertTrue(all(batch.storage.sha256(p) == h for p, h in initial.items()))
                self.assertFalse((folder / ('.' + output.name + '.lock')).exists())
                with patch.object(sys, 'argv', ['adjudicate_batch.py', '--batch', str(relative), '--export-review']):
                    batch.main()
                candidate = folder / 'train_refresh_reviewed_candidate.csv'
                manifest = json.loads(candidate.with_suffix('.manifest.json').read_text(encoding='utf-8'))
                self.assertFalse(manifest['approved'])
                self.assertFalse(manifest['training_permitted'])
                self.assertEqual(manifest['unit_count'], 1)
                digest = batch.storage.sha256(candidate)
                with patch.object(sys, 'argv', ['adjudicate_batch.py', '--batch', str(relative), '--export-review']):
                    batch.main()
                self.assertEqual(batch.storage.sha256(candidate), digest)
                candidate.write_bytes(candidate.read_bytes() + b'\n')
                with patch.object(sys, 'argv', ['adjudicate_batch.py', '--batch', str(relative), '--export-review']):
                    with self.assertRaises(ValueError):
                        batch.main()
                self.assertTrue(all(batch.storage.sha256(p) == h for p, h in initial.items()))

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
