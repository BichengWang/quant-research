"""Offline tests for the forecast evaluation: horizons, settlement, statistics against chance, and the consensus book."""

import json
import math
import tempfile
import unittest
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from experiments.altair_tradingagents.study import Call, Series
from experiments.forecast_evaluation import evaluate, monthly, skill
from experiments.forecast_evaluation.forecasts import (
    COLUMNS,
    Closes,
    Forecast,
    Settled,
    parse_horizon,
    parse_index,
    reach_chance,
    settle,
)
from quant_research.market import Bar


def day(text):
    return date.fromisoformat(text).toordinal()


def index(*rows):
    """An index page. Each row overrides the defaults of one forecast."""
    body = ""
    for at, row in enumerate(rows):
        r = {"ticker": "AAA", "day": "20261005", "suggestion": "Buy / Overweight", "price": "$100.00", "target": "$110.00",
             "horizon": "1w", **row}
        run = f"{r['ticker']}/{r['day']}_model-{at}_{r.get('made', r['day'])}_120000/complete_report/"
        cells = [f"<code>model-{at}</code>", r["suggestion"], r["price"], r["target"], "", "", "Low", r["horizon"]]
        body += f"<tr><td><a href='{run}'>{r['ticker']}</a></td>{''.join(f'<td>{c}</td>' for c in cells)}</tr>"
    return f"<table><thead><tr>{''.join(f'<th>{c}</th>' for c in COLUMNS)}</tr></thead><tbody>{body}</tbody></table>"


def weekdays(count, start="2026-10-01"):
    days, current = [], day(start)
    while len(days) < count:
        if date.fromordinal(current).weekday() < 5:
            days.append(current)
        current += 1
    return days


def closes(values, splits=()):
    return Closes(weekdays(len(values)), values, list(splits))


#         Oct 1    2    5    6    7    8    9   12   13
RISING = [100, 100, 100, 104, 111, 108, 107, 106, 300]
TODAY = day("2026-10-14")


def settled(*rows, today=TODAY, **series):
    return settle(parse_index(index(*rows)), {"AAA": closes(RISING), "SPY": closes([100] * 9), **series}, today)


class Horizons(unittest.TestCase):
    def test_the_longest_stated_length_decides(self):
        for text, expected in {
            "4-6w": ("days", 42), "3–6m": ("months", 6), "5 tradingd from confirmation": ("sessions", 5),
            "6w tactical (to the late-January Q4 print); 12m for the price target": ("months", 12),
            "10 trading sessions": ("sessions", 10), "2 quarters": ("months", 6), "3 years (through FY2029)": ("months", 36),
            "Through the next earnings release": None, "n/a": None}.items():
            with self.subTest(text):
                self.assertEqual(parse_horizon(text), expected)

    def test_a_month_end_forecast_ends_inside_the_target_month(self):
        days = [day(d) for d in ("2026-08-31", "2027-02-26", "2027-03-01")]
        rows, _ = settled({"day": "20260831", "horizon": "6m"}, today=day("2027-03-02"),
                          AAA=Closes(days, [100, 120, 90]), SPY=Closes(days, [100, 100, 100]))
        self.assertEqual((rows[0].end_day, rows[0].end), (day("2027-02-28"), 120))


