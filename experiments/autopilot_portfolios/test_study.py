"""Offline tests for the series parsing and the statistics the article quotes."""

import unittest

import numpy as np
import pandas as pd

from experiments.autopilot_portfolios import study


class Study(unittest.TestCase):
    def test_levels_keep_sessions_only_and_start_empty(self):
        performance = [{'span': 'YTD', 'cumulativePerformance': []},
                       {'span': 'ALL_TIME', 'cumulativePerformance': [
                           {'date': '2026-01-02T08:00:00.000Z', 'return': 0},
                           {'date': '2026-01-03T08:00:00.000Z', 'return': .5},
                           {'date': '2026-01-05T08:00:00.000Z', 'return': .1}]}]
        level = study.levels(performance, pd.Index(['2025-12-31', '2026-01-02', '2026-01-05']))
        self.assertTrue(np.isnan(level.iloc[0]))
        self.assertEqual(level.iloc[1:].tolist(), [1, 1.1])

    def test_drawdown_counts_a_loss_from_the_first_day(self):
        self.assertAlmostEqual(study.max_drawdown([-.2, .1, .5]), -.2)

    def test_metrics_recover_a_known_beta_and_alpha(self):
        rng = np.random.default_rng(0)
        days = pd.date_range('2025-01-01', periods=300).strftime('%Y-%m-%d')
        spy = rng.normal(0, .01, 300)
        grow = lambda r: pd.Series(np.cumprod(1 + r), index=days)
        market = pd.DataFrame({'SPY': grow(spy), 'QQQ': grow(spy), 'BIL': 1.0}, index=days)
        result = study.metrics(grow(1.5 * spy + .001), market)
        self.assertAlmostEqual(result['beta'], 1.5)
        self.assertAlmostEqual(result['alpha'], .252)

    def test_best_of_many_is_unimpressed_by_noise(self):
        rng = np.random.default_rng(3)
        days = pd.date_range('2025-01-01', periods=200).strftime('%Y-%m-%d')
        noise = pd.DataFrame(np.cumprod(1 + rng.normal(0, .01, (200, 40)), axis=0), index=days)
        market = pd.DataFrame({'SPY': np.cumprod(1 + rng.normal(0, .01, 200)), 'BIL': 1.0}, index=days)
        self.assertGreater(study.best_of_many(noise, market, draws=200)['p'], .05)


if __name__ == '__main__':
    unittest.main()
