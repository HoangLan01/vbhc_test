"""Kiểm thử nạp TRAIN approved và giữ nguyên DEV bằng fixture tổng hợp."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from test_freeze_refresh_train import make_fixture
import freeze_refresh_train as freeze
import train_task_phobert as trainer


class RefreshLoaderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.batch, _ = make_fixture(self.root)
        self.approved, _ = freeze.freeze(self.batch, 'SYNTHETIC_R', 'Explicit synthetic approval.', self.root, 1, 1)
        # Loader hiện hành có đường dẫn cố định cho gold v2; dùng cùng nội dung fixture đã khóa.
        source = self.root / 'data/annotations/gold_v2.csv'
        target = self.root / 'data/annotations/gold_batch_01_units_approved_v2.csv'
        target.write_bytes(source.read_bytes())
        target.with_suffix('.manifest.json').write_bytes(source.with_suffix('.manifest.json').read_bytes())
        # Tạo thêm DEV hợp lệ và cập nhật các khóa synthetic; không đọc corpus thật.
        self.gold_path = target
        self.split_path = self.root / 'data/splits/batch_01_unit_split.csv'
        self.freeze_check = patch('freeze_refresh_train.check', return_value={'current_sources_changed': 0})
        self.freeze_check.start()
        rows = trainer.read_csv(target)
        dev = dict(rows[1], document_id='dev', annotation_unit_id='u_dev', unit_text='DEV SYNTHETIC ONLY')
        rows.append(dev)
        self.write(target, rows)
        split = trainer.read_csv(self.split_path)
        split.append(dict(split[1], document_id='dev', family_id='dev', split_group_id='dev', split='dev'))
        self.write(self.split_path, split)
        self.lock()

    def tearDown(self):
        self.freeze_check.stop()
        self.temp.cleanup()

    def write(self, path, rows):
        freeze.io.write_csv_atomic(path, list(rows[0]), rows)

    def lock(self):
        gold_hash, split_hash = trainer.sha256(self.gold_path), trainer.sha256(self.split_path)
        self.gold_path.with_suffix('.manifest.json').write_text(json.dumps(dict(approved_sha256=gold_hash, split_sha256=split_hash)))
        self.split_path.with_suffix('.manifest.json').write_text(json.dumps(dict(split_sha256=split_hash)))
        manifest_path = self.approved / 'approval_manifest.json'
        manifest = freeze.read_json(manifest_path)
        manifest['source_hashes'][str(self.gold_path.relative_to(self.root))] = gold_hash
        manifest['source_hashes'][str(self.split_path.relative_to(self.root))] = split_hash
        manifest_path.write_text(json.dumps(manifest))

    def test_loads_expanded_train_and_keeps_legacy_dev_exactly(self):
        legacy, _ = trainer.load_train_dev(self.root)
        expanded, hashes = trainer.load_train_dev(self.root, self.approved)
        self.assertEqual(len(legacy['train']), 1)
        self.assertEqual(len(expanded['train']), 2)
        self.assertEqual(expanded['dev'], legacy['dev'])
        self.assertIn('approved_train_manifest', hashes)
        self.assertNotIn('u_test', {r['annotation_unit_id'] for rows in expanded.values() for r in rows})

    def test_rejects_unapproved_or_wrong_partition_or_changed_old_label(self):
        path = self.approved / 'train_combined_units_approved.csv'
        rows = trainer.read_csv(path)
        for bad in [dict(rows[1], label_status='draft'), dict(rows[1], document_id='heldout'),
                    dict(rows[1], document_id='test'), dict(rows[1], document_id='dev')]:
            self.write(path, [rows[0], bad])
            with self.assertRaises(ValueError):
                trainer.load_train_dev(self.root, self.approved)
        self.write(path, [dict(rows[0], task_present='1'), rows[1]])
        with self.assertRaises(ValueError):
            trainer.load_train_dev(self.root, self.approved)

    def test_rejects_changed_sources_or_unapproved_manifest(self):
        with patch('freeze_refresh_train.check', return_value={'current_sources_changed': 1}):
            with self.assertRaises(ValueError):
                trainer.load_train_dev(self.root, self.approved)
        path = self.approved / 'approval_manifest.json'
        manifest = freeze.read_json(path)
        manifest['training_permitted'] = False
        path.write_text(json.dumps(manifest))
        with self.assertRaises(ValueError):
            trainer.load_train_dev(self.root, self.approved)


if __name__ == '__main__':
    unittest.main()
