import csv
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import numpy as np

from optimizer import timed
from optimizer.td9 import Split, Universe
from optimizer.test_fast import random_walk, sessions
from quant_research.batch import setup_signals
from quant_research.engine import Execution, Mark, exposure_orders, simulate
from quant_research.market import Bar, save_csv
from quant_research.snapshot import Calendar, freeze
from quant_research.td9 import Timed


def snapshot(root: Path, markets: dict, days: list) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "calendar.csv").write_text("day\n" + "\n".join(map(str, days)))
    (root / "roster.csv").write_text("security_id,symbol\n" + "".join(f"{i},{s}\n" for i, s in enumerate(markets)))
    for symbol, bars in markets.items():
        save_csv(root / f"{symbol}.csv", bars)
    return freeze(roster=root / "roster.csv", as_of=days[-1], universe_source="test", price_source="test",
                  data_dir=root, calendar_path=root / "calendar.csv", snapshot_dir=root / "snapshots", end=days[-1])


class Parameters(TestCase):
    def test_a_disabled_leg_ignores_its_hold_and_size(self):
        base = timed.Params(b_buy=0, b_sell=1, h_sell=4, x_sell=-0.5, x_base=0.6)
        for other in (replace(base, h_buy=3, x_buy=2.5), replace(base, h_buy=20, x_buy=0.0)):
            self.assertEqual(other.timed(), base.timed())
            self.assertEqual(other.active(), base.active())
        self.assertNotIn("h_buy", base.active())

    def test_named_strategies_are_points_of_the_space(self):
        self.assertEqual(timed.BASELINES["long 1x (daily)"].timed(), Timed(9, 0.0, 1.0, None, 9))
        self.assertEqual(timed.BASELINES["short 1x (weekly)"].timed(), Timed(9, 0.0, None, -1.0, 9))
        self.assertEqual(timed.BASELINES["step aside (daily)"].timed(), Timed(9, 1.0, None, 0.0, 9))

    def test_a_window_opens_at_the_exposure_in_force(self):
        days = [date(2025, 1, 1) + timedelta(days=i) for i in range(6)]
        self.assertEqual(timed.carry_in({days[0]: 1.0, days[2]: 2.0, days[4]: 0.0}, days[3]),
                         {days[3]: 2.0, days[4]: 0.0})
        self.assertEqual(timed.carry_in({days[4]: -1.0}, days[1]), {days[1]: 0.0, days[4]: -1.0})


class Controls(TestCase):
    def test_resized_control_resets_the_position_on_schedule(self):
        monday = date(2025, 1, 6)
        bars = [Bar(monday + timedelta(weeks=w, days=d), 10 * 2 ** w, 10 * 2 ** w, 10 * 2 ** w)
                for w in range(5) for d in (0, 4)]
        control = timed.Resized(0.5, 2)
        targets = control.targets(bars, {}, "weekly")
        self.assertEqual(targets, {monday: 0.5, monday + timedelta(weeks=2): 0.5, monday + timedelta(weeks=4): 0.5})
        ex = Execution(capital=1000, fee=0, slippage=0)
        fills = []
        simulate(bars, exposure_orders(targets, ex), bars[0].day, bars[-1].day, ex, fills=fills)
        # 50 shares at 10; the stock quadruples, so the 0.5 target sells half the shares.
        self.assertEqual([(f.day, f.side, f.shares) for f in fills][:2],
                         [(monday, "buy", 50), (monday + timedelta(weeks=2), "sell", 19)])


class Portfolio(TestCase):
    def test_accounts_are_weighted_by_their_equity_and_never_rebalanced(self):
        days = [date(2025, 1, 2) + timedelta(days=i) for i in range(3)]
        index = {day: i for i, day in enumerate(days)}
        sums = np.zeros((4, 3))
        doubles = [Mark(days[0], 200.0, 0, 1.0, 1.0), Mark(days[1], 220.0, 0, 0.1, 0.1),
                   Mark(days[2], 110.0, 0, -0.5, -0.5)]
        flat = [Mark(days[0], 100.0, 0, 0.0, 0.0), Mark(days[1], 110.0, 0, 0.1, 0.1),
                Mark(days[2], 0.0, 0, -1.0, 0.0)]  # wiped out on the last day
        for curve in (doubles, flat):
            timed.accumulate(sums, curve, index, 100.0)
        r = sums[1] / sums[0]
        np.testing.assert_allclose(r, [0.5, 0.1, (2.2 * -0.5 + 1.1 * -1.0) / 3.3])
        np.testing.assert_allclose(sums[3] / sums[2], [0.5, 0.1, 2.2 * -0.5 / 3.3])


