"""Kiểm thử E5 lượt 2 bằng dữ liệu tổng hợp; không nạp PhoBERT, không đọc tài liệu thật."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import e5_pipeline_v2 as v2

PREVIOUS = dict(documents='d.csv', detector='models/old', extractor='ex', embedding='emb', routing_method='hybrid',
                routing_as_of='2026-12-15', similarity_threshold=.35, similarity_margin=.05, hybrid_alpha=.75,
                threads=4, scope='OLD')


def new_config(**changes):
    cfg = dict(PREVIOUS, detector='results/new/checkpoint', scope='NEW', detector_manifest_sha256='abc',
               previous_lock=v2.PREVIOUS_LOCK, previous_run=v2.PREVIOUS_RUN)
    cfg.update(changes)
    return cfg


class FakeDetector:
    """Trả nhãn theo văn bản tổng hợp: chỉ 'XA' là nhiệm vụ cấp xã."""

    def __init__(self):
        self.calls = 0

    def predict(self, texts):
        self.calls += 1
        return [dict(pred_task_present=str(int(t != 'KHONG')), pred_commune_relevance=str(int(t == 'XA')))
                for t in texts]


def piece(i, text):
    return dict(document_id='DOC', segment_id=f'S{i}', source_location=f'page:1/block:{i}', start=0, end=len(text), text=text)


class CompareConfigTest(unittest.TestCase):
    def test_only_detector_change_accepted(self):
        v2.compare_with_previous(new_config(), PREVIOUS)

    def test_other_component_change_rejected(self):
        for key, value in [('extractor', 'ex2'), ('similarity_threshold', .4), ('routing_as_of', '2026-12-23'),
                           ('documents', 'other.csv'), ('threads', 8)]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                v2.compare_with_previous(new_config(**{key: value}), PREVIOUS)

    def test_same_detector_or_missing_hash_rejected(self):
        with self.assertRaises(ValueError):
            v2.compare_with_previous(new_config(detector='models/old'), PREVIOUS)
        with self.assertRaises(ValueError):
            v2.compare_with_previous(new_config(detector_manifest_sha256=''), PREVIOUS)

    def test_missing_or_unknown_key_rejected(self):
        cfg = new_config(); del cfg['embedding']
        with self.assertRaises(ValueError):
            v2.compare_with_previous(cfg, PREVIOUS)
        with self.assertRaises(ValueError):
            v2.compare_with_previous(new_config(task_threshold=.1), PREVIOUS)


class AcceptedPiecesTest(unittest.TestCase):
    def test_keeps_only_commune_tasks_and_logs_every_piece(self):
        pieces = [piece(i, t) for i, t in enumerate(['XA', 'KHONG', 'NGOAI', 'XA'] * 20)]
        events = []; detector = FakeDetector()
        accepted = v2.accepted_pieces(pieces, detector, events.append, batch=32)
        self.assertEqual(len(accepted), 40)
        self.assertTrue(all(p['text'] == 'XA' for p in accepted))
        self.assertEqual(len(events), 80)
        self.assertEqual(detector.calls, 3)

    def test_short_detector_output_rejected(self):
        class Short(FakeDetector):
            def predict(self, texts):
                return super().predict(texts)[:-1]
        with self.assertRaises(ValueError):
            v2.accepted_pieces([piece(0, 'XA'), piece(1, 'XA')], Short())


class GuardTest(unittest.TestCase):
    def test_lock_and_run_refuse_wrong_or_existing_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); (root / 'evidence' / 'x').mkdir(parents=True); (root / 'results').mkdir()
            config = root / 'c.json'; config.write_text(json.dumps(new_config()), encoding='utf-8')
            with self.assertRaises(ValueError):
                v2.lock(config, root / 'evidence' / 'x', root)       # đã tồn tại
            with self.assertRaises(ValueError):
                v2.lock(config, root / 'results' / 'y', root)        # ngoài evidence
            lock = root / 'l.json'; lock.write_text(json.dumps(dict(scope='OTHER')), encoding='utf-8')
            with self.assertRaises(ValueError):
                v2.run(lock, root / 'evidence' / 'z', root)          # ngoài results
            with self.assertRaises(ValueError):
                v2.run(lock, root / 'results' / 'z', root)           # sai scope
            self.assertFalse((root / 'results' / 'z').exists())


if __name__ == '__main__':
    unittest.main()
