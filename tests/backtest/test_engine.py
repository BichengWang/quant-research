from datetime import date, timedelta
from unittest import TestCase

import numpy as np
import pandas as pd

from backtest.data import Panel
from backtest.engine import Execution, run
from backtest.strategies import TD9
from quant_research.engine import exposure_orders, simulate
from quant_research.market import Bar
from quant_research.td9 import Timed, signals_at_open
from tests.optimizer.synthetic import random_walk, sessions


def flat(days, price, *, dividends=None, last=None):
    """Bars at a constant price, optionally ending after index `last`."""
    dividends = dividends or {}
    return [Bar(d, price, price, price, dividends.get(i, 0.0)) for i, d in enumerate(days) if last is None or i <= last]


def decisions(days, plan: dict) -> pd.DataFrame:
    """Weights decided at the session before each trade day in `plan` ({trade day: {symbol: weight}})."""
    return pd.DataFrame({pd.Timestamp(days[days.index(d) - 1]): w for d, w in plan.items()}).T


class SingleSecurityParityTests(TestCase):
    """One symbol through the portfolio engine reproduces `quant_research.engine.simulate`."""

    def assert_same(self, expected, fills, curve, result):
        self.assertEqual([(f.day, f.side, f.shares) for f in fills],
                         [(t.day.date(), "buy" if t.shares > 0 else "sell", abs(t.shares))
                          for t in result.trades.itertuples()])
        np.testing.assert_allclose([f.price for f in fills], result.trades.price, rtol=0, atol=1e-9)
        np.testing.assert_allclose([m.equity for m in curve], result.equity, rtol=1e-12)
        summary = result.summary()
        for key in ("total_return", "benchmark_return", "cagr", "sharpe", "sortino", "alpha", "beta", "max_drawdown"):
            self.assertAlmostEqual(getattr(expected, key), summary[key], places=10, msg=key)
        self.assertEqual(expected.orders, summary["orders"])
        self.assertEqual(expected.final_shares, result.shares.iloc[-1, 0])

    def test_exposure_changes_with_shorts_leverage_borrowing_and_dividends(self):
        days = sessions(400)
        bars = random_walk(days, seed=3)
        execution = Execution(capital=50_000, fee=1.0, slippage=0.01, borrow_apr=0.05)
        plan = {days[10]: 1.0, days[60]: 0.0, days[90]: 0.5, days[150]: -0.5, days[220]: 1.5, days[300]: 1.0}
        fills, curve = [], []
        expected = simulate(bars, exposure_orders(plan, execution), days[5], days[-1], execution,
                            fills=fills, curve=curve)
        weights = decisions(days, {d: {"X": t} for d, t in plan.items()})
        result = run(Panel.from_bars({"X": bars}, days), weights, execution, start=days[5], benchmark="X")
        self.assertEqual(len(fills), 6)
        self.assert_same(expected, fills, curve, result)

    def test_td9_strategy_matches_timed_replay(self):
        days = sessions(1500)
        bars = random_walk(days, seed=11)
        execution = Execution()
        timed = Timed(hold=9, on_buy=1.0, on_sell=-1.0)
        targets = timed.targets(bars, signals_at_open(bars, "weekly"), "weekly")
        fills, curve = [], []
        expected = simulate(bars, exposure_orders(targets, execution), days[0], days[-1], execution,
                            fills=fills, curve=curve)
        panel = Panel.from_bars({"X": bars}, days)
        result = run(panel, TD9(timed=timed).weights(panel), execution, benchmark="X")
        self.assertGreater(len(fills), 4)
        self.assert_same(expected, fills, curve, result)


