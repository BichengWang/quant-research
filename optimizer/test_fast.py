import csv
import random
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from optimizer import td9
from optimizer.fast import METRICS, Prices, simulate
from quant_research.engine import Execution, backtest
from quant_research.market import Bar, save_csv
from quant_research.snapshot import freeze
from quant_research.td9 import Sizing, signals_at_open


def random_walk(days, seed):
    rng = random.Random(seed)
    price, bars = 50.0, []
    for i, day in enumerate(days):
        opening = price * (1 + rng.gauss(0, 0.01))
        price = max(1.0, opening * (1 + rng.gauss(0, 0.02)))
        dividend = 0.3 if i % 63 == 40 else 0.0
        bars.append(Bar(day, opening, price, price * (1 + i / 5000), dividend))
    return bars


def sessions(count, first=date(2010, 1, 4)):
    return [first + timedelta(days=i) for i in range(count * 7 // 5 + 7) if i % 7 < 5][:count]


class FastReplayMatchesEngine(TestCase):
    def assert_same(self, fast, slow):
        expected = {name: getattr(slow, name) for name in METRICS}
        for name, value in zip(METRICS, fast):
            with self.subTest(metric=name):
                self.assertAlmostEqual(value, expected[name], places=9)

    def test_daily_and_weekly_windows_with_dividends_and_gaps(self):
        days = sessions(1500)
        index = {day: i for i, day in enumerate(days)}
        bars = random_walk(days, seed=7)
        del bars[700:703]  # a gap: the engine must drop the return that spans it
        prices = Prices.from_bars(bars, index)
        execution = Execution()
        for period, lag, count in (("daily", 4, 9), ("daily", 2, 7), ("weekly", 3, 8)):
            signals = signals_at_open(bars, period, lag, count)
            for start, end in ((days[0], days[-1]), (days[900], days[1400])):
                a, b = prices.window(start, end)
                events = prices.events(signals, a, b)
                for buy, sell in ((1.0, 0.1), (0.3, 0.0), (0.5, 1.0)):
                    with self.subTest(period=period, lag=lag, start=start, buy=buy, sell=sell):
                        slow = backtest(bars, signals, start, end, Sizing(buy, sell), execution,
                                        session_index=index)
                        self.assertGreater(slow.orders, 0)
                        self.assert_same(simulate(prices, events, a, b, buy, sell, execution), slow)


class StudySelectsOnTrainingOnly(TestCase):
    def test_reported_winner_is_the_training_argmax_and_holdout_starts_from_cash(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            days = sessions(1200, date(2015, 1, 5))
            (root / "calendar.csv").write_text("day\n" + "\n".join(map(str, days)))
            symbols = ("AAA", "BBB", "CCC")
            (root / "roster.csv").write_text("security_id,symbol\n" +
                                             "".join(f"{i},{s}\n" for i, s in enumerate(symbols)))
            markets = {s: random_walk(days, seed) for seed, s in enumerate(symbols)}
            for symbol, bars in markets.items():
                save_csv(root / f"{symbol}.csv", bars)
            snapshot = freeze(roster=root / "roster.csv", as_of=days[-1], universe_source="test",
                              price_source="test", data_dir=root, calendar_path=root / "calendar.csv",
                              snapshot_dir=root / "snapshots", end=days[-1])
            space = td9.Space(("daily",), (3, 4), (8, 9), (0.5, 1.0), (0.0, 0.1, 0.5))
            split = td9.Split(days[700], days[701], 200)
            execution = Execution()
            result = td9.run(snapshot, root / "out", space, split, execution, workers=1, progress=lambda _: None)

            with (root / "out" / "train_grid.csv").open() as file:
                grid = list(csv.DictReader(file))
            self.assertEqual(len(grid), 2 * 2 * 2 * 3)
            top = max(grid, key=lambda r: (float(r["sharpe"]), float(r["calmar"])))
            winner = next(r for r in result["summary"] if "best sharpe" in r["role"].split("; "))
            self.assertEqual((winner["lag"], winner["count"], winner["buy"], winner["sell"]),
                             (int(top["lag"]), int(top["count"]), float(top["buy"]), float(top["sell"])))

            with (root / "out" / "holdout_metrics.csv").open() as file:
                rows = [r for r in csv.DictReader(file) if r["symbol"] == "BBB" and r["setting"] == winner["setting"]]
            bars = markets["BBB"]
            signals = signals_at_open(bars, "daily", winner["lag"], winner["count"])
            slow = backtest(bars, signals, days[701], days[-1], Sizing(winner["buy"], winner["sell"]), execution)
            self.assertAlmostEqual(float(rows[0]["total_return"]), slow.total_return, places=9)
            self.assertAlmostEqual(float(rows[0]["sharpe"]), slow.sharpe, places=9)
