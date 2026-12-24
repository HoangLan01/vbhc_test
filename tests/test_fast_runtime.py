"""Kiểm FastResearchAI bằng mô hình giả; không nạp PhoBERT, không đọc dữ liệu thật."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'apps/govdoc/backend'))
sys.path.insert(0, str(ROOT / 'tests'))
import ai_runtime
import fast_runtime as fast
import research_runtime as research
import test_research_app as adapter

TEXT = adapter.TEXT


class Counter:
    """Tạo lớp giả đếm số lần khởi tạo (thay cho detector/bộ trích/encoder thật)."""

    def __init__(self, make, fail=None):
        self.calls, self.make, self.fail = 0, make, fail

    def __call__(self, *args, **kwargs):
        self.calls += 1
        if self.fail:
            raise self.fail
        return self.make()


def config(**extra):
    return dict(dict(detection='phobert', checkpoint='ckpt', extractor='fixture', routing='hybrid',
                     unit_catalog='units.json', department_codes={'U1': 'U1'}, embedding_path='emb'), **extra)


class FastRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.det = Counter(adapter.Detector)
        self.ext = Counter(adapter.Extractor)
        self.enc = Counter(object)
        self.patches = [patch.object(fast, 'PhoBERTDetector', self.det), patch.object(fast, 'StructuredExtractor', self.ext),
                        patch.object(fast, 'EmbeddingEncoder', self.enc),
                        patch('ai_runtime.segment_words', side_effect=lambda t: t)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def test_models_are_loaded_once_and_kept(self):
        ai = fast.FastResearchAI(self.root, config())
        detector, extractor, encoder = ai.get_detector(), ai.get_extractor(), ai.get_encoder()
        # ResearchAI gỡ detector khi nạp bộ trích; bản nhanh phải giữ cả ba.
        self.assertIs(ai.get_detector(), detector)
        self.assertIs(ai.get_extractor(), extractor)
        self.assertIs(ai.get_encoder(), encoder)
        self.assertEqual((self.det.calls, self.ext.calls, self.enc.calls), (1, 1, 1))
        self.assertEqual(set(ai.status()['load_seconds']), {'detector', 'extractor', 'encoder'})

    def test_repeated_analysis_reuses_models_and_matches_research_ai(self):
        ai = fast.FastResearchAI(self.root, config())
        first = ai.analyze([dict(location='page:1/block:1', text=TEXT)])
        second = ai.analyze([dict(location='page:1/block:1', text=TEXT)])
        self.assertEqual((self.det.calls, self.ext.calls), (1, 1))
        self.assertEqual(first['tasks'], second['tasks'])
        reference = adapter.runtime(self.root)
        with patch.object(reference, 'get_extractor', return_value=adapter.Extractor()):
            expected = reference.analyze([dict(location='page:1/block:1', text=TEXT)])
        self.assertEqual(first['tasks'], expected['tasks'])
        self.assertEqual(first['metadata']['prediction_units'], expected['metadata']['prediction_units'])

    def test_routing_does_not_unload_detector_or_extractor(self):
        ai = fast.FastResearchAI(self.root, config())
        ai.get_detector(), ai.get_extractor()
        seen = {}

        def fake_route_many(self, tasks, departments, as_of):
            seen.update(detector=self.detector, extractor=self.extractor, encoder=self.encoder)
            return []
        with patch.object(research.ResearchAI, '_route_many', fake_route_many):
            ai.route_many([dict(content=TEXT)], [], '2026-12-15')
        self.assertIsNotNone(seen['detector'])
        self.assertIsNotNone(seen['extractor'])
        self.assertIsNotNone(seen['encoder'])
        self.assertEqual(self.enc.calls, 1)

    def test_preload_loads_all_models(self):
        ai = fast.FastResearchAI(self.root, config())
        self.assertEqual(ai.preload(), 'ready')
        status = ai.status()
        self.assertEqual(status['models_loaded'], dict(detector=True, extractor=True, encoder=True))
        self.assertTrue(status['keep_models_loaded'])

    def test_preload_error_is_reported_and_retried_later(self):
        self.det.fail = OSError('thiếu tệp')
        ai = fast.FastResearchAI(self.root, config())
        self.assertEqual(ai.preload(), 'error')
        self.assertIn('AIUnavailable', ai.status()['preload_error'])
        with self.assertRaises(ai_runtime.AIUnavailable):
            ai.get_detector()
        self.det.fail = None
        self.assertIsNotNone(ai.get_detector())
        self.assertEqual(self.det.calls, 3)

    def test_factory_follows_config_flags(self):
        self.assertNotIsInstance(fast.create_research_ai(self.root, config()), fast.FastResearchAI)
        idle = fast.create_research_ai(self.root, config(keep_models_loaded=True))
        self.assertIsInstance(idle, fast.FastResearchAI)
        self.assertEqual(idle.preload_state, 'idle')
        with patch.object(fast.FastResearchAI, 'start_preload') as start:
            fast.create_research_ai(self.root, config(keep_models_loaded=True, preload_models=True))
            start.assert_called_once()

    def test_locked_runtime_files_are_untouched_by_design(self):
        # fast_runtime chỉ kế thừa; không định nghĩa lại suy luận của detector hay bộ trích.
        source = (ROOT / 'apps/govdoc/backend/fast_runtime.py').read_text(encoding='utf-8')
        for name in ('def predict(', 'def _analyze(', 'def decode('):
            self.assertNotIn(name, source)


if __name__ == '__main__':
    unittest.main()
