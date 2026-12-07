import importlib.util
import csv
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace


SCRIPT_PATH = Path(__file__).resolve().parents[1] / 'scripts' / 'review_manifest_metadata.py'
SPEC = importlib.util.spec_from_file_location('sf2026_manifest_review', SCRIPT_PATH)
review = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(review)


class ManifestMetadataReviewTests(unittest.TestCase):
    def test_build_review_prefills_verified_date_and_family_suggestion(self):
        manifest = [{
            'document_id': 'd1', 'filename': 'data/raw/a.pdf', 'file_sha256': 'abc',
            'family_id': '', 'doc_date': '', 'doc_type': 'pdf',
            'source_url_or_archive': '', 'permission_basis': '',
            'access_level': '', 'anonymized': '',
        }]
        dates = [{
            'document_id': 'd1', 'verified_iso': '2026-01-02',
            'verification_method': 'manual', 'review_status': 'verified',
        }]
        families = [{
            'document_id_a': 'd1', 'document_id_b': 'd2',
            'containment': '0.8', 'jaccard': '0.6',
        }]
        rows = review.build_review_rows(manifest, dates, families)
        self.assertEqual(rows[0]['doc_date'], '2026-01-02')
        self.assertIn('d2', rows[0]['family_suggestions'])
        self.assertEqual(rows[0]['review_status'], '')

    def test_identity_guard_rejects_filename_or_hash_change(self):
        manifest = [{'document_id': 'd1', 'filename': 'a.pdf', 'file_sha256': 'abc'}]
        valid = [{'document_id': 'd1', 'filename': 'a.pdf', 'file_sha256': 'abc'}]
        review.validate_review_identity(manifest, valid)
        invalid = [{'document_id': 'd1', 'filename': 'b.pdf', 'file_sha256': 'abc'}]
        with self.assertRaises(ValueError):
            review.validate_review_identity(manifest, invalid)

    def test_approve_requires_all_metadata_and_valid_date(self):
        row = {'research_status': ''}
        values = {
            'family_id': 'family-1',
            'doc_date': '2026-11-19',
            'source_url_or_archive': 'archive://source',
            'permission_basis': 'Đã xác nhận quyền dùng',
            'access_level': 'public',
            'anonymized': 'no',
            'reviewer_id': 'R01',
            'review_status': '',
            'review_notes': '',
        }
        review.apply_form_values(row, values, approving=True)
        self.assertEqual(row['review_status'], 'approved')
        self.assertEqual(row['family_id'], 'family-1')
        invalid = dict(values, source_url_or_archive='')
        with self.assertRaises(ValueError):
            review.apply_form_values({}, invalid, approving=True)
        invalid_date = dict(values, doc_date='19/11/2026')
        with self.assertRaises(ValueError):
            review.apply_form_values({}, invalid_date, approving=True)

    def test_family_components_and_ids_are_stable(self):
        pairs = [
            {'document_id_a': 'd1', 'document_id_b': 'd2'},
            {'document_id_a': 'd2', 'document_id_b': 'd3'},
        ]
        components = review.family_components(pairs)
        self.assertEqual(len(components), 1)
        self.assertEqual(components[0], {'d1', 'd2', 'd3'})
        self.assertEqual(review.group_family_id({'d1', 'd2'}), review.group_family_id({'d2', 'd1'}))
        row = {'document_id': 'doc1', 'filename': 'data/raw/Văn bản 01.pdf'}
        self.assertTrue(review.unique_family_id(row).startswith('fam_van_ban_01_'))

    def test_sync_preserves_approved_rows_and_adds_new_rows(self):
        manifest = [
            {'document_id': 'd1', 'filename': 'a.pdf', 'file_sha256': 'aaa'},
            {'document_id': 'd2', 'filename': 'b.pdf', 'file_sha256': 'bbb'},
        ]
        existing = [{
            'document_id': 'd1', 'filename': 'a.pdf', 'file_sha256': 'aaa',
            'family_id': 'fam-1', 'review_status': 'approved',
            'reviewer_id': 'R01', 'research_status': 'METADATA_REVIEW_NOT_GOLD',
            'family_suggestions': 'old-suggestion',
        }]
        generated = [
            {
                'document_id': 'd1', 'filename': 'a.pdf', 'file_sha256': 'aaa',
                'review_status': '', 'family_suggestions': 'new-suggestion',
                'date_suggestion': '', 'date_suggestion_source': '',
            },
            {
                'document_id': 'd2', 'filename': 'b.pdf', 'file_sha256': 'bbb',
                'review_status': '', 'family_suggestions': '',
                'date_suggestion': '', 'date_suggestion_source': '',
            },
        ]
        rows, preserved, added, refreshed = review.sync_review_rows(manifest, existing, generated)
        self.assertEqual([row['document_id'] for row in rows], ['d1', 'd2'])
        self.assertEqual(preserved, 1)
        self.assertEqual(added, 1)
        self.assertEqual(refreshed, 1)
        self.assertEqual(rows[0]['family_id'], 'fam-1')
        self.assertEqual(rows[0]['review_status'], 'approved')
        self.assertEqual(rows[0]['family_suggestions'], 'new-suggestion')
        self.assertEqual(rows[1]['review_status'], 'needs_review')
        self.assertEqual(rows[1]['research_status'], 'METADATA_REVIEW_NOT_GOLD')

    def test_sync_rejects_identity_change_or_removed_review_row(self):
        generated = [{'document_id': 'd1', 'filename': 'a.pdf', 'file_sha256': 'aaa'}]
        with self.assertRaises(ValueError):
            review.sync_review_rows(
                [{'document_id': 'd1', 'filename': 'a.pdf', 'file_sha256': 'aaa'}],
                [{'document_id': 'd1', 'filename': 'renamed.pdf', 'file_sha256': 'aaa'}],
                generated,
            )
        with self.assertRaises(ValueError):
            review.sync_review_rows(
                [{'document_id': 'd1', 'filename': 'a.pdf', 'file_sha256': 'aaa'}],
                [{'document_id': 'd2', 'filename': 'b.pdf', 'file_sha256': 'bbb'}],
                generated,
            )

    def test_source_ready_scope_skips_missing_documents(self):
        rows = [
            {'document_id': 'd1'},
            {'document_id': 'd2'},
            {'document_id': 'd3'},
        ]
        statuses = {'d1': 'ok', 'd2': 'missing', 'd3': 'ok'}
        self.assertEqual(review.review_scope_indices(rows, statuses, True), [0, 2])
        self.assertEqual(review.review_scope_indices(rows, statuses, False), [0, 1, 2])
        with self.assertRaises(ValueError):
            review.review_scope_indices(rows, {'d1': 'ok'}, True)

    def test_machine_date_suggestion_does_not_set_doc_date_or_approve(self):
        rows = [
            {
                'document_id': 'd1', 'doc_date': '', 'date_suggestion': '',
                'date_suggestion_source': '', 'review_status': 'needs_review',
            },
            {
                'document_id': 'd2', 'doc_date': '2026-01-01', 'date_suggestion': '',
                'date_suggestion_source': '', 'review_status': 'approved',
            },
        ]
        counts = review.merge_machine_date_suggestions(rows, [
            {'document_id': 'd1', 'candidate_iso': '2026-11-20', 'confidence': 'high'},
            {'document_id': 'd2', 'candidate_iso': '2026-11-21', 'confidence': 'high'},
        ])
        self.assertEqual(counts['high'], 1)
        self.assertEqual(rows[0]['date_suggestion'], '2026-11-20')
        self.assertEqual(rows[0]['date_suggestion_source'], 'local_date_extraction:high')
        self.assertEqual(rows[0]['doc_date'], '')
        self.assertEqual(rows[0]['review_status'], 'needs_review')
        self.assertEqual(rows[1]['doc_date'], '2026-01-01')

    def test_autofill_only_updates_source_ready_and_does_not_copy_reviewer(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            review_path = temp_root / 'review.csv'
            source_path = temp_root / 'source.csv'
            base = {column: '' for column in review.REVIEW_COLUMNS}
            approved = dict(
                base, document_id='d1', filename='data/raw/a.pdf', file_sha256='a',
                family_id='f1', doc_date='2026-01-01', doc_type='pdf',
                source_url_or_archive='local_archive:data/raw/a.pdf',
                permission_basis='same-policy', access_level='internal',
                anonymized='yes', reviewer_id='R01', review_status='approved',
            )
            source_ready = dict(
                base, document_id='d2', filename='data/raw/b.pdf', file_sha256='b',
                doc_type='pdf', review_status='needs_review',
            )
            missing = dict(
                base, document_id='d3', filename='data/raw/c.pdf', file_sha256='c',
                doc_type='pdf', review_status='needs_review',
            )
            with review_path.open('w', encoding='utf-8-sig', newline='') as stream:
                writer = csv.DictWriter(stream, fieldnames=review.REVIEW_COLUMNS)
                writer.writeheader()
                writer.writerows([approved, source_ready, missing])
            with source_path.open('w', encoding='utf-8-sig', newline='') as stream:
                writer = csv.DictWriter(stream, fieldnames=['document_id', 'raw_status'])
                writer.writeheader()
                writer.writerows([
                    {'document_id': 'd1', 'raw_status': 'ok'},
                    {'document_id': 'd2', 'raw_status': 'ok'},
                    {'document_id': 'd3', 'raw_status': 'missing'},
                ])
            old_root = review.ROOT
            review.ROOT = temp_root
            try:
                with redirect_stdout(io.StringIO()):
                    review.autofill(SimpleNamespace(
                        output='review.csv', family_suggestions='families.csv',
                        source_status='source.csv', only_source_ready=True,
                        copy_reviewer=False,
                    ))
            finally:
                review.ROOT = old_root
            _headers, rows = review.read_csv_rows(review_path, required=True)
            by_id = {row['document_id']: row for row in rows}
            self.assertEqual(by_id['d2']['permission_basis'], 'same-policy')
            self.assertEqual(by_id['d2']['access_level'], 'internal')
            self.assertEqual(by_id['d2']['reviewer_id'], '')
            self.assertEqual(by_id['d2']['review_status'], 'needs_review')
            self.assertEqual(by_id['d3']['permission_basis'], '')
            self.assertEqual(by_id['d3']['family_id'], '')


if __name__ == '__main__':
    unittest.main()
