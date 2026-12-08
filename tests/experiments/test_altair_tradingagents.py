"""Offline tests for the TradingAgents backtest: frontier choice, capped books and the article's tables."""

import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

from experiments.altair_tradingagents import study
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
        # Long AAA on days 1-3 earns its 1% close-to-close rise less the universe's 0.5%; the entry day is open to close.
        self.assertAlmostEqual(equal[1][1], 0.005, places=6)
        for (_, e, _), (_, c, _) in zip(equal, capped):
            self.assertAlmostEqual(c, e * study.CAP)
        self.assertEqual([(t["side"], t["entry"]) for t in trades], [(1, self.days[1]), (-1, self.days[4])])


class ArticleTables(unittest.TestCase):
    def test_tables_follow_their_csv_and_check_reports_staleness(self):
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / "altair-tradingagents"
            page.mkdir()
            article = Path(folder) / "article.md"
            text = "".join(f"Intro [csv](../../pages/research/altair-tradingagents/{name})\n\n| old |\n|---|\n\nProse.\n"
                           for name in study.ARTICLE_TABLES)
            article.write_text(text, encoding="utf-8")
            for name in study.ARTICLE_TABLES:
                (page / name).write_text("model,calls,mean_uplift,realized,rank_correlation\n"
                                         "gpt-5-5,201,0.0155589,-0.00402255,0.244818\n", encoding="utf-8")
            stubs = {n: (lambda rows: ["| x |", "|---|"]) for n in study.ARTICLE_TABLES if n != "targets.csv"}
            with mock.patch.dict(study.ARTICLE_TABLES, stubs):
                self.assertTrue(study.sync_article(article, page, check=True))
                study.sync_article(article, page)
                self.assertFalse(study.sync_article(article, page, check=True))
            self.assertIn("| `gpt-5-5` | 201 | 1.6% | −0.4% | 0.24 |", article.read_text(encoding="utf-8"))
            self.assertTrue(article.read_text(encoding="utf-8").endswith("Prose.\n"))


if __name__ == "__main__":
    unittest.main()
