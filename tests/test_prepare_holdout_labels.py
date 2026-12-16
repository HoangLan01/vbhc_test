"""Kiểm thử đồng bộ metadata và bộ A/B holdout bằng dữ liệu tổng hợp."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import prepare_holdout_labels as holdout
import review_near_duplicates as pair_tool
import freeze_refresh_train as freeze
from test_freeze_refresh_train import make_fixture


def fixture(root):
    batch, _ = make_fixture(root)
    io = holdout.metadata
    def read(p):
        return io.read_csv_rows(p, required=True)[1]
    def write(p, rows, headers=None):
        io.write_csv_atomic(p, headers or list(rows[0]), rows)
    docs_path = root / 'data/processed/documents_manifest.csv'
    docs = read(docs_path)
    for doc in docs:
        doc['doc_type'] = 'txt'
    source = root / 'data/raw/heldout2.txt'
    source.write_text('Ngắn', encoding='utf-8')
    second = dict(docs[2], document_id='heldout2', filename=str(source.relative_to(root)), file_sha256=io.sha256(source))
    docs.append(second)
    approved = []
    for doc in docs[2:]:
        row = dict.fromkeys(io.REVIEW_COLUMNS, '')
        row.update(doc, family_id='CONFIRMED_RESERVED_FAMILY', reviewer_id='SYNTHETIC_R',
                   review_status='approved', research_status='SYNTHETIC_METADATA_NOT_GOLD')
        approved.append(row)
        for key in ['family_id', 'doc_date', 'source_url_or_archive', 'permission_basis', 'access_level', 'anonymized']:
            doc[key] = ''
    write(docs_path, docs)
    global_review = []
    for doc in docs:
        row = dict.fromkeys(io.REVIEW_COLUMNS, '')
        row.update(doc, review_status='needs_review', research_status='SYNTHETIC_NOT_GOLD')
        global_review.append(row)
    write(root / 'data/annotations/manifest_metadata_review.csv', global_review)
    write(batch / 'holdout_metadata_gui_recovered.csv', approved)
    segments_path = root / 'data/processed/candidate_segments.csv'
    segments = read(segments_path)
    segments.append(dict(document_id='heldout2', segment_id='s_h2', source_location='page:1/block:1', segment_text='Ngắn'))
    write(segments_path, segments)
    mapping_path = root / 'data/annotations/annotation_unit_mapping_proposals.csv'
    mapping = read(mapping_path)
    import hashlib
    mapping.append(dict(annotation_unit_id='u_h2', document_id='heldout2', member_order='1', segment_id='s_h2',
        source_location='page:1/block:1', segment_text_sha256=hashlib.sha256('Ngắn'.encode()).hexdigest(), derivation='synthetic'))
    write(mapping_path, mapping)
    by_segment = {m['segment_id']: m for m in mapping}
    units = [dict(annotation_unit_id=by_segment[s['segment_id']]['annotation_unit_id'], document_id=s['document_id'],
        source_locations=s['source_location'], member_segment_ids=s['segment_id'], unit_text=s['segment_text'],
        flags='short_lt20' if s['segment_id'] == 's_h2' else '',
        proposal_status='needs_segmentation_review' if s['segment_id'] == 's_h2' else 'identity_proposed',
        task_present='', commune_relevance='', label_status='') for s in segments]
    units_path = root / 'data/annotations/annotation_unit_proposals.csv'
    write(units_path, units)
    pilot_path = root / 'data/annotations/pilot_units_approved.csv'
    write(pilot_path, [], ['document_id', 'annotation_unit_id'])
    prior_pairs = root / 'results/quality/family_candidate_pairs.csv'
    write(prior_pairs, [], ['document_id_a', 'document_id_b', 'review_status'])
    candidate = dict(document_id_a='heldout', document_id_b='heldout2', reason='word5_shingle_similarity_candidate',
                     jaccard='0.8', containment='0.95', review_status='needs_review')
    write(batch / 'near_duplicate_review.csv', [candidate])
    final_docs = [dict(d) for d in docs]
    for d in final_docs:
        if d['document_id'] in {'heldout', 'heldout2'}:
            d['family_id'] = 'CONFIRMED_RESERVED_FAMILY'
    split = read(root / 'data/splits/batch_01_unit_split.csv')
    groups, by_doc = holdout.build_groups(final_docs, split, [candidate])
    partition = [dict(document_id=d['document_id'], proposed_group_id=by_doc[d['document_id']],
        preparation_role='reserved_new_holdout' if d['document_id'].startswith('heldout') else 'legacy_' +
                         next(s['split'] for s in split if s['document_id'] == d['document_id'])) for d in docs]
    write(batch / 'document_partition_proposal.csv', partition)
    reservation_path = root / 'data/splits/research_refresh_holdout_reservation.json'
    reservation_path.write_text(json.dumps(dict(batch=str(batch.relative_to(root)), reserved_documents=[
        dict(document_id=d['document_id'], file_sha256=d['file_sha256'], proposed_group_id=by_doc[d['document_id']])
        for d in docs[2:]])))
    preparation_path = batch / 'preparation_manifest.json'
    prep = holdout.json_read(preparation_path)
    prep['source_paths'].update(units=str(units_path.relative_to(root)), pilot=str(pilot_path.relative_to(root)),
                                family_pairs=str(prior_pairs.relative_to(root)))
    prep['source_hashes'] = {k: io.sha256(root / p) for k, p in prep['source_paths'].items()}
    for name in ['near_duplicate_review.csv', 'document_partition_proposal.csv']:
        prep['output_hashes'][name] = io.sha256(batch / name)
    preparation_path.write_text(json.dumps(prep))
    session = pair_tool.PairSession(batch, root)
    decided = dict(session.rows[0], decision='same_group', review_status='accepted', reviewer_id='SYNTHETIC_R',
        review_notes='Căn cứ tổng hợp.', source_checked='1', reviewed_at='2026-01-01T00:00:00+00:00')
    write(session.path, [decided], pair_tool.FIELDS)
    event = dict(pair_id=decided['pair_id'], phase='committed', action='finalize_pair',
                 decision='same_group', source_checked=True, reviewer_id='SYNTHETIC_R')
    (batch / 'near_duplicate_audit.jsonl').write_text(json.dumps(event) + '\n')
    return batch


class HoldoutPreparationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.batch = fixture(self.root)
        self.before = {p: holdout.metadata.sha256(p) for p in self.root.rglob('*') if p.is_file()}

    def tearDown(self):
        self.temp.cleanup()

    def test_plan_is_read_only_and_preserves_all_units_including_short_qc(self):
        result = holdout.plan(self.batch, self.root)
        self.assertEqual(result['summary']['units'], 2)
        self.assertEqual(result['summary']['segmentation_review_units'], 1)
        self.assertEqual(result['summary']['groups'], 1)
        self.assertTrue(all(holdout.metadata.sha256(p) == h for p, h in self.before.items()))
        self.assertEqual(set(self.before), {p for p in self.root.rglob('*') if p.is_file()})

    def test_prepare_syncs_only_reserved_metadata_and_creates_blank_independent_forms(self):
        result = holdout.prepare(self.batch, self.root)
        self.assertEqual(result['metadata_applied'], 2)
        output = self.batch / holdout.DIRECTORY
        a = holdout.metadata.read_csv_rows(output / 'holdout_annotatorA.csv', True)[1]
        self.assertEqual(a, holdout.metadata.read_csv_rows(output / 'holdout_annotatorB.csv', True)[1])
        self.assertTrue(all(not r[k] for r in a for k in ['task_present', 'commune_relevance', 'annotator_id', 'label_status', 'notes']))
        self.assertTrue(all('flags' not in r and 'prediction' not in r for r in a))
        changed = [p for p, h in self.before.items() if holdout.metadata.sha256(p) != h]
        self.assertEqual(set(changed), {self.root / 'data/processed/documents_manifest.csv',
                                      self.root / 'data/annotations/manifest_metadata_review.csv'})
        before_hash = self.before[self.root / 'data/processed/documents_manifest.csv']
        self.assertTrue(holdout.metadata.verified_reserved_metadata_update(self.root, before_hash))
        self.assertEqual(holdout.check(self.batch, self.root)['annotation_progress'], {'A': 0, 'B': 0})
        with self.assertRaises(ValueError):
            holdout.prepare(self.batch, self.root)

    def test_unreviewed_related_pair_blocks_prepare(self):
        path = self.batch / 'near_duplicate_decisions.csv'
        headers, rows = holdout.metadata.read_csv_rows(path, True)
        rows[0].update(decision='', review_status='needs_review', reviewed_at='')
        holdout.metadata.write_csv_atomic(path, headers, rows)
        with self.assertRaises(ValueError):
            holdout.prepare(self.batch, self.root)
        self.assertFalse((self.batch / holdout.DIRECTORY).exists())

    def test_missing_source_or_unapproved_metadata_blocks_prepare(self):
        path = self.batch / 'holdout_metadata_gui_recovered.csv'
        headers, rows = holdout.metadata.read_csv_rows(path, True)
        rows[0]['review_status'] = 'needs_review'
        holdout.metadata.write_csv_atomic(path, headers, rows)
        with self.assertRaises(ValueError):
            holdout.prepare(self.batch, self.root)
        rows[0]['review_status'] = 'approved'
        holdout.metadata.write_csv_atomic(path, headers, rows)
        (self.root / 'data/raw/heldout2.txt').unlink()
        with self.assertRaises(ValueError):
            holdout.prepare(self.batch, self.root)
        self.assertFalse((self.batch / holdout.DIRECTORY).exists())

    def test_rollback_restores_both_metadata_files_after_second_write_fails(self):
        target = self.root / 'data/annotations/manifest_metadata_review.csv'
        original = holdout.metadata.write_csv_atomic
        def fail(path, *args):
            if path == target:
                raise OSError('SYNTHETIC_WRITE_FAILURE')
            return original(path, *args)
        with patch.object(holdout.metadata, 'write_csv_atomic', side_effect=fail):
            with self.assertRaises(OSError):
                holdout.prepare(self.batch, self.root)
        self.assertTrue(all(holdout.metadata.sha256(p) == h for p, h in self.before.items()))
        self.assertFalse((self.batch / holdout.DIRECTORY).exists())
        self.assertFalse(list(self.root.rglob('*.lock')))

    def test_metadata_transition_rejects_train_change_even_with_forged_after_hash(self):
        holdout.prepare(self.batch, self.root)
        path = self.root / 'data/processed/documents_manifest.csv'
        headers, rows = holdout.metadata.read_csv_rows(path, True)
        rows[0]['doc_date'] = '2026-02-02'
        holdout.metadata.write_csv_atomic(path, headers, rows)
        receipt_path = self.batch / holdout.DIRECTORY / 'metadata_sync_manifest.json'
        receipt = holdout.json_read(receipt_path)
        receipt['after_manifest_sha256'] = holdout.metadata.sha256(path)
        receipt_path.write_text(json.dumps(receipt))
        self.assertFalse(holdout.metadata.verified_reserved_metadata_update(self.root, receipt['before_manifest_sha256']))

    def test_approved_train_snapshot_stays_valid_after_reserved_metadata_sync(self):
        output, _ = freeze.freeze(self.batch, 'SYNTHETIC_R', 'Explicit synthetic approval.', self.root, 1, 1)
        before = holdout.metadata.sha256(output / 'train_combined_units_approved.csv')
        holdout.prepare(self.batch, self.root)
        checked = freeze.check(self.batch, self.root)
        self.assertEqual(checked['current_sources_changed'], 1)
        self.assertEqual(checked['verified_reserved_metadata_updates'], 1)
        self.assertEqual(checked['unsafe_source_changes'], 0)
        self.assertEqual(holdout.metadata.sha256(output / 'train_combined_units_approved.csv'), before)


if __name__ == '__main__':
    unittest.main()
