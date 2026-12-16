"""Fixture tổng hợp cho QC, nhiệm vụ có span và A/B riêng trong workbench holdout."""
import copy
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import holdout_annotation_core as tool
import prepare_holdout_labels as preparation
from test_prepare_holdout_labels import fixture


class HoldoutAnnotationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.batch = fixture(self.root)
        preparation.prepare(self.batch, self.root)
        self.before = {p: tool.io.sha256(p) for p in self.root.rglob('*') if p.is_file()}
        self.path = tool.initialize(self.batch, self.root)
        self.session = tool.Session(self.path, 'A', self.root)
        self.session.open()
        self.key = 'u_heldout'

    def tearDown(self):
        self.session.close()
        self.temp.cleanup()

    def fields(self, key=None):
        unit = self.session.unit(key or self.key)
        source = self.session.segments[unit['member_segment_ids'].split(';')[0]]
        fields = dict.fromkeys(tool.FIELDS, '')
        fields.update(source_text=source['segment_text'], task_text=unit['unit_text'], commune_relevance='1')
        return fields

    def save(self, **kwargs):
        return self.session.save_task(self.key, self.fields(), ['s_heldout'], 'SYNTHETIC_R', 'Đã xem nguồn fixture.', **kwargs)

    def test_initialize_never_prefills_tasks_or_labels_and_preserves_parent_files(self):
        self.assertEqual(self.session.progress()['tasks'], 0)
        self.assertEqual(self.session.progress()['units_completed'], 0)
        self.assertTrue(all(tool.io.sha256(p) == h for p, h in self.before.items()))
        self.assertEqual(tool.Session(self.path, 'B', self.root).tasks(), [])

    def test_qc_batch_keep_does_not_assign_task_labels(self):
        with self.assertRaises(ValueError):
            self.session.mark_qc(['u_h2'], 'keep', 'R', 'Tổng hợp.', False)
        self.session.mark_qc(['u_h2'], 'keep', 'R', 'Tổng hợp.', True)
        self.assertEqual(self.session.progress()['qc_pending'], 0)
        self.assertEqual(self.session.progress()['units_completed'], 0)
        self.assertEqual(self.session.state['labels']['B'], {})

    def test_human_bulk_negative_records_only_current_role_and_no_fake_tasks(self):
        ids = [u['annotation_unit_id'] for u in self.session.active_units()]
        self.session.finish_units(ids, 'A_R', 'Người duyệt kiểm tra các vị trí tổng hợp.', True, True)
        self.assertEqual(self.session.progress()['units_completed'], 2)
        self.assertEqual(self.session.progress()['tasks'], 0)
        self.assertEqual(tool.Session(self.path, 'B', self.root).progress()['units_completed'], 0)
        export = self.session.export()
        rows = tool.io.read_csv_rows(export / 'units_annotatorA.csv', True)[1]
        self.assertTrue(all(r['task_present'] == '0' and r['label_status'] == 'draft' for r in rows))
        self.assertEqual(tool.io.read_csv_rows(export / 'tasks_annotatorA.csv', True)[1], [])

    def test_task_fields_are_sourced_and_unit_labels_come_from_human_tasks(self):
        key = self.save()
        task = self.session.tasks()[0]
        ref = task['evidence']['source_text'][0]
        raw = self.session.segments[ref['segment_id']]['segment_text']
        self.assertEqual(raw[ref['start']:ref['end']], task['fields']['source_text'])
        self.assertEqual(self.session.progress()['units_completed'], 0)
        self.session.finish_units([self.key], 'R', 'Đã rà hết nhiệm vụ trong đoạn.', source_checked=True)
        self.assertEqual(self.session.state['labels']['A'][self.key]['task_present'], '1')
        self.assertEqual(self.session.state['labels']['A'][self.key]['commune_relevance'], '1')
        self.session.mark_document('heldout', 'R', 'Đã kiểm tra PDF tổng hợp.')
        self.assertEqual(self.session.progress()['documents_checked'], 1)
        self.save(task_id=key)
        self.assertEqual(self.session.tasks()[0]['task_id'], key)
        self.assertEqual(self.session.progress()['documents_checked'], 0)
        self.assertEqual(self.session.progress()['units_completed'], 0)
        export = self.session.export()
        row = tool.io.read_csv_rows(export / 'tasks_annotatorA.csv', True)[1][0]
        self.assertEqual(row['label_status'], 'reviewed_draft')
        self.assertEqual(row['gold_unit'], '')
        self.assertNotIn('approved_by', row)

    def test_invalid_actor_quote_date_and_span_are_rejected_without_writing(self):
        initial = self.session.expected_hash
        for field, value in [('source_actor', 'Cơ quan không tồn tại trong nguồn'),
                             ('source_text', 'Trích dẫn ngoài nguồn.'), ('deadline_iso', '2026-01-01')]:
            fields = self.fields()
            fields[field] = value
            with self.assertRaises(ValueError):
                self.session.save_task(self.key, fields, ['s_heldout'], 'R', 'Tổng hợp.')
        with self.assertRaises(ValueError):
            self.session.save_task(self.key, self.fields(), ['s_heldout'], 'R', 'Tổng hợp.',
                evidence_overrides={'source_text': [dict(segment_id='s_h2', start=0, end=2)]})
        self.assertEqual(self.session.expected_hash, initial)
        self.assertFalse((self.path / 'backups').exists())

    def test_exact_human_selected_span_is_preserved(self):
        fields = self.fields()
        refs = [dict(segment_id='s_heldout', start=0, end=len(fields['source_text']))]
        self.session.save_task(self.key, fields, ['s_heldout'], 'R', 'Tổng hợp.', evidence_overrides={'source_text': refs})
        stored = self.session.tasks()[0]['evidence']['source_text'][0]
        self.assertEqual(stored['start'], 0)
        self.assertEqual(stored['end'], len(fields['source_text']))
        self.assertEqual(stored['coordinate'], 'raw_segment_text')

    def test_paraphrase_never_gets_fabricated_exact_span_and_reopen_keeps_tasks(self):
        fields = self.fields()
        fields['task_text'] = 'Diễn đạt tổng hợp của người, không phải nguyên văn.'
        key = self.session.save_task(self.key, fields, ['s_heldout'], 'R', 'Tổng hợp.')
        self.assertEqual(self.session.tasks()[0]['evidence']['task_text'], [])
        self.assertEqual(self.session.tasks()[0]['task_text_evidence_kind'], 'human_normalization_from_source_quote')
        self.session.finish_units([self.key], 'R', 'Đã rà.', source_checked=True)
        self.session.reopen_unit(self.key, 'R', 'Rà lại.')
        self.assertEqual(self.session.progress()['units_completed'], 0)
        self.assertEqual(self.session.tasks()[0]['task_id'], key)

    def test_split_merge_units_preserve_all_original_text_and_parent_ids(self):
        text = self.session.unit(self.key)['unit_text']
        parts = [text[:text.index(' ')], text[text.index(' ')+1:]]
        children = self.session.split_unit(self.key, parts, 'R', 'Hai mảnh tổng hợp.')
        self.assertEqual(self.session.state['units'][self.key]['lifecycle'], 'superseded')
        self.assertEqual(len(self.session.active_units()), 3)
        with self.assertRaises(ValueError):
            self.session.merge_units([children[0], 'u_h2'], 'R', 'Khác tài liệu.')
        merged = self.session.merge_units(children, 'R', 'Gộp lại đúng thứ tự.')
        self.assertEqual(' '.join(self.session.unit(merged)['unit_text'].split()), ' '.join(text.split()))
        self.session.validate_structure(self.session.state)
        self.assertTrue(all(tool.io.sha256(p) == h for p, h in self.before.items()))

    def test_structural_edits_cannot_discard_human_labels_or_letters(self):
        with self.assertRaises(ValueError):
            self.session.split_unit(self.key, ['Mất chữ', 'Nguồn khác'], 'R', 'Tổng hợp.')
        self.session.finish_units([self.key], 'R', 'Tổng hợp không nhiệm vụ.', True, True)
        with self.assertRaises(ValueError):
            self.session.split_unit(self.key, ['Nội dung', self.session.unit(self.key)['unit_text'][9:]], 'R', 'Tổng hợp.')

    def test_task_split_merge_keep_ancestors_and_require_field_reconfirmation(self):
        first = self.save()
        children = self.session.derive_tasks([first], ['Nhiệm vụ tổng hợp 1.', 'Nhiệm vụ tổng hợp 2.'], 'R', 'Tách.')
        self.assertEqual(len(self.session.tasks()), 2)
        self.assertTrue(all(t['label_status'] == 'draft' for t in self.session.tasks()))
        with self.assertRaises(ValueError):
            self.session.finish_units([self.key], 'R', 'Chưa đủ trường.', source_checked=True)
        merged = self.session.derive_tasks(children, ['Nhiệm vụ tổng hợp gộp.'], 'R', 'Gộp.')
        self.assertEqual(len(self.session.tasks()), 1)
        self.assertEqual(self.session.tasks()[0]['derived_from'], children)
        self.assertEqual(self.session.tasks()[0]['task_id'], merged[0])
        self.assertEqual(next(t for t in self.session.state['tasks']['A'] if t['task_id'] == first)['lifecycle'], 'superseded')

    def test_no_task_cannot_silently_remove_existing_tasks(self):
        self.save()
        with self.assertRaises(ValueError):
            self.session.finish_units([self.key], 'R', 'Không nhiệm vụ.', True, True)
        self.session.delete_tasks([self.session.tasks()[0]['task_id']], 'R', 'Loại task tổng hợp.')
        self.session.finish_units([self.key], 'R', 'Không nhiệm vụ sau rà soát.', True, True)
        self.assertEqual(self.session.progress()['tasks'], 0)

    def test_locks_audit_backups_and_external_edit_guards(self):
        other = tool.Session(self.path, 'B', self.root)
        with self.assertRaises(ValueError):
            other.open()
        before = self.session.expected_hash
        self.save()
        backup = next((self.path / 'backups').glob('*.json'))
        self.assertEqual(tool.io.sha256(backup), before)
        self.assertNotIn('Đã xem nguồn fixture', (self.path / 'audit.jsonl').read_text(encoding='utf-8'))
        self.session.state_path.write_bytes(self.session.state_path.read_bytes() + b'\n')
        with self.assertRaises(ValueError):
            self.save()
        with self.assertRaises(ValueError):
            tool.Session(self.path, 'A', self.root)

    def test_source_change_blocks_commit(self):
        (self.root / 'data/raw/heldout.txt').write_text('SYNTHETIC SOURCE CHANGED', encoding='utf-8')
        with self.assertRaises(ValueError):
            self.save()

    def test_other_role_cannot_reuse_annotator_identity_or_see_tasks_in_ui_data(self):
        self.save()
        self.session.close()
        b = tool.Session(self.path, 'B', self.root)
        b.open()
        try:
            self.assertEqual(b.tasks(), [])
            with self.assertRaises(ValueError):
                b.finish_units([self.key], 'SYNTHETIC_R', 'Tổng hợp.', True, True)
            b.finish_units([self.key], 'SYNTHETIC_B', 'Người B kiểm tra độc lập.', True, True)
            export = b.export()
            self.assertEqual(tool.io.read_csv_rows(export / 'tasks_annotatorB.csv', True)[1], [])
        finally:
            b.close()


if __name__ == '__main__':
    unittest.main()
