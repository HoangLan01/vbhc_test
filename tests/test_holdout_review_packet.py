"""Fixture tổng hợp cho đề xuất theo lô và nghiệm thu nhãn đoạn có nguồn gốc."""
import copy
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import holdout_adjudication_core as adj
import prepare_holdout_review_packet as tool
from test_holdout_adjudication import completed_fixture


class PacketTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.batch, self.original = completed_fixture(self.root)
        self.session = adj.Session(adj.initialize(self.batch, self.root), root=self.root)
        self.before = {p: adj.human.io.sha256(p) for p in self.root.rglob('*') if p.is_file()}
        self.spec = dict(source_state_sha256=self.session.expected_hash, proposals=[dict(
            unit_id='u_heldout', selected_side='A', rationale='Nguồn tổng hợp có hành động.', flags=[])])
        self.target = self.session.path / 'review_packets' / 'SYNTHETIC_PACKET'

    def tearDown(self):
        self.temp.cleanup()

    def test_packet_never_fakes_human_decision_or_changes_originals(self):
        manifest = tool.build(self.session, self.spec, self.target)
        self.assertEqual((manifest['machine_proposals'], manifest['saved_human_decisions']), (1, 0))
        self.assertFalse(manifest['human_confirmation'])
        self.assertFalse(manifest['gold_approved'])
        self.assertTrue(all(adj.human.io.sha256(p) == h for p, h in self.before.items()))
        rows = adj.human.io.read_csv_rows(self.target / 'tasks_candidate.csv', True)[1]
        self.assertEqual(rows[0]['reviewer_id'], '')
        self.assertEqual(rows[0]['label_status'], 'machine_proposed')
        self.assertEqual(rows[0]['task_id'], self.session.original_tasks('u_heldout', 'A')[0]['task_id'])
        self.assertEqual(self.session.state['decisions'], {})

    def test_stale_missing_duplicate_or_extra_proposal_is_rejected_without_output(self):
        cases = [dict(self.spec, source_state_sha256='wrong'), dict(self.spec, proposals=[]),
                 dict(self.spec, proposals=self.spec['proposals'] * 2),
                 dict(self.spec, proposals=self.spec['proposals'] + [dict(self.spec['proposals'][0], unit_id='unknown')])]
        for spec in cases:
            with self.assertRaises(ValueError):
                tool.build(self.session, spec, self.target)
            self.assertFalse(self.target.exists())

    def test_fabricated_field_cannot_enter_packet(self):
        spec = copy.deepcopy(self.spec)
        spec['proposals'][0]['field_patches'] = [dict(field='source_actor', value='Cơ quan không có trong fixture')]
        with self.assertRaises(ValueError):
            tool.build(self.session, spec, self.target)
        self.assertFalse(self.target.exists())

    def test_same_unit_can_select_negative_side_without_fake_tasks(self):
        self.spec['proposals'][0]['selected_side'] = 'B'
        tool.build(self.session, self.spec, self.target)
        rows = adj.human.io.read_csv_rows(self.target / 'units_candidate.csv', True)[1]
        self.assertTrue(all(r['task_present'] == '0' for r in rows))
        self.assertEqual(adj.human.io.read_csv_rows(self.target / 'tasks_candidate.csv', True)[1], [])

    def test_saved_human_decision_is_preserved_and_cannot_be_overridden(self):
        self.session.open()
        try:
            self.session.adjudicate('u_heldout', 'SYNTHETIC_ADJ', 'Nguồn fixture.', True)
        finally:
            self.session.close()
        with self.assertRaises(ValueError):
            tool.build(self.session, self.spec, self.target)
        spec = dict(source_state_sha256=self.session.expected_hash, proposals=[])
        manifest = tool.build(self.session, spec, self.target)
        self.assertEqual(manifest['saved_human_decisions'], 1)
        task = adj.human.io.read_csv_rows(self.target / 'tasks_candidate.csv', True)[1][0]
        self.assertEqual(task['label_status'], 'reviewed_draft')
        self.assertEqual(task['task_text'], self.session.tasks()[0]['fields']['task_text'])

    def test_acceptance_is_explicit_versioned_and_only_unit_labels(self):
        tool.build(self.session, self.spec, self.target)
        with self.assertRaises(ValueError):
            tool.accept_unit_labels(self.session, self.target, '', 'Đồng ý gói fixture.')
        output = tool.accept_unit_labels(self.session, self.target, 'SYNTHETIC_ADJ', 'Đã đọc và duyệt gói fixture.')
        manifest = adj.human.read_json(output / 'approval_manifest.json')
        self.assertEqual(manifest['scope'], 'UNIT_LABELS_ONLY')
        self.assertFalse(manifest['tasks_approved'])
        self.assertFalse(manifest['document_coverage_confirmed'])
        self.assertTrue(all(adj.human.io.sha256(p) == h for p, h in self.before.items()))
        with self.assertRaises(ValueError):
            tool.accept_unit_labels(self.session, self.target, 'R', 'Không ghi đè.')

    def test_tampered_packet_or_state_drift_blocks_acceptance(self):
        tool.build(self.session, self.spec, self.target)
        path = self.target / 'units_candidate.csv'
        path.write_bytes(path.read_bytes() + b'\n')
        with self.assertRaises(ValueError):
            tool.accept_unit_labels(self.session, self.target, 'R', 'Không được duyệt file sửa ngoài.')
        with self.assertRaises(ValueError):
            tool.build(self.session, self.spec, self.target)

    def test_new_human_decision_after_packet_blocks_acceptance(self):
        tool.build(self.session, self.spec, self.target)
        self.session.open()
        try:
            self.session.adjudicate('u_heldout', 'SYNTHETIC_ADJ', 'Quyết định mới.', True)
        finally:
            self.session.close()
        with self.assertRaises(ValueError):
            tool.accept_unit_labels(self.session, self.target, 'R', 'Gói cũ không còn đúng.')
        self.assertFalse((self.target / 'accepted_unit_labels').exists())


class ActorSuggestionTests(unittest.TestCase):
    def test_instruction_labels_and_whole_predicates_are_not_actor_suggestions(self):
        self.assertEqual(tool.actor_header_suggestion('Yêu cầu các: Sở A, Sở B thực hiện.'),'')
        self.assertEqual(tool.actor_header_suggestion('c) Các cơ quan chủ trì tập trung thực hiện các nhiệm vụ, trong đó:'),'')
        self.assertEqual(tool.actor_header_suggestion('- Sở Tài chính: tổng hợp kết quả.'),'Sở Tài chính')


if __name__ == '__main__':
    unittest.main()