class Settlement(unittest.TestCase):
    def test_the_last_close_of_the_horizon_counts_and_later_prices_do_not(self):
        (row,), _ = settled({})
        self.assertEqual((row.start, row.end, row.end_day, row.reached), (100, 106, day("2026-10-12"), True))
        self.assertAlmostEqual(row.change, 0.06)

    def test_unfinished_horizons_stay_open(self):
        rows, left_out = settled({"horizon": "9d"}, {"horizon": "3m"}, {"horizon": "7 trading sessions"})
        self.assertEqual((rows, left_out["open"]), ([], 3))

    def test_a_horizon_can_end_on_the_last_close_unless_the_stock_still_lacks_it(self):
        rows, _ = settled({"horizon": "8d"}, {"horizon": "6 trading sessions"})
        self.assertEqual([(r.end_day, r.end) for r in rows], [(day("2026-10-13"), 300)] * 2)
        rows, left_out = settled({"horizon": "8d"}, AAA=closes(RISING[:-1]))
        self.assertEqual((rows, left_out["open"]), ([], 1))

    def test_ratings_are_measured_against_the_market_from_the_first_close_after_the_report(self):
        rows, _ = settled({"suggestion": "Hold / Underweight", "target": "$95.00"}, {"ticker": "SPY", "target": "$105.00"},
                          SPY=closes([100, 100, 100, 100, 110, 110, 110, 110, 50]))
        stock = next(r for r in rows if r.forecast.ticker == "AAA")
        # With too little history for a beta, the stock is taken to move one for one with the market.
        self.assertAlmostEqual(stock.adjusted, 111 / 104 + 108 / 111 + 107 / 108 + 106 / 107 - 4 - 0.1)
        self.assertEqual((stock.side, stock.reached), (-1, False))
        market = next(r for r in rows if r.forecast.ticker == "SPY")
        self.assertEqual((market.daily, market.reached), ([], True))

    def test_beta_and_volatility_use_only_sessions_up_to_the_report(self):
        moves = [(0.01 if k % 2 else -0.008) * (1 + k % 5 / 10) for k in range(90)]

        def walk(scale, after):
            values = [100.0]
            for move in [*(m * scale for m in moves), *after]:
                values.append(values[-1] * (1 + move))
            return closes(values)

        def run(after):
            market, stock = walk(1, [0.01] * 7), walk(2, after)
            start = date.fromordinal(stock.days[90])
            rows, _ = settled({"day": f"{start:%Y%m%d}", "price": f"${stock.closes[90]:.2f}", "horizon": "3 trading sessions",
                               "target": f"${stock.closes[90] * 1.05:.2f}"}, today=stock.days[90] + 30, AAA=stock, SPY=market)
            return rows[0]

        calm, wild = run([0] * 7), run([0.2, -0.1, 0.3, 0, 0, 0, 0])
        self.assertAlmostEqual(calm.adjusted, -2 * (5 / 3) * 0.01)  # a raw beta of 2 becomes 5/3
        self.assertAlmostEqual(wild.risk, calm.risk)

    def test_later_splits_adjust_the_report_and_misread_prices_are_dropped(self):
        split = closes(RISING, [(day("2026-10-07"), 8)])
        rows, _ = settled({"price": "$800.00", "target": "$1,040"}, AAA=split)
        self.assertEqual((rows[0].start, rows[0].target, rows[0].reached), (100, 130, False))
        rows, left_out = settled({"price": "$800.00"}, {"price": "No verified close"})
        self.assertEqual((rows, left_out["price_mismatch"]), ([], 2))
        rows, _ = settled({"target": "$2.86"})
        self.assertIsNone(rows[0].target)

    def test_late_reports_event_horizons_and_unpriced_tickers_are_counted(self):
        rows, left_out = settled({"made": "20261009"}, {"horizon": "n/a"}, {"ticker": "BBB"})
        self.assertEqual((rows, left_out), ([], {"open": 0, "no_horizon": 1, "late": 1, "no_prices": 1, "price_mismatch": 0}))

    def test_a_changed_index_layout_fails(self):
        with self.assertRaises(ValueError):
            parse_index(index({}).replace("<th>Horizon</th>", "<th>Period</th>"))

    def test_reach_chance(self):
        # Two daily deviations over one close, with the discrete-close shift: 2 x (1 - Phi(2.5826)).
        self.assertAlmostEqual(reach_chance(math.exp(0.02) - 1, 0.01, 1), 0.0098, 4)
        self.assertGreater(reach_chance(0.05, 0.02, 60), reach_chance(0.05, 0.02, 20))


def row(ticker, month, rating, adjusted, **extra):
    forecast = Forecast(f"T{ticker}", "m", "", day(f"2026-0{month}-05"), 0, "", rating, 100, None, None, "1m", ("months", 1))
    values = {"target": 100 * math.exp(adjusted), "reached": None, "reach_chance": None, **extra}
    return Settled(forecast, 0, 100, values["target"], 100 * math.exp(adjusted), [adjusted / 20] * 20, 0.1,
                   values["reached"], values["reach_chance"])


def panel(make):
    return [make(ticker, month) for month in range(1, 7) for ticker in range(8)]


def noise(ticker, month):
    return ((ticker * 7 + month * 13) % 11 - 5) / 100


def edge(ticker):
    return 0.04 if ticker % 2 else -0.04


SKILLED = panel(lambda t, m: row(t, m, "Overweight" if t % 2 else "Sell", edge(t) + noise(t, m), target=100 * math.exp(edge(t))))


