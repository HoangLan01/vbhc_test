"""Kiểm thử bootstrap_ci bằng số đếm tổng hợp; không đọc dữ liệu thật."""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import bootstrap_ci as bc


class MetricsTest(unittest.TestCase):
    def test_known_values(self):
        m = bc.metrics(np.array([51, 199, 10, 1082]))
        self.assertAlmostEqual(float(m['precision']), 0.204)
        self.assertAlmostEqual(float(m['f1']), 0.3279742765273312)

    def test_macro_f1_all_positive_prediction(self):
        # Dự đoán toàn 1: F1 lớp âm = 0, macro = F1 dương / 2 (như holdout lượt 1).
        m = bc.metrics(np.array([34, 27, 0, 0]))
        self.assertAlmostEqual(float(m['macro_f1']), 0.7157894736842105 / 2)

    def test_zero_denominator(self):
        m = bc.metrics(np.array([0, 0, 0, 5]))
        self.assertEqual(float(m['precision']), 0.0)
        self.assertEqual(float(m['f1']), 0.0)

    def test_binary_counts(self):
        self.assertEqual(bc.binary_counts(1, '1'), (1, 0, 0, 0))
        self.assertEqual(bc.binary_counts(0, '1'), (0, 1, 0, 0))
        self.assertEqual(bc.binary_counts(1, 0), (0, 0, 1, 0))
        self.assertEqual(bc.binary_counts('0', 0), (0, 0, 0, 1))


class BootstrapTest(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(0)
        self.a = rng.integers(0, 6, size=(12, 4)).astype(float)
        self.b = rng.integers(0, 6, size=(12, 4)).astype(float)

    def test_weights_sum_to_n_clusters(self):
        w = bc.cluster_weights(12, 500, 1)
        self.assertTrue((w.sum(1) == 12).all())

    def test_reproducible(self):
        np.testing.assert_array_equal(bc.cluster_weights(7, 50, 3), bc.cluster_weights(7, 50, 3))

    def test_identical_systems_diff_zero(self):
        w = bc.cluster_weights(12, 300, 2)
        out = bc.bootstrap_block(dict(x=self.a, y=self.a.copy()), w, ('f1',))
        d = out['diff_y_minus_x']['f1']
        self.assertEqual((d['point'], d['ci_low'], d['ci_high']), (0.0, 0.0, 0.0))
        self.assertFalse(d['ci_excludes_0'])

    def test_point_inside_ci_and_counts(self):
        w = bc.cluster_weights(12, 2000, 4)
        out = bc.bootstrap_block(dict(x=self.a, y=self.b), w, ('precision', 'recall', 'f1'))
        for s in ('x', 'y'):
            self.assertLessEqual(out[s]['f1']['ci_low'], out[s]['f1']['ci_high'])
        self.assertEqual(out['x']['counts']['tp'], int(self.a[:, 0].sum()))

    def test_check_counts_mismatch_raises(self):
        with self.assertRaises(ValueError):
            bc.check_counts('x', (1, 2, 3, 4), dict(tp=1, fp=2, fn=3, tn=5))
        bc.check_counts('x', (1, 2, 3, 0), dict(tp=1, fp=2, fn=3))


if __name__ == '__main__':
    unittest.main()
