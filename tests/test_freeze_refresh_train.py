"""Fixture tổng hợp kiểm tra khóa TRAIN, giữ nguồn và ngăn rò rỉ holdout."""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import freeze_refresh_train as freeze
import adjudicate_batch as review
from e2_context import build_context


def make_fixture(root):
    batch = root / 'data/annotations/research_refresh/synthetic'
    batch.mkdir(parents=True)
    documents, segments, units, mapping = [], [], [], []
    for doc_id, keys in [('train', ['old', 'new']), ('test', ['test']), ('heldout', ['heldout'])]:
        texts = ['Nội dung tổng hợp phục vụ kiểm thử phần mềm ' + key + '.' for key in keys]
        source = root / 'data/raw' / (doc_id + '.txt')
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text('\n'.join(texts), encoding='utf-8')
        documents.append(dict(document_id=doc_id, filename=str(source.relative_to(root)),
            file_sha256=freeze.io.sha256(source), family_id=doc_id, doc_date='2026-01-01',
            source_url_or_archive='synthetic_archive', permission_basis='synthetic_only',
            access_level='internal', anonymized='yes'))
        for index, (key, text) in enumerate(zip(keys, texts), 1):
            segment = dict(document_id=doc_id, segment_id='s_' + key,
                           source_location='page:1/block:' + str(index), segment_text=text)
            unit = dict(document_id=doc_id, annotation_unit_id='u_' + key,
                        source_locations=segment['source_location'], member_segment_ids=segment['segment_id'],
                        unit_text=text, task_present='0', commune_relevance='0', label_status='approved',
                        label_origin='independent_AB_agreement', approval_id='old_gold', approved_by='OLD_APPROVER')
            segments.append(segment)
            units.append(unit)
            mapping.append(dict(annotation_unit_id=unit['annotation_unit_id'], document_id=doc_id,
                member_order='1', segment_id=segment['segment_id'], source_location=segment['source_location'],
                segment_text_sha256=hashlib.sha256(text.encode()).hexdigest(), derivation='synthetic_identity'))
    relative = dict(documents='data/processed/documents_manifest.csv', segments='data/processed/candidate_segments.csv',
                    gold='data/annotations/gold_v2.csv', split='data/splits/batch_01_unit_split.csv',
                    mapping='data/annotations/annotation_unit_mapping_proposals.csv')
    def write(path, rows):
        freeze.io.write_csv_atomic(path, list(rows[0]), rows)
    gold = [u for u in units if u['annotation_unit_id'] in {'u_old', 'u_test'}]
    split = [dict(document_id=d, family_id=d, split_group_id=d, split=s, pilot_exposed_group='0')
             for d, s in [('train', 'train'), ('test', 'test')]]
    for name, rows in [('documents', documents), ('segments', segments), ('gold', gold), ('split', split), ('mapping', mapping)]:
        write(root / relative[name], rows)
    freeze.io.write_json_atomic((root / relative['gold']).with_suffix('.manifest.json'),
        dict(approved_sha256=freeze.io.sha256(root / relative['gold']), split_sha256=freeze.io.sha256(root / relative['split'])))
    freeze.io.write_json_atomic(root / 'data/splits/research_refresh_holdout_reservation.json', dict(
        batch=str(batch.relative_to(root)), reserved_documents=[{k: documents[2][k] for k in ['document_id', 'file_sha256']}]))
    new = dict(units[1], task_present='', commune_relevance='', annotator_id='', label_status='', notes='')
    write(batch / 'train_review_A.csv', [new])
    a = dict(new, task_present='1', commune_relevance='1', annotator_id='A', label_status='draft')
    b = dict(new, task_present='0', commune_relevance='0', annotator_id='B', label_status='draft')
    context = [{k: u[k] for k in review.IDENTITY} for u in units if u['document_id'] == 'train']
    for name, rows in [('train_refresh_annotatorA.csv', [a]), ('train_refresh_annotatorB.csv', [b]),
                       ('train_context_units.csv', context), ('train_unit_mapping.csv', [mapping[1]])]:
        write(batch / name, rows)
    train_segments = [s for s in segments if s['document_id'] == 'train']
    old_context = dict(build_context(units[0], train_segments), task_present='0', commune_relevance='0',
                       original_label_status='approved', group_review_required=False)
    new_context = build_context(units[1], train_segments)
    for name, row in [('train_existing_with_context.jsonl', old_context), ('train_new_context.jsonl', new_context)]:
        (batch / name).write_text(json.dumps(row, ensure_ascii=False) + '\n', encoding='utf-8')
    outputs = ['train_review_A.csv', 'train_unit_mapping.csv', 'train_existing_with_context.jsonl', 'train_new_context.jsonl']
    freeze.io.write_json_atomic(batch / 'preparation_manifest.json', dict(source_paths=relative,
        source_hashes={k: freeze.io.sha256(root / v) for k, v in relative.items()},
        output_hashes={n: freeze.io.sha256(batch / n) for n in outputs}))
    queue, metrics = review.compare([a], [b], context)
    review.resolve(queue[0], '1', '0', 'SYNTHETIC_REVIEWER', 'Nhiệm vụ ngoài phạm vi trong fixture tổng hợp.')
    decisions = batch / 'train_refresh_adjudication.csv'
    write(decisions, queue)
    write(batch / 'train_refresh_annotation_qc.csv', metrics)
    paths, _, _ = review.review_paths(root, batch)
    freeze.io.write_json_atomic(decisions.with_suffix('.manifest.json'), dict(
        source_paths={k: str(p.relative_to(root)) for k, p in paths.items()},
        source_hashes={k: freeze.io.sha256(p) for k, p in paths.items()}))
    candidate = review.build_review_candidate([a], [b], context, queue)
    candidate_path = batch / 'train_refresh_reviewed_candidate.csv'
    write(candidate_path, candidate)
    freeze.io.write_json_atomic(candidate_path.with_suffix('.manifest.json'), dict(
        candidate_sha256=freeze.io.sha256(candidate_path),
        source_paths={k: str(p.relative_to(root)) for k, p in paths.items()},
        source_hashes={k: freeze.io.sha256(p) for k, p in paths.items()}))
    event = dict(event_type='batch_adjudication.saved', annotation_unit_id=queue[0]['annotation_unit_id'],
        adjudicator_id=queue[0]['adjudicator_id'], resolved_task_present='1', resolved_commune_relevance='0',
        utc=queue[0]['updated_utc'], output_sha256=freeze.io.sha256(decisions))
    decisions.with_suffix('.audit.jsonl').write_text(json.dumps(event) + '\n', encoding='utf-8')
    return batch, gold


class FreezeRefreshTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.batch, self.gold = make_fixture(self.root)
        self.original = {p: freeze.io.sha256(p) for p in self.root.rglob('*') if p.is_file()}

    def tearDown(self):
        self.temp.cleanup()

    def approve(self, **kwargs):
        return freeze.freeze(self.batch, 'SYNTHETIC_APPROVER', 'Explicit synthetic approval only.',
                             self.root, expected_new=1, expected_old=1, **kwargs)

    def test_approved_subset_and_combined_preserve_old_labels_and_sources(self):
        output, manifest = self.approve()
        new = freeze.io.read_csv_rows(output / 'train_refresh_units_approved.csv')[1]
        combined = freeze.io.read_csv_rows(output / 'train_combined_units_approved.csv')[1]
        self.assertEqual(len(new), 1)
        self.assertEqual(len(combined), 2)
        self.assertTrue(all(r['label_status'] == 'approved' for r in combined))
        self.assertEqual((new[0]['task_present'], new[0]['commune_relevance']), ('1', '0'))
        self.assertTrue(all(combined[0][k] == v for k, v in self.gold[0].items()))
        context = freeze.read_jsonl(output / 'train_combined_approved_with_context.jsonl')
        self.assertEqual([r['source_component'] for r in context], ['existing_train_gold', 'train_refresh_approved'])
        self.assertTrue(all(r['label_status'] == 'approved' for r in context))
        self.assertTrue(manifest['training_permitted'])
        self.assertFalse(manifest['training_executed'])
        self.assertTrue(all(freeze.io.sha256(p) == h for p, h in self.original.items()))
        self.assertEqual(freeze.check(self.batch, self.root)['total_approved'], 2)

    def test_refuses_missing_approval_or_repeated_freeze(self):
        with self.assertRaises(ValueError):
            freeze.freeze(self.batch, '', '', self.root, 1, 1)
        self.assertFalse((self.batch / freeze.OUTPUT_DIR).exists())
        output, _ = self.approve()
        digest = freeze.io.sha256(output / 'train_combined_units_approved.csv')
        with self.assertRaises(ValueError):
            self.approve()
        self.assertEqual(freeze.io.sha256(output / 'train_combined_units_approved.csv'), digest)

    def test_changed_candidate_or_source_prevents_approval(self):
        p = self.batch / 'train_refresh_reviewed_candidate.csv'
        p.write_bytes(p.read_bytes() + b'\n')
        with self.assertRaises(ValueError):
            self.approve()
        self.assertFalse((self.batch / freeze.OUTPUT_DIR).exists())

    def test_missing_raw_source_prevents_approval(self):
        (self.root / 'data/raw/train.txt').unlink()
        with self.assertRaises(ValueError):
            self.approve()
        self.assertFalse((self.batch / freeze.OUTPUT_DIR).exists())

    def test_modified_audit_prevents_approval(self):
        path = self.batch / 'train_refresh_adjudication.audit.jsonl'
        event = freeze.read_jsonl(path)[0]
        event['resolved_task_present'] = '0'
        path.write_text(json.dumps(event) + '\n')
        with self.assertRaises(ValueError):
            self.approve()

    def test_changed_approved_output_or_snapshot_is_detected(self):
        output, _ = self.approve()
        p = output / 'train_combined_mapping.csv'
        p.write_bytes(p.read_bytes() + b'\n')
        with self.assertRaises(ValueError):
            freeze.check(self.batch, self.root)

    def test_mapping_rejects_duplicate_members_and_changed_source_text(self):
        unit = self.gold[0]
        mapping = freeze.io.read_csv_rows(self.root / 'data/annotations/annotation_unit_mapping_proposals.csv')[1][:1]
        segments = freeze.io.read_csv_rows(self.root / 'data/processed/candidate_segments.csv')[1]
        with self.assertRaises(ValueError):
            freeze.validate_mapping([unit], mapping + mapping, segments)
        changed = [dict(segments[0], segment_text='Changed synthetic text'), *segments[1:]]
        with self.assertRaises(ValueError):
            freeze.validate_mapping([unit], mapping, changed)

    def test_wrong_expected_counts_prevent_approval(self):
        with self.assertRaises(ValueError):
            freeze.freeze(self.batch, 'SYNTHETIC_APPROVER', 'Synthetic approval.', self.root)
        self.assertFalse((self.batch / freeze.OUTPUT_DIR).exists())


if __name__ == '__main__':
    unittest.main()
