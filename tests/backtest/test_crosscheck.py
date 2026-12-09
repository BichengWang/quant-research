from unittest import TestCase

import numpy as np
from skfolio.optimization import HierarchicalRiskParity, MeanRisk

from backtest.crosscheck import compare, vectorbt_replay
from backtest.data import Panel
from backtest.engine import Execution, run
from backtest.strategies import CrossSectionalMomentum, Optimized
from backtest.sweep import grid, sweep
from backtest.validation import lookahead
from quant_research.market import Bar
from tests.optimizer.synthetic import sessions


def walks(days, symbols, seed, *, dividends=False):
    """Random walks with overnight gaps; quarterly dividends only when asked."""
    rng = np.random.default_rng(seed)
    out = {}
    for k, symbol in enumerate(symbols):
        price, bars = 40.0 + 10 * k, []
        for i, day in enumerate(days):
            opening = price * (1 + rng.normal(0, 0.005))
            price = opening * (1 + rng.normal(0.0003, 0.01 * (k + 1)))
            bars.append(Bar(day, opening, price, price, 0.2 if dividends and i % 63 == 30 else 0.0))
        out[symbol] = bars
    return out


class VectorbtTests(TestCase):
    @classmethod
    def setUpClass(cls):
        days = sessions(800)
        cls.panel = Panel.from_bars(walks(days, ["A", "B", "C", "D"], 7), days)
        cls.weights = CrossSectionalMomentum(lookback=60, skip=5, top=2, absolute=False).weights(cls.panel)

    def test_matches_vectorbt_with_fractional_shares_and_no_costs(self):
        execution = Execution(fee=0.0, slippage=0.0, fractional=True)
        result = run(self.panel, self.weights, execution, start=self.panel.days[100])
        check = compare(result, vectorbt_replay(self.panel, self.weights, execution, start=self.panel.days[100]))
        self.assertLess(check["max_relative_gap"], 1e-9)
        self.assertEqual(check["orders"], check["vectorbt_orders"])

    def test_costs_and_whole_shares_stay_close_to_vectorbt(self):
        execution = Execution(fee=1.0, slippage=0.01, fee_bps=5)
        result = run(self.panel, self.weights, execution)
        check = compare(result, vectorbt_replay(self.panel, self.weights, execution))
        self.assertLess(check["max_relative_gap"], 2e-3)


class SweepTests(TestCase):
    def test_parallel_sweep_matches_single_replays(self):
        days = sessions(400)
        panel = Panel.from_bars(walks(days, ["A", "B", "C"], 3, dividends=True), days)
        strategies = grid(CrossSectionalMomentum, lookback=[40, 80], top=[1, 2], skip=[0])
        self.assertEqual(len(strategies), 4)
        returns, summary = sweep(panel, strategies, start=days[50], benchmark="A", workers=2)
        self.assertEqual(returns.shape, (350, 4))
        name, strategy = next(iter(strategies.items()))
        single = run(panel, strategy.weights(panel), start=days[50], benchmark="A")
        np.testing.assert_allclose(returns[name], single.returns)
        self.assertAlmostEqual(summary.loc[name, "sharpe"], single.summary()["sharpe"])


class OptimizedTests(TestCase):
    @classmethod
    def setUpClass(cls):
        days = sessions(600)
        cls.panel = Panel.from_bars(walks(days, ["A", "B", "C"], 5), days)

    def test_refits_skfolio_on_the_trailing_window(self):
        weights = Optimized(MeanRisk(), window=120).weights(self.panel)
        day = weights.dropna().index[-1]
        i = self.panel.days.get_loc(day)
        expected = MeanRisk().fit(self.panel.returns().iloc[i - 119:i + 1]).weights_
        np.testing.assert_allclose(weights.loc[day], expected)
        self.assertAlmostEqual(weights.loc[day].sum(), 1.0)
        self.assertGreater(weights.loc[day, "A"], weights.loc[day, "C"])

    def test_holds_cash_until_the_window_fills_and_only_uses_past_data(self):
        early = Optimized(MeanRisk(), window=120).weights(self.panel)
        self.assertTrue((early.loc[:self.panel.days[118]].dropna() == 0).all().all())
        self.assertTrue(lookahead(Optimized(HierarchicalRiskParity(), window=120), self.panel, cutoffs=4).empty)
