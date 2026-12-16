"""Kiểm thử quyết định gần trùng bằng dữ liệu tổng hợp, không đọc corpus thật."""
import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import review_near_duplicates as tool


def write_csv(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def fixture(root):
    batch = root / 'data/annotations/research_refresh/synthetic'
    batch.mkdir(parents=True)
    docs = []
    for key in ['a', 'b', 'c']:
        path = root / 'data/raw' / (key + '.txt')
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('SYNTHETIC ONLY - ' + key, encoding='utf-8')
        docs.append(dict(document_id=key, filename=str(path.relative_to(root)),
                         file_sha256=tool.io.sha256(path), family_id='family_' + key,
                         doc_date='2026-01-01'))
    write_csv(root / 'data/processed/documents_manifest.csv', list(docs[0]), docs)
    candidates = [dict(document_id_a=a, document_id_b=b, reason='word5_shingle_similarity_candidate',
                       jaccard='0.8', containment='0.95', review_status='needs_review')
                  for a, b in [('a', 'b'), ('b', 'c'), ('a', 'c')]]
    write_csv(batch / 'near_duplicate_review.csv', [*tool.CANDIDATE_FIELDS, 'review_status'], candidates)
    part = [dict(document_id=d['document_id'], preparation_role='reserved_new_holdout') for d in docs]
    write_csv(batch / 'document_partition_proposal.csv', list(part[0]), part)
    prep = dict(output_hashes={name: tool.io.sha256(batch / name) for name in
                              ['near_duplicate_review.csv', 'document_partition_proposal.csv']})
    (batch / 'preparation_manifest.json').write_text(json.dumps(prep), encoding='utf-8')
    reservation = root / 'data/splits/research_refresh_holdout_reservation.json'
    reservation.parent.mkdir(parents=True)
    reservation.write_text(json.dumps(dict(batch=str(batch.relative_to(root)), reserved_documents=[
        dict(document_id=d['document_id'], file_sha256=d['file_sha256']) for d in docs])), encoding='utf-8')
    write_csv(batch / 'holdout_metadata_gui_recovered.csv', list(docs[0]), docs)
    return batch


class PairToolTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.batch = fixture(self.root)
        self.session = tool.PairSession(self.batch, self.root)
        self.protected = {p: tool.io.sha256(p) for p in self.root.rglob('*') if p.is_file()}

    def tearDown(self):
        self.session.close()
        self.temp.cleanup()

    def approve(self, index, decision='same_group'):
        self.session.save(index, decision, 'SYNTHETIC_REVIEWER', 'Căn cứ tổng hợp cho kiểm thử.', True)

    def test_check_does_not_create_review_or_audit(self):
        self.assertEqual(self.session.progress()['pending'], 3)
        self.assertFalse(self.session.path.exists())
        self.assertEqual(set(self.protected), {p for p in self.root.rglob('*') if p.is_file()})

    def test_final_decision_requires_source_reviewer_and_reason(self):
        self.session.open()
        before = tool.io.sha256(self.session.path)
        for args in [('same_group', '', 'Lý do', True), ('same_group', 'R', '', True),
                     ('same_group', 'R', 'Lý do', False), ('', 'R', 'Lý do', True),
                     ('needs_source_check', 'R', 'Lý do', True)]:
            with self.assertRaises(ValueError):
                self.session.save(0, *args)
        self.assertEqual(before, tool.io.sha256(self.session.path))
        self.assertFalse((self.batch / 'near_duplicate_backups').exists())

    def test_backup_audit_reload_and_source_snapshots_preserved(self):
        self.session.open()
        before = tool.io.sha256(self.session.path)
        untouched = dict(self.session.rows[1])
        self.approve(0)
        self.assertEqual(self.session.rows[1], untouched)
        backups = list((self.batch / 'near_duplicate_backups').glob('*.csv'))
        self.assertEqual(tool.io.sha256(backups[0]), before)
        self.approve(1, 'different_group')
        self.assertEqual(len(list((self.batch / 'near_duplicate_backups').glob('*.csv'))), 2)
        loaded = tool.PairSession(self.batch, self.root)
        self.assertEqual(loaded.progress()['reviewed'], 2)
        self.assertEqual(loaded.progress()['family_decisions_to_reconcile'], 1)
        audit = (self.batch / 'near_duplicate_audit.jsonl').read_text(encoding='utf-8')
        self.assertNotIn('Căn cứ tổng hợp', audit)
        events = [json.loads(line) for line in audit.splitlines()]
        self.assertEqual(events[-1]['after_sha256'], tool.io.sha256(self.session.path))
        self.assertTrue(all(tool.io.sha256(p) == h for p, h in self.protected.items()))

    def test_draft_retains_choice_without_marking_it_reviewed(self):
        self.session.open()
        self.session.save(0, 'same_group', '', 'Đang xem.', finalize=False)
        self.assertEqual(self.session.rows[0]['decision'], 'same_group')
        self.assertEqual(self.session.progress()['reviewed'], 0)
        self.assertEqual(tool.PairTool.row_label(self.session.rows[0]), 'Nháp: Cùng nhóm')
        self.session.save(1, 'needs_source_check', 'R', 'Cần bản gốc.', finalize=False)
        self.assertEqual(self.session.progress()['needs_source_check'], 1)
        self.assertEqual(tool.PairSession(self.batch, self.root).progress()['pending'], 3)

    def test_transitive_conflict_is_rejected_in_both_orders(self):
        self.session.open()
        self.approve(0)
        self.approve(1)
        before = tool.io.sha256(self.session.path)
        with self.assertRaisesRegex(ValueError, 'Mâu thuẫn'):
            self.approve(2, 'different_group')
        self.assertEqual(before, tool.io.sha256(self.session.path))
        self.session.save(1, '', '', '', finalize=False)
        self.approve(2, 'different_group')
        with self.assertRaisesRegex(ValueError, 'Mâu thuẫn'):
            self.approve(1)

    def test_all_reviewed_does_not_claim_final_holdout_ready(self):
        self.session.open()
        for i in range(3):
            self.approve(i)
        self.assertTrue(self.session.progress()['all_pairs_reviewed'])
        self.assertFalse(self.session.progress()['final_holdout_ready'])

    def test_double_session_external_edit_and_stale_open_are_blocked(self):
        other = tool.PairSession(self.batch, self.root)
        self.session.open()
        with self.assertRaises(ValueError):
            other.open()
        self.session.path.write_bytes(self.session.path.read_bytes() + b'\n')
        with self.assertRaises(ValueError):
            self.approve(0)
        self.session.close()
        with self.assertRaises(ValueError):
            other.open()
        self.assertIsNone(other.lock)

    def test_source_tampering_blocks_final_save_without_blocking_other_pairs(self):
        self.session.open()
        before = tool.io.sha256(self.session.path)
        (self.root / 'data/raw/a.txt').write_text('CHANGED SYNTHETIC SOURCE')
        with self.assertRaises(ValueError):
            self.approve(0)
        self.assertEqual(before, tool.io.sha256(self.session.path))
        loaded = tool.PairSession(self.batch, self.root)
        self.assertEqual(loaded.progress()['source_blocked_pair_numbers'], [1, 3])
        self.session.save(0, 'needs_source_check', 'R', 'Thiếu nguồn.', finalize=False)
        self.approve(1)

    def test_metadata_changed_while_open_blocks_save(self):
        self.session.open()
        p = self.batch / 'holdout_metadata_gui_recovered.csv'
        p.write_bytes(p.read_bytes() + b'\n')
        with self.assertRaises(ValueError):
            self.approve(0)

    def test_modified_identity_or_unverified_final_row_blocks_reload(self):
        self.session.open()
        rows = [dict(r) for r in self.session.rows]
        rows[0]['file_sha256_a'] = 'wrong'
        write_csv(self.session.path, tool.FIELDS, rows)
        with self.assertRaisesRegex(ValueError, 'Identity'):
            tool.PairSession(self.batch, self.root)
        rows[0] = dict(self.session.rows[0], decision='same_group', review_status='accepted')
        write_csv(self.session.path, tool.FIELDS, rows)
        with self.assertRaises(ValueError):
            tool.PairSession(self.batch, self.root)

    def test_modified_snapshot_or_wrong_batch_is_rejected(self):
        p = self.batch / 'near_duplicate_review.csv'
        p.write_bytes(p.read_bytes() + b'\n')
        with self.assertRaisesRegex(ValueError, 'Snapshot'):
            tool.PairSession(self.batch, self.root)
        with self.assertRaises(ValueError):
            tool.PairSession(self.root / 'outside', self.root)

    def test_identical_hash_cannot_be_marked_different(self):
        row = dict(self.session.rows[0], file_sha256_b=self.session.rows[0]['file_sha256_a'],
                   decision='different_group', review_status='different', reviewer_id='R',
                   review_notes='Synthetic', reviewed_at='2026-01-01', source_checked='1')
        with self.assertRaisesRegex(ValueError, 'Mâu thuẫn'):
            tool.validate_decisions([row])

    def test_unordered_pair_identity_is_stable(self):
        self.assertEqual(tool.pair_id(dict(document_id_a='a', document_id_b='b')),
                         tool.pair_id(dict(document_id_a='b', document_id_b='a')))

    def test_exposure_node_uses_hash_alias_and_keeps_its_identity(self):
        digest = self.session.documents['a']['file_sha256']
        exposure = 'EXPOSURE_' + digest[:24]
        path = self.batch / 'near_duplicate_review.csv'
        _, rows = tool.io.read_csv_rows(path, required=True)
        rows[0]['document_id_a'] = exposure
        write_csv(path, [*tool.CANDIDATE_FIELDS, 'review_status'], rows)
        prep_path = self.batch / 'preparation_manifest.json'
        prep = json.loads(prep_path.read_text())
        prep['output_hashes'][path.name] = tool.io.sha256(path)
        prep_path.write_text(json.dumps(prep))
        loaded = tool.PairSession(self.batch, self.root)
        self.assertEqual(loaded.exposure_aliases, {exposure: 'a'})
        self.assertEqual(loaded.rows[0]['document_id_a'], exposure)
        self.assertEqual(loaded.source(exposure), self.root / 'data/raw/a.txt')
        self.assertEqual(loaded.progress()['exposure_alias_nodes'], 1)


if __name__ == '__main__':
    unittest.main()
