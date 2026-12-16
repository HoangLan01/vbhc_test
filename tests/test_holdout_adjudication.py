"""Đối soát bằng fixture tổng hợp: bảo toàn A/B, trường, task ID và lịch sử."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import holdout_adjudication_core as tool
from test_prepare_holdout_labels import fixture


def completed_fixture(root, same_positive=False):
    batch = fixture(root)
    import prepare_holdout_labels as prep
    prep.prepare(batch, root)
    path = tool.human.initialize(batch, root)
    for role in ['A', 'B']:
        s = tool.human.Session(path, role, root)
        s.open()
        try:
            for unit in s.active_units():
                key = unit['annotation_unit_id']
                if key == 'u_heldout' and (role == 'A' or same_positive):
                    fields = dict.fromkeys(tool.human.FIELDS, '')
                    fields.update(source_text=unit['unit_text'], task_text=unit['unit_text'], commune_relevance='1')
                    s.save_task(key, fields, unit['member_segment_ids'].split(';'), role, 'Nguồn tổng hợp.')
                    s.finish_units([key], role, 'Rà nhiệm vụ tổng hợp.', source_checked=True)
                else:
                    s.finish_units([key], role, 'Âm tính tổng hợp.', no_tasks=True, source_checked=True)
        finally:
            s.close()
    return batch, path


class AdjudicationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.batch, self.original = completed_fixture(self.root)
        self.before = {p: tool.human.io.sha256(p) for p in self.root.rglob('*') if p.is_file()}
        self.path = tool.initialize(self.batch, self.root)
        self.session = tool.Session(self.path, root=self.root)
        self.session.open()

    def tearDown(self):
        self.session.close()
        self.temp.cleanup()

    def test_conflicts_pending_negatives_reused_and_source_never_changed(self):
        p = self.session.progress()
        self.assertEqual((p['mandatory_total'], p['mandatory_done'], p['positive_fields_total']), (1, 0, 1))
        self.assertEqual(p['units_completed'], 1)
        self.assertNotIn('u_heldout', self.session.state['labels']['A'])
        self.assertEqual(self.session.state['labels']['A']['u_h2']['source'], 'independent_AB_agreement_reused_draft')
        self.assertTrue(all(tool.human.io.sha256(p) == h for p, h in self.before.items()))
        self.assertFalse(p['gold_approved'])

    def test_load_B_is_not_decision_and_does_not_destroy_A(self):
        original_ids = [t['task_id'] for t in self.session.original_tasks('u_heldout', 'A')]
        self.session.load_side('u_heldout', 'B', 'ADJ', 'Nạp B để xem.')
        self.assertEqual(self.session.tasks('u_heldout'), [])
        self.assertEqual(self.session.progress()['mandatory_done'], 0)
        self.assertEqual(self.session.state['decisions'], {})
        self.session.adjudicate('u_heldout', 'ADJ', 'Nguồn tổng hợp không giao việc.', True, no_tasks=True)
        self.assertEqual(self.session.progress()['mandatory_done'], 1)
        self.session.load_side('u_heldout', 'A', 'ADJ', 'Xem lại A.')
        self.assertEqual([t['task_id'] for t in self.session.tasks('u_heldout')], original_ids)
        self.assertEqual(self.session.progress()['mandatory_done'], 0)
        self.assertEqual(len({t['task_id'] for t in self.session.state['tasks']['A']}), len(self.session.state['tasks']['A']))

    def test_decision_requires_reviewer_reason_source_and_saved_tasks(self):
        digest = self.session.expected_hash
        for reviewer, reason, checked in [('', 'Có lý do.', True), ('R', '', True), ('R', 'Có lý do.', False)]:
            with self.assertRaises(ValueError):
                self.session.adjudicate('u_heldout', reviewer, reason, checked)
        with self.assertRaises(ValueError):
            self.session.adjudicate('u_heldout', 'R', 'Không xóa task ngầm.', True, no_tasks=True)
        self.assertEqual(self.session.expected_hash, digest)
        self.session.adjudicate('u_heldout', 'ADJ', 'Căn cứ nguồn tổng hợp.', True)
        self.assertEqual(self.session.state['decisions']['u_heldout']['selected_origin'], 'A')
        self.assertEqual(self.session.state['labels']['A']['u_heldout']['annotator_id'], 'ADJ')
        self.assertEqual(self.session.state['labels']['A']['u_heldout']['label_status'], 'draft')

    def test_edit_reopens_decision_and_document_coverage(self):
        self.session.adjudicate('u_heldout', 'ADJ', 'Đã đối chiếu.', True)
        self.session.mark_document('heldout', 'ADJ', 'Đã xem hết nguồn tổng hợp.')
        task = self.session.tasks('u_heldout')[0]
        fields = dict(task['fields'], commune_relevance='0')
        self.session.save_task('u_heldout', fields, task['anchor_segment_ids'], 'ADJ', 'Sửa phạm vi.', task['task_id'], task['evidence'])
        self.assertEqual(self.session.progress()['mandatory_done'], 0)
        self.assertEqual(self.session.progress()['documents_checked'], 0)
        self.assertEqual(self.session.state['seed_origins']['u_heldout'], 'edited')
        with self.assertRaises(ValueError):
            self.session.mark_document('heldout', 'ADJ', 'Chưa rà lại.')

    def test_split_preserves_parents_and_requires_confirmation_of_new_fields(self):
        parent = self.session.tasks('u_heldout')[0]['task_id']
        children = self.session.derive_tasks([parent], ['Task giả 1', 'Task giả 2'], 'ADJ', 'Tách nhiệm vụ tổng hợp.')
        self.assertEqual(len(children), 2)
        self.assertTrue(all(t['derived_from'] == [parent] for t in self.session.tasks('u_heldout')))
        with self.assertRaises(ValueError):
            self.session.adjudicate('u_heldout', 'ADJ', 'Chưa lưu span.', True)

    def test_export_records_pending_gates_and_hashes_without_approval(self):
        folder = self.session.export()
        manifest = tool.human.read_json(folder / 'export_manifest.json')
        self.assertFalse(manifest['ready_for_human_acceptance'])
        self.assertFalse(manifest['gold_approved'])
        self.assertTrue((folder / 'tasks_adjudicated_draft.csv').is_file())
        rows = tool.human.io.read_csv_rows(folder / 'adjudication_review.csv', True)[1]
        self.assertEqual({r['annotation_unit_id']: r['review_status'] for r in rows},
                         {'u_heldout': 'pending', 'u_h2': 'agreement_reused_draft'})
        self.assertTrue(all(tool.human.io.sha256(folder / n) == h for n, h in manifest['outputs'].items()))
        self.assertTrue(all(tool.human.io.sha256(p) == h for p, h in self.before.items()))

    def test_snapshot_drift_and_parallel_writer_are_blocked(self):
        other = tool.Session(self.path, root=self.root)
        with self.assertRaises(ValueError):
            other.open()
        original = self.original / 'state.json'
        original.write_text(original.read_text(encoding='utf-8') + '\n', encoding='utf-8')
        with self.assertRaises(ValueError):
            self.session.adjudicate('u_heldout', 'ADJ', 'Nguồn đổi.', True)
        with self.assertRaises(ValueError):
            tool.Session(self.path, root=self.root)

    def test_reopen_preserves_decisions_and_validates_audit_hash(self):
        self.session.adjudicate('u_heldout', 'ADJ', 'Nguồn tổng hợp.', True)
        digest = self.session.expected_hash
        self.assertEqual(tool.initialize(self.batch, self.root), self.path)
        reopened = tool.Session(self.path, root=self.root)
        self.assertEqual(reopened.expected_hash, digest)
        self.assertEqual(reopened.progress()['mandatory_done'], 1)
        self.assertTrue((self.path / 'backups').is_dir())
        state = self.path / 'state.json'
        state.write_text(state.read_text(encoding='utf-8') + '\n', encoding='utf-8')
        with self.assertRaises(ValueError):
            tool.Session(self.path, root=self.root)

    def test_identical_positive_fields_are_reused_but_page_coverage_still_gated(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            batch, _ = completed_fixture(root, same_positive=True)
            session = tool.Session(tool.initialize(batch, root), root=root)
            session.open()
            try:
                self.assertEqual(session.progress()['mandatory_total'], 0)
                self.assertEqual(session.progress()['positive_fields_total'], 1)
                self.assertEqual(session.progress()['positive_fields_done'], 0)
                with self.assertRaises(ValueError):
                    session.mark_document('heldout', 'ADJ', 'Chưa rà trường trống.')
                session.adjudicate('u_heldout', 'ADJ', 'Đã rà cả trường trống.', True)
                session.mark_document('heldout', 'ADJ', 'Đã rà nguồn tổng hợp.')
                session.mark_document('heldout2', 'ADJ', 'Đã rà nguồn tổng hợp.')
                manifest = tool.human.read_json(session.export() / 'export_manifest.json')
                self.assertTrue(manifest['ready_for_human_acceptance'])
                self.assertFalse(manifest['gold_approved'])
            finally:
                session.close()

    def test_same_labels_but_different_task_text_is_mandatory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            batch, original = completed_fixture(root, same_positive=True)
            b = tool.human.Session(original, 'B', root)
            b.open()
            try:
                task = b.tasks('u_heldout')[0]
                fields = dict(task['fields'], task_text='Diễn đạt lại nhiệm vụ tổng hợp của người B.')
                b.save_task('u_heldout', fields, task['anchor_segment_ids'], 'B', 'Chuẩn hóa câu.', task['task_id'])
                b.finish_units(['u_heldout'], 'B', 'Đã rà.', source_checked=True)
                queue = tool.compare(b)
                self.assertEqual(queue['u_heldout']['reason'], 'task_records_differ')
                self.assertTrue(queue['u_heldout']['positive'])
            finally:
                b.close()

    def test_incomplete_independent_B_blocks_preparation_without_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            batch, original = completed_fixture(root)
            b = tool.human.Session(original, 'B', root)
            b.open()
            try:
                b.reopen_unit('u_heldout', 'B', 'Chưa chốt lại.')
            finally:
                b.close()
            with self.assertRaises(ValueError):
                tool.initialize(batch, root)
            self.assertFalse((batch / tool.human.DIRECTORY / tool.FOLDER).exists())


if __name__ == '__main__':
    unittest.main()