class Skill(unittest.TestCase):
    def reading(self, result):
        return skill.readings([result])[0]

    def test_telling_stocks_apart_beats_chance(self):
        for result in (skill.rating_return(SKILLED), skill.rating_spread(SKILLED), skill.hit_rate(SKILLED).excess,
                       skill.rank_correlation(SKILLED)):
            self.assertEqual(self.reading(result), "better")
        self.assertAlmostEqual(skill.rating_spread(SKILLED).value, 0.08, 1)

    def test_always_saying_sell_in_a_falling_market_shows_no_skill(self):
        rows = panel(lambda t, m: row(t, m, "Sell", -0.1 + noise(t, m)))
        self.assertEqual(self.reading(skill.rating_return(rows)), "better")
        self.assertIsNone(skill.rating_spread(rows))
        self.assertAlmostEqual(skill.hit_rate(rows).excess.value, 0)

    def test_copies_of_the_same_calls_do_not_narrow_the_range(self):
        one, four = skill.rating_return(SKILLED), skill.rating_return(SKILLED * 4)
        self.assertAlmostEqual(four.high - four.low, one.high - one.low)

    def test_one_ticker_or_few_months_are_too_few(self):
        many = SKILLED * 10
        self.assertEqual(self.reading(skill.rating_return([r for r in many if r.forecast.ticker == "T1"])), "few")
        self.assertEqual(self.reading(skill.rating_return([r for r in many if r.month < "2026-05"])), "few")

    def test_a_falling_market_does_not_flatter_low_targets(self):
        rows = panel(lambda t, m: row(t, m, "Hold", -0.1, target=95 if t < 5 else 105, reached=t < 5, reach_chance=0.5)) * 2
        hits = skill.target_hits(rows)
        self.assertEqual((hits.actual, hits.chance, hits.excess.value), (0.5, 0.5, 0))

    def test_target_accuracy(self):
        def accuracy(target):
            return skill.target_accuracy([row(r.forecast.ticker[1:], int(r.month[-1]), "Hold", r.adjusted, target=target(r))
                                          for r in SKILLED]).value
        self.assertAlmostEqual(accuracy(lambda r: r.end), 1)
        self.assertAlmostEqual(accuracy(lambda r: r.start), 0)
        self.assertAlmostEqual(accuracy(lambda r: r.start ** 2 / r.end), -3)

    def test_p_values_and_the_correction_for_many_results(self):
        self.assertAlmostEqual(skill.p_value(2.228, 10), 0.05, 3)
        self.assertAlmostEqual(skill.p_value(12.706, 1), 0.05, 3)
        results = [skill.Estimate(v, 30, p=p) for v, p in ((1, 0.03), (-1, 0.001), (1, 0.2), (1, None))]
        self.assertEqual(skill.readings([*results, None]), ["unclear", "worse", "unclear", "few", "few"])


class Portfolio(unittest.TestCase):
    def test_consensus_needs_more_than_half_and_waits_for_the_last_report(self):
        monday, tuesday = date(2026, 1, 5), date(2026, 1, 6)

        def call(model, ticker, rating, known=None):
            return Call(model, ticker, monday, rating, None, None, model, known)

        found = {c.ticker: c for c in evaluate.consensus([
            call("a", "AAA", "Sell"), call("b", "AAA", "Underweight", tuesday), call("c", "AAA", "Buy"),
            call("a", "BBB", "Buy"), call("b", "BBB", "Hold")])}
        self.assertEqual((found["AAA"].side, found["AAA"].after), (-1, tuesday))
        self.assertEqual((found["BBB"].side, found["BBB"].after), (0, monday))

    def test_the_last_session_is_closed(self):
        self.assertEqual(evaluate.last_session_day(datetime(2026, 7, 1, 20, 30, tzinfo=UTC)), date(2026, 6, 30))
        self.assertEqual(evaluate.last_session_day(datetime(2026, 7, 1, 21, 30, tzinfo=UTC)), date(2026, 7, 1))

    def test_the_published_file_is_complete_json_and_the_portfolio_pays_costs(self):
        days = [date.fromordinal(d) for d in weekdays(60, "2026-08-03")]
        bars = {t: [Bar(d, 100 * g ** k, 100 * g ** k, 100 * g ** k) for k, d in enumerate(days)]
                for t, g in {"AAA": 1.001, "BBB": 0.999, "SPY": 1, "QQQ": 1, "SOXX": 1}.items()}
        made = f"{days[25]:%Y%m%d}"
        price = {t: f"${bars[t][25].close:.2f}" for t in ("AAA", "BBB")}
        forecasts = parse_index(index({"ticker": "AAA", "day": made, "price": price["AAA"], "horizon": "4w"},
                                      {"ticker": "BBB", "day": made, "price": price["BBB"], "horizon": "3m"}))
        result = evaluate.evaluate(forecasts, {t: Closes([b.day.toordinal() for b in b_], [b.close for b in b_]) for t, b_ in bars.items()},
                                   {t: Series(b) for t, b in bars.items()}, days[-1])
        json.dumps(result, allow_nan=False)
        self.assertEqual([r["ticker"] for r in result["settled"]], ["AAA"])
        self.assertEqual(result["left_out"]["open"], 1)
        book = result["all"]["portfolio"]
        ratings, *funds = book["lines"]
        self.assertEqual([f["name"] for f in funds], ["SPY", "QQQ", "SOXX"])
        self.assertEqual({len(line["growth"]) for line in book["lines"]}, {len(book["days"])})
        # Long AAA and BBB at 5% each: the moves nearly cancel, so the 10 bp on entry and exit show as a loss.
        self.assertLess(ratings["total"], -0.0001)
        self.assertEqual(book["days"][0], str(days[25]))
        self.assertEqual(date.fromisoformat(book["days"][1]), days[25] + timedelta(days=(days[26] - days[25]).days))


