"""QC theo lô trên fixture tổng hợp: provenance, chống ghi đè và giữ phòng cũ."""
import copy
import json
import unittest

import test_task_gold_review as fixtures
import accept_task_gold_qc as qc
import task_gold_core as core


class BatchQCTests(unittest.TestCase):
    setUp = fixtures.TaskGoldTests.setUp
    tearDown = fixtures.TaskGoldTests.tearDown
    review = fixtures.TaskGoldTests.review

    def build_packet(self, duplicate=True):
        self.review()
        first = self.session.tasks()[0]
        aliases = []
        if duplicate:
            other = self.session.review_and_route(first['unit_id'], first['fields'], first['anchor_segment_ids'],
                'SYNTHETIC_ADJ', 'Bản trùng tổng hợp.', evidence_overrides=first['evidence'], checked=True,
                mode='assigned', unit='U1', as_of='2026-12-15', evidence_unit='Mục 1 của căn cứ GIẢ ĐỊNH.',
                inventory_complete=True)
            aliases.append(dict(alias_task_id=other, canonical_task_id=first['task_id']))
        # Chỉ dùng chữ trong nguồn tổng hợp; không tạo dữ liệu hành chính/gold thật.
        field = 'deliverable'
        value = first['fields']['source_text']
        refs = copy.deepcopy(first['evidence']['source_text'])
        changes = {field: value}
        evidence = {field: refs}
        p = self.root / 'evidence/task_gold_review_checks/SYNTHETIC_QC'
        p.mkdir(parents=True)
        core.human.write_json(p / 'state_at_check.json', self.session.state)
        proposal = dict(source_state_sha256=self.session.expected_hash,
            duplicate_alias_proposals=aliases, field_proposals=[dict(task_id=first['task_id'],
                task_sha256=core.fingerprint(first), changes=changes, evidence=evidence,
                source_task_ids=[first['task_id']] + [a['alias_task_id'] for a in aliases])])
        core.human.write_json(p / 'correction_proposals.json', proposal)
        core.human.write_json(p / 'quality_issues.json', self.session.quality_issues())
        route = self.session.state['routing_reviews'][first['task_id']]
        row = dict(task_id=first['task_id'], annotation_unit_id=first['unit_id'], document_id=first['document_id'],
            **dict(first['fields'], **changes), evidence_json=json.dumps(dict(first['evidence'], **evidence)),
            gold_unit=route['gold_unit'], cooperating_units=';'.join(route['cooperating_units']),
            routing_status=route['mode'], routing_as_of=route['routing_as_of'], evidence_unit=route['evidence_unit'])
        core.human.io.write_csv_atomic(p / 'tasks_qc_candidate.csv', list(row), [row])
        self.rehash(p)
        return p

    def rehash(self, packet):
        manifest = dict(source_state_sha256=self.session.expected_hash,
            outputs={p.name: core.human.io.sha256(p) for p in packet.iterdir() if p.name != 'packet_manifest.json'})
        core.human.write_json(packet / 'packet_manifest.json', manifest)

    def apply(self, packet, **overrides):
        params = dict(manifest_sha256=core.human.io.sha256(packet / 'packet_manifest.json'),
            reviewer='SYNTHETIC_USER', rationale='Chấp nhận gói QC fixture.',
            approval_evidence='Đồng ý áp gói tổng hợp này.')
        params.update(overrides)
        return qc.apply_packet(self.session, packet, **params)

    def assert_unwritten(self, digest, revision):
        self.assertEqual(self.session.expected_hash, digest)
        self.assertEqual(self.session.state['revision'], revision)
        self.assertFalse((self.path / 'qc_acceptances').exists())

    def test_applies_once_and_exports_approved_with_original_route_and_alias_history(self):
        packet = self.build_packet()
        before = copy.deepcopy(self.session.state)
        digest = self.session.expected_hash
        route = before['routing_reviews'][self.key]
        snapshot = self.apply(packet)
        self.assertEqual(core.human.io.sha256(snapshot / 'state_before.json'), digest)
        self.assertEqual(self.session.state['revision'], before['revision'] + 1)
        self.assertEqual(self.session.state['labels'], before['labels'])
        self.assertEqual(self.session.state['units'], before['units'])
        self.assertEqual(len(self.session.tasks()), 1)
        alias = self.session.state['duplicate_aliases'][0]['alias_task_id']
        self.assertEqual(next(t for t in self.session.state['tasks']['A'] if t['task_id'] == alias)['fields'],
                         next(t for t in before['tasks']['A'] if t['task_id'] == alias)['fields'])
        current_route = self.session.state['routing_reviews'][self.key]
        self.assertEqual({k: v for k, v in current_route.items() if k not in {'task_sha256', 'qc_fingerprint_rebinding'}},
                         {k: v for k, v in route.items() if k != 'task_sha256'})
        self.assertEqual(self.session.state['field_reviews'][self.key]['previous_review'], before['field_reviews'][self.key])
        self.assertEqual(self.session.progress()['quality_issues'], 0)
        folder = self.session.export(True, 'SYNTHETIC_USER', 'Chấp nhận gói tổng hợp.')
        import evaluate_task_gold
        rows, manifest, _ = evaluate_task_gold.load_gold(folder, self.root)
        self.assertEqual(len(rows), 1)
        self.assertEqual(manifest['batch_qc_acceptances'][0]['reviewer_id'], 'SYNTHETIC_USER')
        self.assertFalse(manifest['E5_document_coverage_complete'])
        self.assertTrue(all(core.human.io.sha256(p) == h for p, h in self.before.items()))
        reloaded = core.Session(self.path, root=self.root)
        self.assertEqual(reloaded.expected_hash, self.session.expected_hash)
        digest, revision = reloaded.expected_hash, reloaded.state['revision']
        with self.assertRaises(ValueError):
            self.apply(packet)
        self.assertEqual(self.session.expected_hash, digest)
        self.assertEqual(self.session.state['revision'], revision)

    def test_rejects_stale_state_and_missing_confirmation_without_write(self):
        packet = self.build_packet(False)
        for params in [dict(reviewer=''), dict(approval_evidence=''), dict(manifest_sha256='0'*64)]:
            digest, revision = self.session.expected_hash, self.session.state['revision']
            with self.assertRaises(ValueError):
                self.apply(packet, **params)
            self.assert_unwritten(digest, revision)
        self.session.mark_document('heldout', 'SYNTHETIC_ADJ', 'Rà nguồn tổng hợp.')
        digest, revision = self.session.expected_hash, self.session.state['revision']
        with self.assertRaisesRegex(ValueError, 'State đã đổi'):
            self.apply(packet)
        self.assert_unwritten(digest, revision)

    def test_rejects_tampered_packet(self):
        packet = self.build_packet()
        (packet / 'tasks_qc_candidate.csv').write_text('đã sửa', encoding='utf-8')
        digest, revision = self.session.expected_hash, self.session.state['revision']
        with self.assertRaisesRegex(ValueError, 'Nội dung gói QC đã đổi'):
            self.apply(packet)
        self.assert_unwritten(digest, revision)

    def test_validation_only_checks_candidate_without_creating_snapshot(self):
        packet = self.build_packet()
        digest, revision = self.session.expected_hash, self.session.state['revision']
        result = self.apply(packet, validate_only=True)
        self.assertEqual(result['projected_progress']['tasks'], 1)
        self.assertFalse(result['data_modified'])
        self.assert_unwritten(digest, revision)
        headers, rows = core.human.io.read_csv_rows(packet / 'tasks_qc_candidate.csv', True)
        rows[0]['gold_unit'] = 'UNKNOWN'
        core.human.io.write_csv_atomic(packet / 'tasks_qc_candidate.csv', headers, rows)
        self.rehash(packet)
        with self.assertRaisesRegex(ValueError, 'khác candidate'):
            self.apply(packet)
        self.assert_unwritten(digest, revision)

    def test_rejects_task_fingerprint_mismatch_before_writing(self):
        packet = self.build_packet(False)
        proposal = core.human.read_json(packet / 'correction_proposals.json')
        proposal['field_proposals'][0]['task_sha256'] = '0' * 64
        core.human.write_json(packet / 'correction_proposals.json', proposal)
        self.rehash(packet)
        digest, revision = self.session.expected_hash, self.session.state['revision']
        with self.assertRaisesRegex(ValueError, 'fingerprint'):
            self.apply(packet)
        self.assert_unwritten(digest, revision)

    def test_rejects_bad_span_even_with_matching_packet_hash(self):
        packet = self.build_packet(False)
        proposal = core.human.read_json(packet / 'correction_proposals.json')
        proposal['field_proposals'][0]['evidence']['deliverable'][0]['start'] += 1
        core.human.write_json(packet / 'correction_proposals.json', proposal)
        self.rehash(packet)
        digest, revision = self.session.expected_hash, self.session.state['revision']
        with self.assertRaisesRegex(ValueError, 'Span khác'):
            self.apply(packet)
        self.assert_unwritten(digest, revision)

    def test_rejects_conflicting_routing_decisions_before_deduplication(self):
        self.review()
        first = self.session.tasks()[0]
        other = self.session.review_and_route(first['unit_id'], first['fields'], first['anchor_segment_ids'],
            'SYNTHETIC_ADJ', 'Khác quyết định tổng hợp.', evidence_overrides=first['evidence'], checked=True,
            mode='abstain', unit='', as_of='2026-12-15', inventory_complete=True)
        packet = self.build_packet(False)
        proposal = core.human.read_json(packet / 'correction_proposals.json')
        proposal['duplicate_alias_proposals'] = [dict(alias_task_id=other, canonical_task_id=self.key)]
        core.human.write_json(packet / 'correction_proposals.json', proposal)
        self.rehash(packet)
        digest, revision = self.session.expected_hash, self.session.state['revision']
        with self.assertRaisesRegex(ValueError, 'quyết định phòng khác'):
            self.apply(packet)
        self.assert_unwritten(digest, revision)


if __name__ == '__main__':
    unittest.main()
