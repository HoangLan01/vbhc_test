"""Kiểm thử CV nhóm E1/E2 bằng dữ liệu tổng hợp và trainer giả; không nạp PhoBERT."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import cv_unit_detection as cv


def synthetic_rows():
    rows = []
    labels = [('0', '0'), ('0', '0'), ('1', '1'), ('1', '0')]
    for g in range(12):
        for j, (task, commune) in enumerate(labels):
            rows.append(dict(annotation_unit_id=f'SYN_{g}_{j}', document_id=f'DOC_{g}', group=f'G{g % 10}',
                             origin_split='train', unit_text='GIẢ ĐỊNH', task_present=task, commune_relevance=commune))
    return rows


class FakeTrainer:
    """Xác suất phụ thuộc nhãn: p_task cao với unit dương, p_commune thấp (0,4) với 1/0."""
    def __init__(self, threads=1):
        self.calls = []

    def run(self, train_rows, eval_rows, config, epochs, on_epoch):
        train_ids = {r['annotation_unit_id'] for r in train_rows}
        assert not train_ids & {r['annotation_unit_id'] for r in eval_rows}
        self.calls.append((config['name'], len(train_rows), len(eval_rows)))
        for epoch in range(1, epochs + 1):
            probs = []
            for r in eval_rows:
                if r['task_present'] == '0':
                    probs.append([0.8, 0.1, 0.1])
                elif r['commune_relevance'] == '1':
                    probs.append([0.1, 0.2, 0.7])
                else:  # p_commune = 0.54/0.9 = 0.6 -> ngưỡng 0,5 sai; cần ngưỡng cao hơn
                    probs.append([0.1, 0.36, 0.54])
            on_epoch(epoch, 1.0 / epoch, probs, None, None)


class CVTests(unittest.TestCase):
    def test_folds_keep_groups_together(self):
        rows = synthetic_rows()
        fold_of, load = cv.assign_folds(rows, k=5, seed=1)
        self.assertEqual(set(fold_of), {r['group'] for r in rows})
        self.assertEqual(sum(f['units'] for f in load), len(rows))
        self.assertEqual(fold_of, cv.assign_folds(rows, k=5, seed=1)[0])

    def test_threshold_selection_fixes_all_commune_prediction(self):
        records = []
        for i in range(10):
            records.append(dict(gold_task=1, gold_commune=1, p_task=.9, p_commune=.78))
            records.append(dict(gold_task=1, gold_commune=0, p_task=.9, p_commune=.6))
            records.append(dict(gold_task=0, gold_commune=0, p_task=.2, p_commune=.5))
        at_default = cv.score_thresholds(records, .5, .5)
        self.assertEqual(at_default['E2_oracle']['tn'], 0)
        thresholds, metrics, score = cv.choose_thresholds(records)
        self.assertGreater(metrics['E2_oracle']['tn'], 0)
        self.assertGreater(metrics['E2_oracle']['macro_f1'], at_default['E2_oracle']['macro_f1'])
        self.assertTrue(.6 < thresholds['commune_conditional'] <= .78)

    def test_cv_and_final_with_fake_trainer(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            runtime = root / 'apps/govdoc/backend/ai_runtime.py'
            runtime.parent.mkdir(parents=True)
            runtime.write_text('# GIẢ ĐỊNH', encoding='utf-8')
            rows = synthetic_rows()
            hashes = dict(gold='SYNTHETIC')
            with mock.patch.object(cv, 'load_pool', return_value=(rows, hashes)), \
                 mock.patch.object(cv.importlib.metadata, 'version', return_value='0'):
                trainer = FakeTrainer()
                args = SimpleNamespace(folds=5, epochs=2, seed=3, threads=1, configs=['u2', 'w2'], smoke=False)
                run = cv.command_cv(args, trainer_factory=lambda threads: trainer, root=root)
                selection = json.loads((run / 'selection.json').read_text(encoding='utf-8'))['selected']
                self.assertEqual(selection['epoch'], 1)  # hòa điểm -> ít epoch hơn
                self.assertGreater(selection['metrics']['E2_oracle']['tn'], 0)
                lines = (run / 'oof_predictions.jsonl').read_text(encoding='utf-8').splitlines()
                self.assertEqual(len(lines), len(rows) * 2 * 2)
                self.assertEqual(len(trainer.calls), 10)

                saved = []

                class FinalTrainer:
                    def run(self, train_rows, eval_rows, config, epochs, on_epoch):
                        self_rows = len(train_rows)
                        saved.append((self_rows, epochs, config['name']))

                with self.assertRaises(ValueError):
                    # run smoke bị chặn; ở đây thư mục hợp lệ nhưng FinalTrainer không lưu checkpoint
                    cv.verified_cv_run(root / 'results/elsewhere', root)
                final = cv.command_final(SimpleNamespace(cv_run=run.relative_to(root), threads=1),
                                         trainer_factory=lambda threads: FinalTrainer(), root=root)
                self.assertEqual(saved, [(len(rows), selection['epoch'], selection['config'])])
                manifest = json.loads((final / 'run_manifest.json').read_text(encoding='utf-8'))
                self.assertEqual(manifest['scope'], cv.SCOPE)
                self.assertEqual(manifest['thresholds'], selection['thresholds'])
                self.assertFalse(manifest['holdout_used'])

    def test_final_threshold_amendment_and_checkpoint_validation(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'apps/govdoc/backend'))
        import evaluate_refresh_holdout_v2 as ev

        class FakeSaver:
            def save_pretrained(self, path):
                Path(path).mkdir(parents=True, exist_ok=True)
                (Path(path) / 'weights.bin').write_bytes(b'GIA_DINH')

        class SavingTrainer:
            def run(self, train_rows, eval_rows, config, epochs, on_epoch):
                for epoch in range(1, epochs + 1):
                    on_epoch(epoch, 0.1, [], FakeSaver(), FakeSaver())

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            runtime = root / 'apps/govdoc/backend/ai_runtime.py'
            runtime.parent.mkdir(parents=True)
            runtime.write_text('# GIẢ ĐỊNH', encoding='utf-8')
            rows = synthetic_rows()
            hashes = dict(gold='SYNTHETIC')
            with mock.patch.object(cv, 'load_pool', return_value=(rows, hashes)), \
                 mock.patch.object(ev, 'load_pool', return_value=(rows, hashes)), \
                 mock.patch.object(cv.importlib.metadata, 'version', return_value='0'):
                run = cv.command_cv(SimpleNamespace(folds=5, epochs=1, seed=3, threads=1, configs=['u2'], smoke=False),
                                    trainer_factory=lambda threads: FakeTrainer(), root=root)
                selected = json.loads((run / 'selection.json').read_text(encoding='utf-8'))['selected']
                rel = run.relative_to(root)
                # Thiếu lý do -> từ chối
                with self.assertRaises(ValueError):
                    cv.command_final(SimpleNamespace(cv_run=rel, threads=1, task_threshold=.5, threshold_reason=None),
                                     trainer_factory=lambda threads: SavingTrainer(), root=root)
                reason = 'Ngưỡng CV nằm ở mép lưới; lợi ích OOF trong mức nhiễu (kiểm thử tổng hợp).'
                final = cv.command_final(SimpleNamespace(cv_run=rel, threads=1, task_threshold=.6, threshold_reason=reason),
                                         trainer_factory=lambda threads: SavingTrainer(), root=root)
                manifest = json.loads((final / 'checkpoint/ai_manifest.json').read_text(encoding='utf-8'))
                self.assertEqual(manifest['thresholds'], dict(selected['thresholds'], task=.6))
                self.assertEqual(manifest['cv_selected_thresholds'], selected['thresholds'])
                amendment = manifest['threshold_amendment']
                self.assertEqual(amendment['from_value'], selected['thresholds']['task'])
                self.assertEqual(amendment['oof_units'], len(rows))
                self.assertIn('E1', amendment['oof_metrics_at_amended_thresholds'])
                # Checkpoint có sửa đổi hợp lệ được chấp nhận
                checked, _ = ev.validate_checkpoint(final.relative_to(root) / 'checkpoint', root)
                self.assertEqual(checked['thresholds']['task'], .6)
                self.assertNotEqual(amendment['from_value'], .6)

    def test_tampered_cv_output_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            runtime = root / 'apps/govdoc/backend/ai_runtime.py'
            runtime.parent.mkdir(parents=True)
            runtime.write_text('# GIẢ ĐỊNH', encoding='utf-8')
            with mock.patch.object(cv, 'load_pool', return_value=(synthetic_rows(), {})), \
                 mock.patch.object(cv.importlib.metadata, 'version', return_value='0'):
                run = cv.command_cv(SimpleNamespace(folds=5, epochs=1, seed=3, threads=1, configs=['u2'], smoke=False),
                                    trainer_factory=lambda threads: FakeTrainer(), root=root)
            with (run / 'selection.json').open('a', encoding='utf-8') as stream:
                stream.write(' ')
            with self.assertRaises(ValueError):
                cv.verified_cv_run(run.relative_to(root), root)


if __name__ == '__main__':
    unittest.main()
