from datetime import date, timedelta
from unittest import TestCase

from quant_research.engine import Execution, backtest, exposure_orders, simulate
from quant_research.market import Bar
from quant_research.td9 import Sizing, Timed, signals_at_open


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
        # Daily returns 0, +10%, -2/11: only the loss counts toward downside deviation.
        returns = (0, 0.1, -2 / 11)
        downside = (sum(min(r, 0) ** 2 for r in returns) / 3) ** 0.5
        self.assertAlmostEqual(result.sortino, 252 ** 0.5 * sum(returns) / 3 / downside)


class TimedExitTests(TestCase):
    def test_exposure_lasts_exactly_hold_bars_and_a_new_setup_restarts_it(self):
        days = [date(2025, 1, 1) + timedelta(days=i) for i in range(30)]
        bars = [Bar(day, 10, 10, 10) for day in days]
        both = Timed(hold=5, on_buy=1, on_sell=-1)
        self.assertEqual(both.targets(bars, {days[3]: "buy", days[20]: "sell"}, "daily"),
                         {days[3]: 1, days[8]: 0, days[20]: -1, days[25]: 0})
        self.assertEqual(both.targets(bars, {days[3]: "buy", days[6]: "buy"}, "daily"),
                         {days[3]: 1, days[11]: 0})
        long_only = Timed(hold=5)
        self.assertEqual(long_only.targets(bars, {days[3]: "sell"}, "daily"), {})
        step_aside = Timed(hold=5, base=1, on_buy=None, on_sell=0)
        self.assertEqual(step_aside.targets(bars, {days[10]: "sell"}, "daily"),
                         {days[0]: 1, days[10]: 0, days[15]: 1})
        separate = Timed(hold=5, on_buy=1, on_sell=-1, hold_sell=2)
        self.assertEqual(separate.targets(bars, {days[3]: "buy", days[20]: "sell"}, "daily"),
                         {days[3]: 1, days[8]: 0, days[20]: -1, days[22]: 0})

    def test_rebalance_resizes_the_exposure_in_force_on_schedule(self):
        monday = date(2025, 1, 6)
        week = [monday + timedelta(weeks=w) for w in range(5)]
        bars = [Bar(day + timedelta(days=d), 10 * 2 ** w, 10 * 2 ** w, 10 * 2 ** w)
                for w, day in enumerate(week) for d in (0, 4)]
        held = Timed(hold=1, base=0.5, on_buy=None, rebalance=2)
        targets = held.targets(bars, {}, "weekly")
        self.assertEqual(targets, {week[0]: 0.5, week[2]: 0.5, week[4]: 0.5})
        execution = Execution(capital=1000, fee=0, slippage=0)
        fills = []
        simulate(bars, exposure_orders(targets, execution), bars[0].day, bars[-1].day, execution, fills=fills)
        # 50 shares at 10; the stock quadruples by week 2, so the 0.5 target sells 19 of them.
        self.assertEqual([(f.day, f.side, f.shares) for f in fills][:2], [(week[0], "buy", 50), (week[2], "sell", 19)])
        # A trade's exposure is what gets re-sized while it is open; flat weeks are left alone.
        trade = Timed(hold=3, on_buy=1.0, rebalance=1)
        self.assertEqual(trade.targets(bars, {week[1]: "buy"}, "weekly"),
                         {week[1]: 1.0, week[2]: 1.0, week[3]: 1.0, week[4]: 0.0})

    def test_weekly_hold_counts_weeks_and_exits_at_the_first_session_after_a_holiday(self):
        monday = date(2025, 1, 6)
        bars = [Bar(monday + timedelta(weeks=w, days=d), 10, 10, 10) for w in range(6) for d in (0, 4)]
        holiday = monday + timedelta(weeks=3)
        bars = [bar for bar in bars if bar.day != holiday]
        targets = Timed(hold=2).targets(bars, {monday + timedelta(weeks=1): "buy"}, "weekly")
        self.assertEqual(targets, {monday + timedelta(weeks=1): 1, holiday + timedelta(days=4): 0})

    def test_short_profits_from_a_fall_and_pays_the_dividend(self):
        days = [date(2025, 1, 2) + timedelta(days=i) for i in range(3)]
        bars = [Bar(days[0], 10, 10, 10), Bar(days[1], 8, 8, 8, 0.5), Bar(days[2], 6, 6, 6)]
        execution = Execution(capital=1000, fee=1, slippage=0)
        fills = []
        result = simulate(bars, exposure_orders({days[0]: -1, days[2]: 0}, execution), days[0], days[2],
                          execution, fills=fills)
        self.assertEqual([(f.side, f.shares, f.price) for f in fills], [("sell", 99, 10), ("buy", 99, 6)])
        # 1000 + 99 * 10 - 1 fee, minus the 0.5 dividend on 99 shares, minus 99 * 6 + 1 to cover.
        self.assertAlmostEqual(result.final_equity, 1344.5)
        self.assertEqual(result.final_shares, 0)

    def test_short_that_loses_the_account_is_an_error_and_ends_the_curve_at_minus_100(self):
        days = [date(2025, 1, 2), date(2025, 1, 3)]
        bars = [Bar(days[0], 10, 10, 10), Bar(days[1], 21, 21, 21)]
        execution = Execution(capital=1000, fee=1, slippage=0)
        curve = []
        with self.assertRaisesRegex(ValueError, "lost the account"):
            simulate(bars, exposure_orders({days[0]: -1}, execution), days[0], days[1], execution, curve=curve)
        # Day one: 1000 + 99 * 10 - 1 cash, short 99 at a close of 10.
        self.assertEqual([(m.day, m.equity, m.position) for m in curve], [(days[0], 999, -990), (days[1], 0.0, -2079)])
        self.assertAlmostEqual(curve[0].ret, -0.001)
        self.assertEqual((curve[1].ret, curve[1].benchmark), (-1.0, 1.1))

    def test_borrowed_cash_accrues_interest_per_calendar_day(self):
        days = [date(2025, 1, 2), date(2025, 1, 3), date(2025, 1, 5)]
        bars = [Bar(day, 10, 10, 10) for day in days]
        execution = Execution(capital=1000, fee=0, slippage=0, borrow_apr=0.365)
        result = simulate(bars, exposure_orders({days[0]: 2, days[2]: 0}, execution), days[0], days[2], execution)
        # 200 shares on a 1000 loan; 0.1% per day for one day, then on 1001 for two days.
        self.assertAlmostEqual(result.final_equity, 1000 - 1 - 1001 * 0.002)
        self.assertEqual(result.final_shares, 0)
