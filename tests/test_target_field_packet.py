"""Fixture không nhạy cảm cho gói field, nghiệm thu và chặn nhãn máy/holdout."""
import copy
import json
import unittest

import test_train_dev_task_proposals as fixtures
import target_field_packet as tool
import target_field_rules as rules


class RulesTests(unittest.TestCase):
    def test_deadlines_preserve_relative_periodic_quarters_and_do_not_invent_iso(self):
        for raw, expected in [('trước ngày 20/12/2026', ('trước ngày', '2026-12-20')),
                ('trước ngày 15 hàng tháng', ('định kỳ', '')),
                ('trong quý IV/2026', ('trong khoảng', '')),
                ('không quá 10 ngày làm việc kể từ khi nhận đủ hồ sơ', ('tương đối', ''))]:
            self.assertEqual(rules.normalize_deadline(raw), expected)
            self.assertTrue(rules.field_candidates('Thực hiện '+raw+'.')['deadline_raw'])
        self.assertEqual(rules.normalize_deadline('từ 01/12/2026 đến 20/12/2026')[1], '')
        self.assertEqual(rules.field_candidates('Căn cứ Quyết định số 1 ngày 20/12/2026.')['deadline_raw'], [])

    def test_actor_role_and_product_are_literal_proposals_not_assignments(self):
        text = 'Giao Phòng giả định chủ trì xây dựng kế hoạch năm 2027 để triển khai.'
        proposals = rules.field_candidates(text)
        self.assertEqual(proposals['source_actor'][0]['value'], 'Phòng giả định')
        self.assertEqual(proposals['deliverable'][0]['value'], 'kế hoạch năm 2027')
        actor = proposals['source_actor'][0]
        role, span = rules.role_candidate(text, [actor['start'], actor['end']])
        self.assertEqual(role, 'chủ trì')
        self.assertEqual(text[span[0]:span[1]], role)
        self.assertEqual(rules.field_candidates('Căn cứ Báo cáo số 1 và kế hoạch đã ban hành.')['deliverable'], [])


class PacketTests(unittest.TestCase):
    setUp = fixtures.ProposalTests.setUp
    tearDown = fixtures.ProposalTests.tearDown
    write = fixtures.ProposalTests.write
    make = fixtures.ProposalTests.make

    def packet(self):
        source, _ = self.make()
        self.batch = source
        return tool.build(source, root=self.root)[0]

    def approve(self, packet, **kwargs):
        return tool.accept(packet, tool.core.human.io.sha256(packet/'packet_manifest.json'), 'SYNTHETIC_USER',
            'Đã rà task/trường vắng mặt trên fixture.', 'Đồng ý gói fixture.', root=self.root, **kwargs)

    def test_pending_packet_preserves_ids_source_and_requires_real_approval_before_training(self):
        packet = self.packet()
        manifest, rows, _ = tool.verify_packet(packet, self.root)
        self.assertEqual(len(rows), 2)
        self.assertFalse(manifest['training_permitted'])
        self.assertEqual(manifest['summary']['reused_negative_units'], 2)
        self.assertEqual(manifest['summary']['excluded_conflicts'], 1)
        self.assertTrue(all(r['reviewer_id'] == '' for r in rows))
        with self.assertRaises(ValueError):
            tool.load_approved(packet/'approved_fields_v1', self.root)
        source = tool.core.human.read_json(self.batch/'review_workbench/state.json')
        self.assertEqual({r['task_id'] for r in rows}, {t['task_id'] for t in source['tasks']['A'] if t['lifecycle'] == 'active'})
        self.assertTrue(all(tool.core.human.io.sha256(p) == h for p, h in self.original.items()))
        report = (packet/'review.html').read_text(encoding='utf-8')
        self.assertIn("connect-src 'none'", report)
        self.assertIn('candidate_sha256', report)

    def test_batch_approval_creates_new_artifact_without_fabricating_gui_reviews(self):
        packet = self.packet()
        original = tool.core.human.io.sha256(packet/'candidates.json')
        approved = self.approve(packet)
        rows, negative, receipt = tool.load_approved(approved, self.root)
        self.assertTrue(receipt['training_permitted'])
        self.assertEqual({r['split'] for r in rows}, {'train', 'dev'})
        self.assertFalse(receipt['individual_GUI_reviews_created'])
        self.assertEqual(negative[0]['field_supervision'], 'task_presence_only_other_field_labels_unknown')
        self.assertEqual(tool.core.human.io.sha256(packet/'candidates.json'), original)
        with self.assertRaises(ValueError):
            self.approve(packet)

    def test_rejects_tampered_packet_and_stale_source_state(self):
        packet = self.packet()
        path = self.batch/'review_workbench/state.json'
        path.write_bytes(path.read_bytes()+b' ')
        with self.assertRaisesRegex(ValueError, 'Nguồn đã đổi'):
            self.approve(packet)
        self.assertFalse((packet/'approved_fields_v1').exists())

    def test_review_edits_must_keep_source_spans_and_cannot_change_split(self):
        packet = self.packet()
        rows = tool.core.human.read_json(packet/'candidates.json')
        edit = dict(task_id=rows[0]['task_id'], fields={'source_actor': 'Cơ quan không có trong nguồn'})
        decisions = self.root/'edits.json'
        def save():
            decisions.write_text(json.dumps(dict(candidate_sha256=tool.core.human.io.sha256(packet/'candidates.json'), edits=[edit])), encoding='utf-8')
        save()
        with self.assertRaisesRegex(ValueError, 'Span khác'):
            self.approve(packet, decisions=decisions)
        edit['split'] = 'test'
        save()
        with self.assertRaisesRegex(ValueError, 'Không sửa ID/split'):
            self.approve(packet, decisions=decisions)

    def test_partitions_block_same_hash_or_family_cross_split_and_reserved_ids(self):
        docs = [dict(document_id='d1', split='train', file_sha256='x'), dict(document_id='d2', split='dev', file_sha256='x')]
        splits = [dict(document_id='d1', split='train', family_id='f1'), dict(document_id='d2', split='dev', family_id='f2')]
        with self.assertRaisesRegex(ValueError, 'Cùng file nguồn'):
            tool.verify_partitions(docs, splits, [])
        docs[1]['file_sha256'] = 'y'
        splits[1]['family_id'] = 'f1'
        with self.assertRaisesRegex(ValueError, 'Nhóm gần trùng'):
            tool.verify_partitions(docs, splits, [])
        splits[1]['family_id'] = 'f2'
        with self.assertRaisesRegex(ValueError, 'holdout'):
            tool.verify_partitions(docs, splits, [dict(document_id='d1', file_sha256='z')])


if __name__ == '__main__':
    unittest.main()