BENCH = {"cagr": 0.10, "sharpe": 0.5, "sortino": 0.8, "max_drawdown": 0.5}


class Objectives(TestCase):
    bench = BENCH

    def test_weighted_score_is_one_for_buy_and_hold(self):
        hold = {**self.bench, "alpha": 0.0, "wiped_share": 0.0}
        self.assertAlmostEqual(timed.Objective("weighted").value(hold, self.bench), 1.0)
        richer = {**hold, "alpha": 0.01, "max_drawdown": 0.25, "wiped_share": 0.02}
        self.assertAlmostEqual(timed.Objective("weighted").value(richer, self.bench), 1 + 0.1 + 1 - 0.02)

    def test_constraints_are_positive_only_when_broken(self):
        objective = timed.Objective(max_drawdown=0.4, max_wiped=0.01, min_beta=0.8, max_beta=1.2)
        ok = {"max_drawdown": 0.3, "wiped_share": 0.0, "beta": 1.0}
        self.assertTrue(all(v <= 0 for v in objective.violations(ok).values()))
        bad = {"max_drawdown": 0.6, "wiped_share": 0.05, "beta": 0.05}
        self.assertEqual({k: round(v, 10) for k, v in objective.violations(bad).items() if v > 0},
                         {"max_drawdown": 0.5, "wiped": 0.04, "beta_low": 0.75})
        # A tiny buy-and-hold has the same Sortino as a full one; the beta floor rules it out.
        self.assertIn("max_drawdown", objective.violations(ok))
        self.assertNotIn("max_drawdown", timed.Objective("weighted").violations(ok))


class Evaluation(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.days = sessions(900, date(2016, 1, 4))
        self.markets = {s: random_walk(self.days, seed) for seed, s in enumerate(("AAA", "BBB", "CCC", "DDD"))}
        self.split = Split(self.days[599], self.days[600], 100)

    def test_one_stock_portfolio_matches_the_engine(self):
        snap = snapshot(self.root, {"AAA": self.markets["AAA"]}, self.days)
        evaluator = timed.Evaluator(Universe.load(snap), 7, Execution(borrow_apr=0.05), self.split, 1)
        self.addCleanup(evaluator.close)
        params = timed.Params(b_buy=1, b_sell=1, h_buy=5, h_sell=3, x_base=0.5, x_buy=2.0, x_sell=-0.5)
        got = evaluator(params, "holdout", "AB")
        bars = self.markets["AAA"]
        calendar = Calendar.read(snap / "calendar.csv")
        signals = setup_signals(bars, calendar, "daily") or {}
        targets = timed.carry_in(params.timed().targets(bars, signals, "daily"), self.days[600])
        ex = Execution(borrow_apr=0.05)
        want = simulate(bars, exposure_orders(targets, ex), self.days[600], self.days[-1], ex)
        self.assertGreater(want.orders, 2)
        for name in ("sharpe", "sortino", "alpha", "beta", "max_drawdown"):
            with self.subTest(metric=name):
                self.assertAlmostEqual(got[name], getattr(want, name), places=9)
        self.assertAlmostEqual(got["cagr"], want.cagr, places=6)

    def test_search_is_seeded_and_never_reads_the_holdout(self):
        objective = timed.Objective(max_drawdown=0.9, min_beta=0.0)
        first = snapshot(self.root / "a", self.markets, self.days)
        run_a = timed.run(first, self.root / "out-a", objective, split=self.split, trials=12, workers=2,
                          progress=lambda _: None)
        # Replace every price after the training window; the search must not notice.
        shocked = {s: bars[:600] + [Bar(b.day, b.open * 3, b.close * 3, b.adjusted_close * 3, b.dividend)
                                    for b in bars[600:]] for s, bars in self.markets.items()}
        second = snapshot(self.root / "b", shocked, self.days)
        run_b = timed.run(second, self.root / "out-b", objective, split=self.split, trials=12, workers=2,
                          progress=lambda _: None)
        with (self.root / "out-a" / "trials.csv").open() as a, (self.root / "out-b" / "trials.csv").open() as b:
            self.assertEqual(list(csv.reader(a)), list(csv.reader(b)))
        self.assertEqual(run_a["summary"]["winner"]["params"], run_b["summary"]["winner"]["params"])
        holdout = {r["role"]: r["holdout_cagr"] for r in run_a["evaluation"]}
        shocked_holdout = {r["role"]: r["holdout_cagr"] for r in run_b["evaluation"]}
        self.assertNotEqual(holdout, shocked_holdout)
