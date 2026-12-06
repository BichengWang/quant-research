"""Deterministic tests for the event de-clustering and block-bootstrap helpers."""

import unittest

import numpy as np

from experiments.macro_regime import factors


class DeclusterTest(unittest.TestCase):
    def test_new_event_requires_trigger_off_for_gap_weeks(self):
        # on weeks 0-2 -> event at 0 only; off 13 weeks (3-15); on again at 16 -> event.
        trigger = np.zeros(30, dtype=bool)
        trigger[[0, 1, 2, 16]] = True
        self.assertEqual(factors.decluster(trigger, gap=13), [0, 16])

    def test_short_on_pulse_after_short_gap_is_ignored(self):
        trigger = np.zeros(30, dtype=bool)
        trigger[[0, 5, 12, 26]] = True
        # 5 is only 5 weeks after 0; 12 is 7 weeks after 5; 26 is 14 weeks after 12.
        self.assertEqual(factors.decluster(trigger, gap=13), [0, 26])

    def test_nan_trigger_is_off_and_gap_boundary_is_inclusive(self):
        trigger = np.full(30, np.nan)
        trigger[14] = 1.0
        # First trigger at 14, so a new event needs index >= 14 + 13.
        trigger[27] = 1.0
        self.assertEqual(factors.decluster(trigger, gap=13), [14, 27])
        self.assertEqual(factors.decluster(trigger, gap=14), [14])


class BlockBootstrapTest(unittest.TestCase):
    def test_indices_are_contiguous_blocks_within_range(self):
        idx = factors.block_bootstrap_indices(11, block=3, n_boot=50, seed=7)
        self.assertEqual(idx.shape, (50, 11))
        self.assertTrue(((idx >= 0) & (idx < 11)).all())
        # Each 3-wide block (except the truncated tail) advances by one modulo n.
        for start in (0, 3, 6):
            steps = (idx[:, start + 1] - idx[:, start]) % 11
            self.assertTrue(np.all(steps == 1))

    def test_ci_is_reproducible_and_brackets_the_mean(self):
        values = np.array([0.0, 1.0, 2.0, 3.0, 4.0, 5.0])
        first = factors.block_bootstrap_ci(values, block=2, n_boot=200, seed=11)
        second = factors.block_bootstrap_ci(values, block=2, n_boot=200, seed=11)
        self.assertEqual(first, second)
        lo, hi = first
        self.assertLessEqual(lo, values.mean())
        self.assertGreaterEqual(hi, values.mean())
        self.assertLess(hi - lo, values.max() - values.min())

    def test_constant_series_has_a_degenerate_interval(self):
        lo, hi = factors.block_bootstrap_ci(np.full(20, 0.25), block=4, n_boot=100, seed=3)
        self.assertAlmostEqual(lo, 0.25)
        self.assertAlmostEqual(hi, 0.25)

    def test_too_few_values_return_nan(self):
        lo, hi = factors.block_bootstrap_ci([1.0, 2.0], block=2, n_boot=50, seed=1)
        self.assertTrue(np.isnan(lo) and np.isnan(hi))


if __name__ == "__main__":
    unittest.main()