class Monthly(unittest.TestCase):
    def result(self, month):
        line = {"growth": [1, 1.1, 1.21, 1.089], "total": 0.089, "volatility": 0.2, "sharpe": 1.0, "drawdown": 0.1}
        book = {"days": ["2026-08-31", "2026-09-01", "2026-09-30", "2026-10-01"], "trades": 3, "positions": 2, "net": -0.4,
                "beta": -1.3, "alpha_t": None, "lines": [{"name": n, **line} for n in ("Ratings portfolio", "SPY")]}

        def row(ticker, end, rating, adjusted, right):
            return {"ticker": ticker, "model": "m", "date": "2026-08-31", "end_date": end, "rating": rating, "change": adjusted,
                    "adjusted": adjusted, "right": right, "reached": True}

        measure = {"count": 30, "value": 0.1, "chance": 0, "low": -0.1, "high": 0.3, "reading": "unclear"}
        return {"through": f"{month}-30", "left_out": {"open": 4},
                "settled": [row("WIN", "2026-09-30", "Sell", -0.3, True), row("LOSE", "2026-09-02", "Buy", -0.2, False),
                            row("HOLD", "2026-09-03", "Hold", 0.5, None), row("OLD", "2026-08-30", "Buy", 0.9, True)],
                "all": {"portfolio": book, "scorecard": [{"id": name, **measure} for name in monthly.MEASURES]},
                "models": {"m": {"portfolio": None}}}

    def test_only_what_happened_in_the_month_counts_as_the_month(self):
        summary = monthly.summarize(self.result("2026-09"), "2026-09")
        self.assertEqual((summary["ended"], summary["rated"], summary["right"], summary["ended_total"]), (3, 2, 1, 4))
        self.assertEqual([c["ticker"] for c in summary["best"]], ["WIN", "LOSE"])
        returns = {row["month"]: row["SPY"] for row in summary["months"]}
        self.assertAlmostEqual(returns["2026-09"], 0.21)
        self.assertAlmostEqual(returns["2026-10"], -0.1)

    def test_a_report_compares_with_the_month_before_and_joins_the_list(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder)
            monthly.write(self.result("2026-09"), "2026-09", output)
            monthly.write(self.result("2026-10"), "2026-10", output)
            first, second = (Path(output, m, "index.html").read_text(encoding="utf-8") for m in ("2026-09", "2026-10"))
            self.assertIn("+21.0% in September 2026, against +21.0% for SPY", first)
            self.assertIn("<td>No clear difference</td><td>—</td>", first)
            self.assertIn("<td>No clear difference</td><td>10.0%</td>", second)
            listed = Path(output, "index.html").read_text(encoding="utf-8")
            self.assertLess(listed.index("2026-10/index.html"), listed.index("2026-09/index.html"))

    def test_month_ends(self):
        self.assertEqual([str(monthly.last_day(m)) for m in ("2026-12", "2027-02")], ["2026-12-31", "2027-02-28"])


if __name__ == "__main__":
    unittest.main()