class PortfolioTests(TestCase):
    def setUp(self):
        self.days = sessions(30, date(2025, 1, 6))

    def test_shared_cash_reserves_fees_and_buys_whole_shares(self):
        panel = Panel.from_bars({"A": flat(self.days, 30.0), "B": flat(self.days, 70.0)}, self.days)
        weights = decisions(self.days, {self.days[1]: {"A": 0.5, "B": 0.5}})
        result = run(panel, weights, Execution(capital=10_000, fee=1.0, slippage=0.0))
        # Each order gets half of equity less both fees: 4,999 dollars.
        self.assertEqual(result.shares.iloc[-1].tolist(), [166, 71])
        self.assertAlmostEqual(result.cash.iloc[-1], 10_000 - 166 * 30 - 71 * 70 - 2)
        self.assertEqual(len(result.trades), 2)

    def test_proportional_costs_and_fractional_shares(self):
        panel = Panel.from_bars({"A": flat(self.days, 50.0)}, self.days)
        weights = decisions(self.days, {self.days[1]: {"A": 1.0}})
        execution = Execution(capital=10_000, fee=0.0, slippage=0.0, fee_bps=10, slippage_bps=20, fractional=True)
        result = run(panel, weights, execution)
        price = 50 * 1.002
        shares = 10_000 / (price * 1.001)
        trade = result.trades.iloc[0]
        self.assertAlmostEqual(trade.price, price)
        self.assertAlmostEqual(trade.shares, shares)
        self.assertAlmostEqual(trade.cost, shares * price * 0.001)
        self.assertAlmostEqual(result.cash.iloc[-1], 0.0, places=6)

    def test_delisted_position_closes_at_last_close_with_slippage(self):
        panel = Panel.from_bars({"A": flat(self.days, 20.0), "B": flat(self.days, 10.0, last=9)}, self.days)
        weights = decisions(self.days, {self.days[1]: {"A": 0.5, "B": 0.5}})
        result = run(panel, weights, Execution(capital=10_000, fee=1.0, slippage=0.05))
        exit_ = result.trades.iloc[-1]
        self.assertEqual((exit_.day, exit_.symbol), (pd.Timestamp(self.days[10]), "B"))
        self.assertAlmostEqual(exit_.price, 9.95)
        self.assertEqual(result.shares["B"].iloc[-1], 0)
        # The day it is closed is still marked on its last close, so equity drops only by costs.
        self.assertAlmostEqual(result.equity.iloc[10], result.equity.iloc[9] + exit_.shares * 0.05 - 1.0)

    def test_missing_bar_keeps_mark_and_skips_trade(self):
        bars = flat(self.days, 10.0)
        del bars[5]
        panel = Panel.from_bars({"A": bars, "B": flat(self.days, 10.0)}, self.days)
        weights = decisions(self.days, {self.days[1]: {"A": 0.5, "B": 0.5}, self.days[5]: {"A": 0.0, "B": 0.0}})
        result = run(panel, weights, Execution(capital=10_000, fee=0.0, slippage=0.0))
        self.assertEqual(result.shares.iloc[5].tolist(), [500, 0])
        self.assertAlmostEqual(result.equity.iloc[5], 10_000)

    def test_dividends_are_paid_to_holders_and_by_shorts(self):
        panel = Panel.from_bars({"L": flat(self.days, 10.0, dividends={4: 0.5}),
                                 "S": flat(self.days, 10.0, dividends={4: 0.25})}, self.days)
        weights = decisions(self.days, {self.days[1]: {"L": 0.5, "S": -0.5}})
        result = run(panel, weights, Execution(capital=10_000, fee=0.0, slippage=0.0))
        self.assertAlmostEqual(result.equity.iloc[4] - result.equity.iloc[3], 500 * 0.5 - 500 * 0.25)

    def test_decision_before_start_trades_on_first_session(self):
        panel = Panel.from_bars({"A": flat(self.days, 10.0)}, self.days)
        weights = decisions(self.days, {self.days[3]: {"A": 1.0}})
        result = run(panel, weights, Execution(fee=0.0, slippage=0.0), start=self.days[10])
        self.assertEqual(result.trades.day.iloc[0], pd.Timestamp(self.days[10]))

    def test_band_skips_small_rebalances(self):
        rising = [Bar(d, 10 + i * 0.01, 10 + i * 0.01, 10 + i * 0.01) for i, d in enumerate(self.days)]
        panel = Panel.from_bars({"A": rising, "B": flat(self.days, 10.0)}, self.days)
        weights = decisions(self.days, {d: {"A": 0.5, "B": 0.5} for d in self.days[1:]})
        execution = Execution(fee=0.0, slippage=0.0)
        self.assertEqual(len(run(panel, weights, execution, band=0.02).trades), 2)
        self.assertGreater(len(run(panel, weights, execution).trades), 2)

    def test_account_that_loses_its_equity_stops(self):
        prices = [10.0] * 5 + [2.0] * 25
        panel = Panel.from_bars({"A": [Bar(d, p, p, p) for d, p in zip(self.days, prices)]}, self.days)
        weights = decisions(self.days, {self.days[1]: {"A": 3.0}})
        result = run(panel, weights, Execution(fee=0.0, slippage=0.0))
        self.assertEqual(result.wiped_out, pd.Timestamp(self.days[5]))
        self.assertEqual(len(result.equity), 6)

    def test_rejects_weights_off_the_calendar_or_outside_the_panel(self):
        panel = Panel.from_bars({"A": flat(self.days, 10.0)}, self.days)
        with self.assertRaises(ValueError):
            run(panel, pd.DataFrame({"A": [1.0]}, index=[pd.Timestamp(self.days[0] - timedelta(days=1))]))
        with self.assertRaises(ValueError):
            run(panel, pd.DataFrame({"Z": [1.0]}, index=[pd.Timestamp(self.days[0])]))
