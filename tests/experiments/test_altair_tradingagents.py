"""Offline tests for the TradingAgents backtest: frontier choice, execution, the independent replay and the tables."""

import random
import tempfile
import unittest
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

from experiments.altair_tradingagents import study, verify
from quant_research.market import Bar


def series(closes, start=date(2026, 1, 5)):
    days, day = [], start
    while len(days) < len(closes):
        if day.weekday() < 5:
            days.append(day)
        day += timedelta(days=1)
    return study.Series([Bar(d, c, c, c) for d, c in zip(days, closes)])


def call(model, ticker, day, rating):
    return study.Call(model, ticker, day, rating, None, None, model)


class IndependentReplay(unittest.TestCase):
    def test_engine_matches_a_share_and_cash_replay_on_random_markets(self):
        rng = random.Random(7)
        days = [d for d in (date(2026, 1, 5) + timedelta(days=k) for k in range(110)) if d.weekday() < 5]
        bars = {}
        for ticker in ("SPY", "AAA", "BBB", "CCC", "DDD", "EEE"):
            close, rows = 100.0, []
            for day in days:
                opened = close * (1 + rng.gauss(0, 0.015))
                close = opened * (1 + rng.gauss(0, 0.015))
                rows.append(Bar(day, opened, close, close))
            bars[ticker] = rows
        # Weekend dates, Holds, flips, renewals and calls 21+ sessions apart all occur.
        calls = [call("m", rng.choice("ABCDE") * 3, date(2026, 1, 2) + timedelta(days=rng.randrange(150)),
                      rng.choice(list(study.SCORES))) for _ in range(60)]
        # Some reports come out days late, so two can come into force at one open.
        calls = [replace(c, known=c.day + timedelta(days=rng.randrange(1, 4))) if rng.random() < 0.4 else c
                 for c in {(c.ticker, c.day): c for c in calls}.values()]
        market = study.Study(calls, {t: study.Series(b) for t, b in bars.items()})
        for cap, delay in ((study.CAP, 0), (None, 0), (0.25, 0), (0.25, 1)):
            replay = verify.simulate(calls, bars, cap, delay)
            self.assertGreater(len(replay[1]), 10)
            self.assertEqual(verify.compare("m", market.book("m", cap, delay), replay), [], (cap, delay))


class FrontierCalls(unittest.TestCase):
    def test_highest_version_then_effort_wins_each_ticker_and_date(self):
        d1, d2 = date(2026, 1, 5), date(2026, 1, 6)
        calls = [call("claude-opus-5", "AAA", d1, "Buy"), call("claude-opus-5-5", "AAA", d1, "Sell"),
                 call("claude-fable-5-1", "AAA", d2, "Hold"), call("gemini-3-8-flash", "AAA", d1, "Buy"),
                 call("gemini-3-8-flash-high", "AAA", d1, "Underweight")]
        chosen, replaced = study.frontier_calls(calls)
        picked = {(c.model, c.day): (c.source, c.rating) for c in chosen}
        self.assertEqual(replaced, 2)
        self.assertEqual(picked, {("claude", d1): ("claude-opus-5-5", "Sell"),
                                  ("claude", d2): ("claude-fable-5-1", "Hold"),
                                  ("gemini", d1): ("gemini-3-8-flash-high", "Underweight")})


