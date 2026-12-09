from unittest import TestCase

import numpy as np
import pandas as pd

from backtest.data import Panel
from backtest.strategies import (CrossSectionalMomentum, FixedWeights, InverseVolatility, TrendFilter,
                                 VolatilityTarget, decision_days)
from quant_research.market import Bar
from tests.optimizer.synthetic import random_walk, sessions


def panel_of(prices: dict, days) -> Panel:
    return Panel.from_bars({s: [Bar(d, p, p, p) for d, p in zip(days, ps)] for s, ps in prices.items()}, days)


class ScheduleTests(TestCase):
    def test_month_decisions_fall_on_each_months_last_session(self):
        days = pd.DatetimeIndex(["2026-01-29", "2026-01-30", "2026-02-02", "2026-02-27", "2026-03-02"])
        self.assertEqual(decision_days(days, "month").tolist(), [False, True, False, True, True])


class StrategyTests(TestCase):
    def setUp(self):
        self.days = sessions(300)
        n = len(self.days)
        self.panel = panel_of({"UP": 100 * 1.002 ** np.arange(n), "DOWN": 100 * 0.999 ** np.arange(n),
                               "FLAT": np.full(n, 100.0)}, self.days)

    def test_cross_sectional_momentum_holds_winners_with_positive_returns(self):
        weights = CrossSectionalMomentum(lookback=60, skip=5, top=2, every="day").weights(self.panel)
        last = weights.iloc[-1]
        self.assertEqual(last.to_dict(), {"UP": 0.5, "DOWN": 0.0, "FLAT": 0.0})
        self.assertTrue((weights.iloc[:60] == 0).all().all())

    def test_trend_filter_holds_symbols_above_their_average(self):
        last = TrendFilter(lookback=50, every="day").weights(self.panel).iloc[-1]
        self.assertEqual(last.to_dict(), {"UP": 1 / 3, "DOWN": 0.0, "FLAT": 0.0})

    def test_inverse_volatility_favors_the_calmer_symbol(self):
        days = sessions(200)
        calm = [b.adjusted_close for b in random_walk(days, 1)]
        wild = np.cumprod(1 + np.random.default_rng(2).normal(0, 0.04, len(days))) * 50
        weights = InverseVolatility(window=60).weights(panel_of({"CALM": calm, "WILD": wild}, days)).dropna()
        last = weights.iloc[-1]
        self.assertAlmostEqual(last.sum(), 1.0)
        self.assertGreater(last["CALM"], last["WILD"])

    def test_volatility_target_scales_the_forecast_to_the_target(self):
        days = sessions(200)
        prices = {s: [b.adjusted_close for b in random_walk(days, seed)] for s, seed in (("A", 1), ("B", 2))}
        panel = panel_of(prices, days)
        scaled = VolatilityTarget(FixedWeights(every="day"), target=0.05, window=60, max_leverage=5).weights(panel)
        w = scaled.iloc[-1].to_numpy()
        sigma = np.cov(panel.returns().iloc[-60:].to_numpy(), rowvar=False, ddof=1)
        self.assertAlmostEqual(np.sqrt(252 * w @ sigma @ w), 0.05)
        self.assertTrue((scaled.iloc[:59] == 0).all().all())
