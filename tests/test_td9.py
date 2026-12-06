from datetime import date, timedelta
from unittest import TestCase

from quant_research.engine import Execution, backtest
from quant_research.market import Bar
from quant_research.td9 import Sizing, signals_at_open


class TD9Tests(TestCase):
    def test_weekly_setup_waits_for_next_session_after_holiday(self):
        first = date(2025, 1, 6)
        bars = []
        for week in range(13):
            monday = first + timedelta(weeks=week)
            friday = monday + timedelta(days=4)
            close = 100 - week
            bars += [Bar(monday, 100, 100, 100), Bar(friday, close, close, close)]
        self.assertEqual(signals_at_open(bars, "weekly"), {})
        next_open = first + timedelta(weeks=13, days=1)
        bars.append(Bar(next_open, 80, 88, 88))
        self.assertEqual(signals_at_open(bars, "weekly"), {next_open: "buy"})

    def test_daily_setup_does_not_repeat_and_equality_breaks_streak(self):
        start = date(2025, 1, 1)
        prices = list(range(30, 14, -1))

        def bars():
            return [Bar(start + timedelta(days=i), p, p, p) for i, p in enumerate(prices)]

        self.assertEqual(signals_at_open(bars(), "daily"), {start + timedelta(days=13): "buy"})
        prices[12] = prices[8]
        self.assertEqual(signals_at_open(bars(), "daily"), {})

    def test_setup_lag_and_count_are_parameters(self):
        start = date(2025, 1, 1)
        bars = [Bar(start + timedelta(days=i), p, p, p) for i, p in enumerate(range(30, 14, -1))]
        # Lag 2: the first comparison is bar 2, so three lower closes complete on bar 4.
        self.assertEqual(signals_at_open(bars, "daily", lag=2, count=3), {start + timedelta(days=5): "buy"})
        self.assertEqual(signals_at_open(bars, "daily", lag=4, count=13), {})

    def test_partial_exit_credits_dividend_to_the_overnight_position(self):
        first, second = date(2025, 1, 2), date(2025, 1, 3)
        bars = [Bar(first, 10, 10, 10), Bar(second, 11, 11, 11, 0.5)]
        fills = []
        result = backtest(bars, {first: "buy", second: "sell"}, first, second,
                          Sizing(0.5, 0.25), Execution(capital=1000), fills=fills)
        self.assertEqual([(f.side, f.shares, f.price) for f in fills],
                         [("buy", 49, 10.01), ("sell", 12, 10.99)])
        self.assertEqual(result.final_shares, 37)
        self.assertAlmostEqual(result.final_equity, 1070.89)

    def test_identical_to_buy_and_hold_has_unit_beta_and_zero_alpha(self):
        start = date(2025, 1, 2)
        bars = [Bar(start + timedelta(days=i), p, p, p) for i, p in enumerate((10, 11, 9))]
        result = backtest(bars, {start: "buy"}, start, bars[-1].day, Sizing(), Execution(100, 0, 0))
        self.assertAlmostEqual(result.beta, 1)
        self.assertAlmostEqual(result.alpha, 0)
        self.assertAlmostEqual(result.max_drawdown, 2 / 11)
