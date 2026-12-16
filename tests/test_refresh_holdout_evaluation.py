"""Kiểm thử đánh giá holdout mới bằng fixture tổng hợp, không dùng nhãn thật."""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import evaluate_refresh_holdout as tool
import holdout_adjudication_core as adj
import prepare_holdout_review_packet as packets
from test_holdout_adjudication import completed_fixture
from ai_runtime import decode_probabilities


class RefreshEvaluationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.batch, _ = completed_fixture(self.root)
        session = adj.Session(adj.initialize(self.batch, self.root), root=self.root)
        packet = session.path / 'review_packets/SYNTHETIC_PACKET'
        spec = dict(source_state_sha256=session.expected_hash, proposals=[dict(
            unit_id='u_heldout', selected_side='A', rationale='Nguồn tổng hợp.', flags=[])])
        packets.build(session, spec, packet)
        self.approved = packets.accept_unit_labels(session, packet, 'SYNTHETIC_ADJ', 'Đã duyệt fixture tổng hợp.')
        self.gold = self.root / 'data/annotations/gold_batch_01_units_approved_v2.csv'
        shutil.copy2(self.root / 'data/annotations/gold_v2.csv', self.gold)
        old = tool.read_rows(self.gold)
        train_rows = [r for r in old if r['document_id'] == 'train']
        train = self.batch / 'approved_train_v1'
        train.mkdir()
        adj.human.io.write_csv_atomic(train / 'train_combined_units_approved.csv', list(train_rows[0]), train_rows)
        split = tool.read_rows(self.root / 'data/splits/batch_01_unit_split.csv')
        adj.human.io.write_csv_atomic(train / 'train_combined_split.csv', list(split[0]), [r for r in split if r['split'] == 'train'])
        hashes = {p.name: tool.sha256(p) for p in train.iterdir()}
        tool.write_new(train / 'approval_manifest.json', dict(approved=True, training_permitted=True, output_hashes=hashes))
        runtime = self.root / 'apps/govdoc/backend/ai_runtime.py'
        runtime.parent.mkdir(parents=True)
        shutil.copy2(tool.ROOT / 'apps/govdoc/backend/ai_runtime.py', runtime)
        source = self.root / 'scripts/evaluate_refresh_holdout.py'
        source.parent.mkdir()
        shutil.copy2(Path(tool.__file__), source)
        checkpoint = self.root / tool.CHECKPOINT
        checkpoint.mkdir(parents=True)
        (checkpoint / 'SYNTHETIC_WEIGHTS').write_bytes(b'NOT_A_REAL_MODEL')
        manifest = dict(scope='TARGET_UNIT_DETECTION_DEV_NOT_E3_E4_E5', best_epoch=3,
            trainable_encoder_layers=2, thresholds=tool.THRESHOLDS, max_length=128,
            training_dataset='approved_train_refresh', approved_train_directory=str(train.relative_to(self.root)),
            runtime_code_sha256=tool.sha256(runtime), segmentation='synthetic_not_real_inference',
            counts=dict(train=len(train_rows), dev=0),
            artifact_hashes={'SYNTHETIC_WEIGHTS': tool.sha256(checkpoint / 'SYNTHETIC_WEIGHTS')},
            source_hashes=dict(gold=tool.sha256(self.gold),
                split=tool.sha256(self.root / 'data/splits/batch_01_unit_split.csv'),
                approved_train_manifest=tool.sha256(train / 'approval_manifest.json'),
                **{'approved_train_' + name: h for name, h in hashes.items()}))
        tool.write_new(checkpoint / 'ai_manifest.json', manifest)

    def tearDown(self):
        self.temp.cleanup()

    def prepare(self):
        return tool.prepare(self.root, self.approved, self.batch)

    def test_preflight_checks_approved_mapping_and_disjoint_groups_without_prediction(self):
        result = tool.validate_inputs(self.root, self.approved, self.batch)
        self.assertEqual(result['summary']['units'], 2)
        self.assertEqual(result['summary']['gold_task_units'], 1)
        self.assertEqual(result['summary']['group_overlap'], 0)
        self.assertFalse((self.root / tool.REGISTER).exists())

    def test_locked_plan_cannot_reselect_or_change_artifact(self):
        plan = self.prepare()
        self.assertEqual(tool.locked_plan(self.root), plan)
        with self.assertRaises(ValueError):
            self.prepare()
        (self.root / tool.CHECKPOINT / 'SYNTHETIC_WEIGHTS').write_bytes(b'CHANGED')
        with self.assertRaises(ValueError):
            tool.locked_plan(self.root)
        self.assertFalse((self.root / plan['output'] / 'prediction_access_started.json').exists())

    def test_run_once_preserves_data_and_reports_actual_metrics(self):
        plan = self.prepare()
        before = {name: tool.sha256(self.root / name) for name in plan['source_hashes']}
        class Detector:
            def __init__(self, path):
                pass
            def predict(self, texts):
                return [decode_probabilities([0.1, 0.1, 0.8]), decode_probabilities([0.9, 0.05, 0.05])]
        metrics = tool.run(self.root, Detector)
        self.assertEqual(metrics['E1']['tp'], 1)
        self.assertEqual(metrics['E1']['tn'], 1)
        self.assertEqual(metrics['E2_oracle']['n'], 1)
        self.assertTrue(all(tool.sha256(self.root / name) == h for name, h in before.items()))
        output = self.root / plan['output']
        complete = tool.read_json(output / 'completion.json')
        self.assertTrue(all(tool.sha256(output / name) == h for name, h in complete['output_hashes'].items()))
        self.assertNotIn('Nội dung', (output / 'predictions.jsonl').read_text(encoding='utf-8'))
        with self.assertRaises(ValueError):
            tool.run(self.root, Detector)

    def test_invalid_probability_and_changed_threshold_decoding_are_rejected(self):
        gold = [dict(annotation_unit_id='u', document_id='d', task_present='1', commune_relevance='1')]
        for probs in [[float('nan'), 0, 1], [0.8, 0.8, 0], [-0.1, 0.1, 1]]:
            with self.assertRaises(ValueError):
                tool.evaluate(gold, [dict(probabilities=probs)])
        pred = decode_probabilities([0.6, 0.1, 0.3])
        _, metrics = tool.evaluate(gold, [pred])
        self.assertEqual(metrics['E1']['fn'], 1)
        self.assertEqual(metrics['E2_oracle']['tp'], 1)
        self.assertEqual(metrics['joint_relevant_unit']['fn'], 1)
        pred['pred_task_present'] = '1'
        with self.assertRaises(ValueError):
            tool.evaluate(gold, [pred])

    def test_gold_mutation_is_rejected_before_holdout_prediction(self):
        plan = self.prepare()
        path = self.approved / 'units_approved.csv'
        path.write_bytes(path.read_bytes() + b'\n')
        with self.assertRaises(ValueError):
            tool.locked_plan(self.root)
        self.assertFalse((self.root / plan['output'] / 'prediction_access_started.json').exists())

    def test_family_leakage_is_rejected(self):
        split = [dict(document_id='h', family_id='shared', split_group_id='holdout_group')]
        legacy = [dict(document_id='t', family_id='shared', split_group_id='train_group')]
        with self.assertRaisesRegex(ValueError, 'family'):
            tool.validate_separation(split, legacy, [], [], [])
        legacy[0]['family_id'] = 'other'
        partition = [dict(proposed_group_id='holdout_group', preparation_role='legacy_train')]
        with self.assertRaisesRegex(ValueError, 'gần trùng'):
            tool.validate_separation(split, legacy, [], [], partition)
        legacy[0]['document_id'] = 'h'
        with self.assertRaisesRegex(ValueError, 'trùng tài liệu'):
            tool.validate_separation(split, legacy, [], [], [])

    def test_failure_preserves_access_marker_and_partial_run_without_retry(self):
        plan = self.prepare()
        class Broken:
            def __init__(self, path):
                pass
            def predict(self, texts):
                return []
        with self.assertRaises(ValueError):
            tool.run(self.root, Broken)
        output = self.root / plan['output']
        self.assertTrue((output / 'failure.json').exists())
        self.assertFalse((output / 'completion.json').exists())
        with self.assertRaises(ValueError):
            tool.run(self.root, Broken)


if __name__ == '__main__':
    unittest.main()