class Books(unittest.TestCase):
    def setUp(self):
        self.prices = {"SPY": series([100] * 8), "AAA": series([100 * 1.01 ** i for i in range(8)]),
                       "BBB": series([100] * 8)}
        self.days = self.prices["SPY"].days

    def test_cap_scales_a_thin_book_and_a_flip_opens_a_new_trade(self):
        calls = [call("m", "AAA", self.days[0], "Overweight"), call("m", "AAA", self.days[3], "Underweight")]
        bt = study.Study(calls, self.prices)
        equal, trades = bt.book("m")
        capped, _ = bt.book("m", study.CAP)
        # AAA gaps up 1% each night while the universe averages 0.5%; the entry day's open-to-close is flat.
        self.assertAlmostEqual(equal[1].universe, 0.005, places=6)
        for e, c in zip(equal, capped):
            self.assertAlmostEqual(c.universe, e.universe * study.CAP)
        self.assertEqual([(t["side"], t["entry"]) for t in trades], [(1, self.days[1]), (-1, self.days[4])])

    def test_renewals_keep_the_overnight_and_a_flip_exits_at_the_next_open(self):
        calls = [call("m", "AAA", self.days[0], "Overweight"), call("m", "AAA", self.days[2], "Overweight"),
                 call("m", "AAA", self.days[4], "Underweight")]
        daily, trades = study.Study(calls, self.prices).book("m")
        # Day 3 renews the long and day 5 flips it at the open: both still earn that night's gap.
        self.assertEqual([round(d.universe, 6) for d in daily], [0.0, 0.005, 0.005, 0.005, 0.005, -0.005, -0.005])
        long = trades[0]
        self.assertEqual((long["exit"], long["exit_at"]), (self.days[5], "open"))
        self.assertAlmostEqual(long["return"], 1.01 ** 4 - 1)


class Publication(unittest.TestCase):
    """A rating cannot trade before its report exists."""

    def load(self, *runs):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "decisions.csv"
            path.write_text("ticker,date,model,rating,current_price,price_target,url\n" + "".join(
                f"AAA,{day},m{i},Buy,,,https://x/AAA/{day.replace('-', '')}_m{i}_{run}/complete_report/\n"
                for i, (day, run) in enumerate(runs)), encoding="utf-8")
            return study.load_calls(path)

    def test_entry_waits_for_the_first_open_after_the_run_started(self):
        prices = {t: series([100] * 8) for t in ("SPY", "AAA")}  # Monday, January 5, 2026 onwards
        calls = self.load(("2026-01-05", "20260105_200000"), ("2026-01-05", "20260106_020000"),
                          ("2026-01-05", "20260106_070000"), ("2026-01-10", "20260109_200000"))
        entries = [prices["AAA"].days[entry] for _, entry in study.Study(calls, prices).calls]
        # That evening and before the next open trade on Tuesday; after Tuesday's open waits for Wednesday.
        self.assertEqual(entries, [date(2026, 1, 6), date(2026, 1, 6), date(2026, 1, 7), date(2026, 1, 12)])

    def test_backfilled_reports_are_left_out(self):
        calls = self.load(("2026-01-05", "20260108_120000"), ("2026-01-05", "20260109_120000"))
        self.assertEqual([c.model for c in calls], ["m0"])


class ArticleTables(unittest.TestCase):
    def test_tables_follow_their_csv_and_check_reports_staleness(self):
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / "altair-tradingagents"
            page.mkdir()
            article = Path(folder) / "article.md"
            text = "".join(f"Intro [csv](../../pages/research/altair-tradingagents/{name})\n\n| old |\n|---|\n\nProse.\n"
                           for name, tables in study.ARTICLE_TABLES.items() for _ in tables)
            article.write_text(text, encoding="utf-8")
            for name in study.ARTICLE_TABLES:
                (page / name).write_text("model,calls,mean_uplift,realized,rank_correlation\n"
                                         "gpt-5-5,201,0.0155589,-0.00402255,0.244818\n", encoding="utf-8")
            stubs = {n: [lambda rows: (["x"], [False], [])] * len(tables)
                     for n, tables in study.ARTICLE_TABLES.items() if n != "targets.csv"}
            with mock.patch.dict(study.ARTICLE_TABLES, stubs):
                self.assertTrue(study.sync_article(article, page, check=True))
                study.sync_article(article, page)
                self.assertFalse(study.sync_article(article, page, check=True))
            self.assertIn("| `gpt-5-5` | 201 | 1.6% | −0.4% | 0.24 |", article.read_text(encoding="utf-8"))
            self.assertTrue(article.read_text(encoding="utf-8").endswith("Prose.\n"))


if __name__ == "__main__":
    unittest.main()
