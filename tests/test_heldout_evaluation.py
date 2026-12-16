"""Fixture tổng hợp cho đánh giá TEST, không truy cập TEST thật."""
import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import evaluate_phobert_test as test_eval
from ai_runtime import sha256,decode_probabilities


class HeldoutTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        for name in [test_eval.GOLD,test_eval.SPLIT]: (self.root/name).parent.mkdir(parents=True,exist_ok=True)
        def write(name,rows):
            with (self.root/name).open('w',encoding='utf-8-sig',newline='') as f:
                w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
        write(test_eval.GOLD,[dict(annotation_unit_id='train_unit',document_id='train_doc',unit_text='TRAIN_SYNTHETIC',
            task_present='INVALID_DO_NOT_READ',commune_relevance='',label_status='draft'),
            dict(annotation_unit_id='test_unit',document_id='test_doc',unit_text='TEST_SYNTHETIC',task_present='1',commune_relevance='1',label_status='approved')])
        write(test_eval.SPLIT,[dict(document_id='train_doc',split='train',family_id='f1',split_group_id='g1'),
                               dict(document_id='test_doc',split='test',family_id='f2',split_group_id='g2')])
        hashes=dict(gold=sha256(self.root/test_eval.GOLD),split=sha256(self.root/test_eval.SPLIT))
        (self.root/test_eval.GOLD).with_suffix('.manifest.json').write_text(json.dumps(dict(approved_sha256=hashes['gold'],split_sha256=hashes['split'])))
        (self.root/test_eval.SPLIT).with_suffix('.manifest.json').write_text(json.dumps(dict(split_sha256=hashes['split'])))
        checkpoint=self.root/test_eval.CHECKPOINT;checkpoint.mkdir(parents=True)
        (checkpoint/'weights').write_bytes(b'SYNTHETIC_NOT_MODEL')
        (checkpoint/'ai_manifest.json').write_text(json.dumps(dict(scope='TARGET_UNIT_DETECTION_DEV_NOT_E3_E4_E5',
            trainable_encoder_layers=2,best_epoch=2,artifact_hashes={'weights':sha256(checkpoint/'weights')},source_hashes=hashes,
            thresholds={'task':.5,'commune_conditional':.5},max_length=128,segmentation='synthetic')))
        runtime=self.root/'apps/govdoc/backend/ai_runtime.py';runtime.parent.mkdir(parents=True);runtime.write_text('SYNTHETIC_RUNTIME')

    def tearDown(self):self.temp.cleanup()

    def test_plan_locks_configuration_before_test_access_and_cannot_be_reselected(self):
        plan=test_eval.prepare(self.root)
        self.assertFalse(plan['test_labels_read_at_preparation'])
        self.assertFalse((self.root/plan['output']/'test_access_started.json').exists())
        self.assertEqual(test_eval.locked_plan(self.root),plan)
        with self.assertRaises(ValueError):test_eval.prepare(self.root)
        (self.root/plan['output']/'evaluation_plan.json').write_text('{}')
        with self.assertRaises(ValueError):test_eval.locked_plan(self.root)

    def test_run_only_selected_model_once_and_preserves_data(self):
        plan=test_eval.prepare(self.root)
        before=sha256(self.root/test_eval.GOLD)
        class FakeDetector:
            def __init__(self,path):pass
            def predict(self,texts):
                if texts!=['TEST_SYNTHETIC']:raise ValueError('Wrong split')
                return [decode_probabilities([.1,.1,.8])]
        metrics=test_eval.run(self.root,FakeDetector)
        self.assertEqual(metrics['E1']['tp'],1)
        self.assertEqual(metrics['E2_oracle']['tp'],1)
        self.assertEqual(sha256(self.root/test_eval.GOLD),before)
        self.assertTrue((self.root/plan['output']/'completion.json').is_file())
        with self.assertRaises(ValueError):test_eval.run(self.root,FakeDetector)

    def test_changed_checkpoint_or_data_rejected_before_test_opened(self):
        plan=test_eval.prepare(self.root)
        (self.root/test_eval.CHECKPOINT/'ai_manifest.json').write_text('{}')
        with self.assertRaises(ValueError):test_eval.locked_plan(self.root)
        self.assertFalse((self.root/plan['output']/'test_access_started.json').exists())

    def test_metric_separates_e1_oracle_e2_and_joint_unit(self):
        gold=[dict(annotation_unit_id='u',document_id='d',task_present='1',commune_relevance='1')]
        _,metrics=test_eval.evaluate_predictions(gold,[decode_probabilities([.6,.1,.3])])
        self.assertEqual(metrics['E1']['fn'],1)
        self.assertEqual(metrics['E2_oracle']['tp'],1)
        self.assertEqual(metrics['joint_relevant_unit']['fn'],1)


if __name__=='__main__':unittest.main()
