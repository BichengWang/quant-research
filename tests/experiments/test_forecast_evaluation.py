"""Offline tests for the forecast evaluation, one class per step: forecast, trade, evaluate, report."""

import hashlib
import json
import math
import tempfile
import unittest
from datetime import UTC, date, datetime
from pathlib import Path

from backtest.engine import Execution
from backtest.validation import lookahead
from experiments.forecast_evaluation import metrics, monthly, pipeline
from experiments.forecast_evaluation.evaluation import Settled, replay, settle
from experiments.forecast_evaluation.forecasts import (
    COLUMNS,
    Closes,
    Forecast,
    Tradable,
    clean,
    complete,
    parse_decision,
    parse_horizon,
    parse_index,
)
from experiments.forecast_evaluation.prices import build, last_session_day
from experiments.forecast_evaluation.report import ROOT, STRATEGY, strategy_version
from experiments.forecast_evaluation.report import build as report
from experiments.forecast_evaluation.strategy import ForecastStrategy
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


def settled(*rows, **series):
    prices = {"AAA": closes(RISING), "SPY": closes([100] * 9), **series}
    return settle(clean(parse_index(index(*rows)), prices), prices)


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
        rows, _ = settled({"day": "20260831", "horizon": "6m"},
                          AAA=Closes(days, [100, 120, 90]), SPY=Closes(days, [100, 100, 100]))
        self.assertEqual((rows[0].end_day, rows[0].end), (day("2027-02-28"), 120))


class Settlement(unittest.TestCase):
    def test_the_last_close_of_the_horizon_counts_and_later_prices_do_not(self):
        (row,), _ = settled({})
        self.assertEqual((row.end, row.end_day), (106, day("2026-10-12")))
        self.assertAlmostEqual(row.expected, math.log(1.1))
        self.assertAlmostEqual(row.realized, math.log(1.06))

    def test_unfinished_horizons_stay_open(self):
        rows, left_out = settled({"horizon": "9d"}, {"horizon": "3m"}, {"horizon": "7 trading sessions"})
        self.assertEqual((rows, left_out["still open"]), ([], 3))

    def test_a_horizon_can_end_on_the_last_close_unless_the_stock_still_lacks_it(self):
        rows, _ = settled({"horizon": "8d"}, {"horizon": "6 trading sessions"})
        self.assertEqual([(r.end_day, r.end) for r in rows], [(day("2026-10-13"), 300)] * 2)
        rows, left_out = settled({"horizon": "8d"}, AAA=closes(RISING[:-1]))
        self.assertEqual((rows, left_out["still open"]), ([], 1))

    def test_ratings_are_measured_against_the_market_from_the_first_close_after_the_report(self):
        rows, _ = settled({"suggestion": "Hold / Underweight", "target": "$95.00"}, {"ticker": "SPY", "target": "$105.00"},
                          SPY=closes([100, 100, 100, 100, 110, 110, 110, 110, 50]))
        stock = next(r for r in rows if r.forecast.ticker == "AAA")
        # With too little history for a beta, the stock is taken to move one for one with the market.
        self.assertAlmostEqual(stock.adjusted, 111 / 104 + 108 / 111 + 107 / 108 + 106 / 107 - 4 - 0.1)
        self.assertEqual(stock.side, -1)
        market = next(r for r in rows if r.forecast.ticker == "SPY")
        self.assertEqual((market.daily, market.adjusted), ([], None))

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
                               "target": f"${stock.closes[90] * 1.05:.2f}"}, AAA=stock, SPY=market)
            return rows[0]

        calm, wild = run([0] * 7), run([0.2, -0.1, 0.3, 0, 0, 0, 0])
        self.assertAlmostEqual(calm.adjusted, -2 * (5 / 3) * 0.01)  # a raw beta of 2 becomes 5/3
        self.assertAlmostEqual(wild.risk, calm.risk)

    def test_later_splits_adjust_the_report_and_misread_prices_are_dropped(self):
        split = closes(RISING, [(day("2026-10-07"), 8)])
        rows, _ = settled({"price": "$800.00", "target": "$1,040"}, AAA=split)
        self.assertEqual((rows[0].source.price, rows[0].source.target), (100, 130))
        rows, left_out = settled({"price": "$800.00"}, {"ticker": "SPY", "price": "$7,624.00"})
        self.assertEqual((rows, left_out["price misread"]), ([], 2))
        rows, _ = settled({"price": "No verified close"})
        self.assertEqual(rows[0].source.price, 100)  # the analysis date's close, not the next one's
        rows, _ = settled({"target": "$2.86"})
        self.assertEqual((rows[0].expected, rows[0].source.problem), (None, "target missing or misread"))

    def test_late_reports_event_horizons_and_unpriced_tickers_are_counted(self):
        rows, left_out = settled({"made": "20261009"}, {"horizon": "n/a"}, {"ticker": "BBB"})
        self.assertEqual((rows, left_out), ([], {"no stated length of time": 1, "written late": 1, "no market price": 1}))

    def test_what_the_index_leaves_out_comes_from_the_report(self):
        page = ('<p><strong>Rating</strong>: Buy</p><h3 id="portfolio-manager">Portfolio Manager</h3>\n<p><strong>Rating</strong>: UNDERWEIGHT</p>\n'
                '<p><strong>Executive Summary</strong>: Trim &amp; wait.</p>\n<p><strong>Price Target</strong>: $1,090.5 (base case)</p>\n'
                '<p><strong>Time Horizon</strong>: 3-6 months</p>')
        self.assertEqual(parse_decision(page), ["Underweight", 1090.5, "3-6 months"])
        self.assertEqual(parse_decision(page.replace("$1,090.5 (base case)", "15% upside").replace("UNDERWEIGHT", "Mixed")), [None, None, "3-6 months"])
        self.assertEqual(parse_decision("<p>An older layout</p>"), [None, None, None])
        rows = parse_index(index({}, {"suggestion": "n/a", "target": "$100.00", "horizon": "n/a"}, {"target": "$100.00", "horizon": "n/a"},
                                 {"suggestion": "n/a", "target": "$100.00", "horizon": "n/a", "ticker": "BBB"}))
        read = {rows[1].url: ["Sell", 90.0, "3-6 months"], rows[2].url: [None, 120.0, None], rows[3].url: [None, None, None]}
        kept, filled, targeted, empty = complete(rows, read.__getitem__)  # a complete row is never looked up
        self.assertIs(kept, rows[0])
        self.assertEqual((filled.rating, filled.target, filled.horizon), ("Sell", 90, ("months", 6)))
        self.assertEqual((targeted.rating, targeted.target, targeted.horizon), ("Overweight", 120, None))
        self.assertEqual((empty.rating, empty.target, empty.horizon), (None, None, None))

    def test_a_changed_index_layout_fails(self):
        with self.assertRaises(ValueError):
            parse_index(index({}).replace("<th>Horizon</th>", "<th>Period</th>"))


def row(ticker, month, rating, adjusted, target=None):
    forecast = Forecast(f"T{ticker}", "m", "", day(f"2026-0{month}-05"), 0, "", rating, 100, None, None, "1m", ("months", 1))
    side = {"Overweight": 1, "Hold": 0, "Sell": -1}[rating]
    source = Tradable(forecast, forecast.day, side, 100, target or 100 * math.exp(adjusted), None)
    return Settled(source, 0, 100 * math.exp(adjusted), [adjusted / 20] * 20, 0.1)


def panel(make):
    return [make(ticker, month) for month in range(1, 7) for ticker in range(8)]


def noise(ticker, month):
    return ((ticker * 7 + month * 13) % 11 - 5) / 100


def edge(ticker):
    return 0.04 if ticker % 2 else -0.04


SKILLED = panel(lambda t, m: row(t, m, "Overweight" if t % 2 else "Sell", edge(t) + noise(t, m), target=100 * math.exp(edge(t))))


class ForecastStatistics(unittest.TestCase):
    def test_telling_stocks_apart_shows_in_every_statistic(self):
        for name, result in metrics.forecast_statistics(SKILLED).items():
            with self.subTest(name):
                self.assertGreater(result.low, 0)
        self.assertAlmostEqual(metrics.spread(SKILLED).value, 0.08, 1)

    def test_always_saying_sell_in_a_falling_market_has_no_spread(self):
        rows = panel(lambda t, m: row(t, m, "Sell", -0.1 + noise(t, m)))
        self.assertGreater(metrics.directed_return(rows).low, 0)
        self.assertIsNone(metrics.spread(rows))

    def test_copies_of_the_same_calls_do_not_narrow_the_range(self):
        one, four = metrics.directed_return(SKILLED), metrics.directed_return(SKILLED * 4)
        self.assertAlmostEqual(four.high - four.low, one.high - one.low)

    def test_one_ticker_or_few_months_get_no_range(self):
        many = SKILLED * 10
        self.assertIsNone(metrics.directed_return([r for r in many if r.forecast.ticker == "T1"]).low)
        self.assertIsNone(metrics.directed_return([r for r in many if r.month < "2026-05"]).low)

    def test_error_reduction_and_slope(self):
        def scored(read, target):
            return read([row(r.forecast.ticker[1:], int(r.month[-1]), "Hold", r.adjusted, target=100 * math.exp(target(r.realized)))
                         for r in SKILLED]).value
        for target, saved, slope in ((lambda x: x, 1, 1), (lambda x: 2 * x, 0, 0.5), (lambda x: -x, -3, -1)):
            self.assertAlmostEqual(scored(metrics.error_reduction, target), saved)
            self.assertAlmostEqual(scored(metrics.slope, target), slope)
        self.assertIsNone(metrics.slope([row(t, 1, "Hold", 0.01 * t, target=100) for t in range(8)]))

    def test_bands_average_expected_and_realized_returns(self):
        low, high = metrics.by_expected([row(1, 1, "Sell", -0.2, 80), row(2, 1, "Sell", 0.1, 88), row(3, 1, "Overweight", 0.3, 120)])
        self.assertEqual((low["count"], low["high"], high["count"], high["low"]), (2, -0.1, 1, 0.1))
        self.assertAlmostEqual(low["realized"], -0.05)
        self.assertAlmostEqual(high["expected"], math.log(1.2))

    def test_p_values(self):
        self.assertAlmostEqual(metrics.p_value(2.228, 10), 0.05, 3)
        self.assertAlmostEqual(metrics.p_value(12.706, 1), 0.05, 3)


DAYS = weekdays(60, "2026-08-03")  # a Monday
FREE = Execution(fee=0, slippage=0, fractional=True)


def zigzag(daily):
    """Closes that alternate around 100 with a fixed absolute daily log return."""
    return [100 * math.exp(daily * (k % 2)) for k in range(60)]


def market(**stocks):
    series = {**{fund: [100 + k / 10 for k in range(60)] for fund in ("SPY", "QQQ", "SOXX")}, **stocks}
    return build({t: [Bar(date.fromordinal(d), values[max(0, k - 1)], values[k], values[k]) for k, d in enumerate(DAYS)]
                  for t, values in series.items()})  # each session opens at the previous close


def call(ticker="AAA", at=30, side=-1, target=90, sessions=10, model="m", problem=None):
    forecast = Forecast(ticker, model, f"{ticker}-{model}-{at}", DAYS[at], DAYS[at], "120000", {1: "Buy", 0: "Hold", -1: "Sell"}[side],
                        100, None, None, f"{sessions} trading sessions", ("sessions", sessions))
    return Tradable(forecast, DAYS[at], side, 100, target, problem)


class Strategy(unittest.TestCase):
    def targets(self, *calls, prices=None, **options):
        prices = prices or market(AAA=zigzag(0.02), BBB=zigzag(0.02))
        return ForecastStrategy(calls, **options).weights(prices.panel).ffill().fillna(0)

    def test_size_is_expected_return_over_expected_risk_up_to_the_cap(self):
        held = self.targets(call(target=97), call("BBB", side=1, target=200))
        self.assertAlmostEqual(held["AAA"].iloc[30], -0.05 * -math.log(0.97) / (0.02 * math.sqrt(10)))
        self.assertAlmostEqual(held["BBB"].iloc[30], 0.05)
        self.assertEqual(held["AAA"].iloc[29], 0)
        self.assertAlmostEqual(self.targets(call(target=97), sized=False)["AAA"].iloc[30], -0.05)

    def test_a_position_ends_with_its_horizon_its_target_or_a_newer_report(self):
        def last_held(*calls, **options):
            held = self.targets(*calls, **options)["AAA"]
            return int((held != 0).to_numpy().nonzero()[0][-1])
        self.assertEqual(last_held(call()), 39)  # decided flat at the 10th session's close
        fall = zigzag(0.02)
        fall[35] = 89
        self.assertEqual(last_held(call(), prices=market(AAA=fall)), 34)
        self.assertEqual(last_held(call(), call(at=33, side=0)), 32)
        self.assertEqual(last_held(call(), call(at=33, problem="no rating")), 32)
        self.assertEqual(last_held(call(), call(at=33, side=0, model="other")), 39)

    def test_models_are_averaged_and_hold_counts_as_zero(self):
        full = self.targets(call(target=50))["AAA"].iloc[30]
        self.assertAlmostEqual(self.targets(call(target=50), call(model="b", side=0))["AAA"].iloc[30], full / 2)
        self.assertEqual(self.targets(call(target=50), call(model="b", side=1, target=200))["AAA"].iloc[30], 0)

    def test_exposure_is_limited(self):
        held = self.targets(call(target=50), call("BBB", side=1, target=200), gross=0.06).iloc[30]
        self.assertAlmostEqual(held["AAA"], -0.03)
        self.assertAlmostEqual(held["BBB"], 0.03)

    def test_nothing_uses_later_prices_or_reports(self):
        fall = zigzag(0.02)
        fall[35:] = [x * 0.9 for x in fall[35:]]
        calls = (call(), call("BBB", at=28, side=1, target=104), call(at=40, side=1, target=130), call(at=36, model="b", sessions=15))
        self.assertTrue(lookahead(ForecastStrategy(calls), market(AAA=fall, BBB=zigzag(0.01)).panel, cutoffs=59).empty)


class Evaluation(unittest.TestCase):
    def test_a_short_earns_the_fall_from_the_next_open(self):
        fall = [*zigzag(0.01)[:31], *(100 - k for k in range(29))]  # 100 at sessions 30 and 31, then a point a day
        prices = market(AAA=fall)
        book = replay(ForecastStrategy((call(target=10),)).weights(prices.panel), prices.panel, ("SPY",), FREE)
        trade = book.trades.iloc[0]
        self.assertEqual((trade.side, trade.entry.toordinal(), trade.exit.toordinal()), (-1, DAYS[31], DAYS[41]))
        # 5% of equity short at 100, covered at the open of session 41: the close of session 40.
        self.assertAlmostEqual(book.result.equity.iloc[-1] / book.result.capital - 1, 0.05 * (100 - fall[40]) / 100)
        self.assertEqual(book.bought.toordinal(), DAYS[30])
        self.assertAlmostEqual(book.funds["SPY"].add(1).prod() - 1, prices.closes["SPY"].closes[-1] / prices.closes["SPY"].closes[30] - 1)

    def test_profit_by_stock_and_trade_adds_up_through_resizes_and_flips(self):
        wave = [100 + 8 * math.sin(k / 4) for k in range(60)]
        prices = market(AAA=wave, BBB=zigzag(0.03))
        calls = (call(target=97), call(at=34, side=1, target=130), call("BBB", at=32, side=1, target=101), call("BBB", at=35, side=1, target=150, model="b"))
        weights = ForecastStrategy(calls).weights(prices.panel)
        book = replay(weights, prices.panel, costs=Execution(fee=0, slippage=0, slippage_bps=10, fractional=True))
        self.assertAlmostEqual(book.profit.to_numpy().sum(), book.result.returns.sum())
        self.assertAlmostEqual(book.trades.profit.sum(), book.profit.to_numpy().sum())
        self.assertEqual(list(book.trades[book.trades.ticker == "AAA"].side), [-1, 1])
        self.assertLess(book.result.equity.iloc[-1], replay(weights, prices.panel, costs=FREE).result.equity.iloc[-1])

    def test_groups_add_up_to_the_account_and_no_ticker_is_in_two(self):
        listed = [ticker for tickers in metrics.GROUPS.values() for ticker in tickers]
        self.assertEqual(len(listed), len(set(listed)))
        prices = market(NVDA=zigzag(0.02), NFLX=zigzag(0.03), AAA=zigzag(0.01))
        calls = tuple(call(t, side=side, target=target) for t, side, target in (("NVDA", 1, 130), ("NFLX", -1, 70), ("AAA", -1, 70), ("QQQ", 1, 130)))
        book = replay(ForecastStrategy(calls).weights(prices.panel), prices.panel)
        groups = {row["group"]: row for row in metrics.group_profit(book)}
        self.assertEqual(list(groups), ["Index", "AI", "Big", "Other"])
        self.assertAlmostEqual(sum(row["profit"] for row in groups.values()), book.profit.to_numpy().sum())
        self.assertEqual((groups["AI"]["short"], groups["Big"]["long"]), (0, 0))

    def test_no_position_gives_no_account(self):
        prices = market(AAA=zigzag(0.02))
        self.assertIsNone(replay(ForecastStrategy((call(side=0),)).weights(prices.panel), prices.panel))

    def test_account_statistics(self):
        line = metrics.line([0.1, -0.1, 0.05])
        self.assertAlmostEqual(line["total"], 1.1 * 0.9 * 1.05 - 1)
        self.assertAlmostEqual(line["drawdown"], 0.1)
        self.assertAlmostEqual(line["sortino"], (0.05 / 3) / math.sqrt(0.01 / 3) * math.sqrt(252))
        self.assertAlmostEqual(line["worst_days"], -0.1)
        moves = [0.01 * math.sin(k) for k in range(200)]
        t, beta = metrics.newey_west_alpha([0.001 - 0.5 * x + 0.001 * math.cos(7 * k) for k, x in enumerate(moves)], moves)
        self.assertAlmostEqual(beta, -0.5, 2)
        self.assertGreater(t, 5)

    def test_the_last_session_is_closed(self):
        self.assertEqual(last_session_day(datetime(2026, 7, 1, 20, 30, tzinfo=UTC)), date(2026, 6, 30))
        self.assertEqual(last_session_day(datetime(2026, 7, 1, 21, 30, tzinfo=UTC)), date(2026, 7, 1))


def published(at=25):
    """A whole run: AAA falls and is sold, BBB rises and its longer forecast is still open."""
    prices = market(AAA=[100 * 0.997 ** k * (1 + 0.01 * (k % 2)) for k in range(60)], BBB=[100 * 1.002 ** k for k in range(60)])
    made = f"{date.fromordinal(DAYS[at]):%Y%m%d}"
    start = {t: prices.closes[t].closes[at] for t in ("AAA", "BBB")}
    rows = [{"ticker": "AAA", "suggestion": "Sell", "target": f"${start['AAA'] * 0.8:.2f}", "horizon": "5w"},
            {"ticker": "BBB", "suggestion": "Overweight", "target": f"${start['BBB'] * 1.3:.2f}", "horizon": "3m"}]
    return report(pipeline.evaluate(parse_index(index(*({**r, "day": made, "price": f"${start[r['ticker']]:.2f}"} for r in rows))), prices))


class Report(unittest.TestCase):
    def test_the_published_file_is_complete_json(self):
        result = published()
        json.dumps(result, allow_nan=False)
        self.assertEqual((result["published"], result["open"], [r["ticker"] for r in result["settled"]]), (2, 1, ["AAA"]))
        account = result["all"]["account"]
        self.assertEqual([line["name"] for line in account["lines"]], ["Forecast strategy", "SPY", "QQQ", "SOXX"])
        self.assertEqual({len(line["growth"]) for line in account["lines"]}, {len(account["days"])})
        self.assertEqual(account["days"][0], date.fromordinal(DAYS[25]).isoformat())
        self.assertGreater(account["lines"][0]["total"], 0)
        self.assertAlmostEqual(math.prod(1 + month["return"] for month in account["months"]) - 1, account["lines"][0]["total"], 4)
        self.assertEqual({t["ticker"]: (t["side"], t["exit"] is None) for t in result["trades"]}, {"AAA": (-1, False), "BBB": (1, True)})
        totals = {v["name"]: v["total"] for v in result["all"]["variants"]}
        self.assertGreater(totals["No costs"], account["lines"][0]["total"])
        self.assertLess(totals["Double costs"], account["lines"][0]["total"])


    def test_the_hash_and_link_are_those_of_the_strategy_file_used(self):
        version = strategy_version()
        self.assertEqual(version["hash"], hashlib.sha256((ROOT / STRATEGY).read_bytes()).hexdigest())
        if version["commit"]:
            self.assertEqual(version["url"], f"https://github.com/BichengWang/quant-research/blob/{version['commit']}/{STRATEGY}")
        self.assertEqual(published()["strategy"], version)


class Monthly(unittest.TestCase):
    def test_only_trades_closed_in_the_month_are_listed(self):
        result = published()
        closed = next(t["exit"] for t in result["trades"] if t["exit"])[:7]
        self.assertEqual([t["ticker"] for t in monthly.summarize(result, closed)["best"]], ["AAA"])
        self.assertEqual(monthly.summarize(result, "2026-09")["closed"], 0)

    def test_months_compound_to_the_total(self):
        result = published()
        months = monthly.summarize(result, "2026-10")["months"]
        self.assertAlmostEqual(math.prod(1 + m["SPY"] for m in months) - 1, result["all"]["account"]["lines"][1]["total"], 4)

    def test_reports_join_the_list_and_are_never_rewritten(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder)
            for month in ("2026-09", "2026-10"):
                monthly.write(published(), month, output)
            self.assertIn("The forecast strategy returned +", Path(output, "2026-10", "index.html").read_text(encoding="utf-8"))
            listed = Path(output, "index.html").read_text(encoding="utf-8")
            self.assertLess(listed.index("2026-10/index.html"), listed.index("2026-09/index.html"))
            with self.assertRaises(FileExistsError):
                monthly.write(published(), "2026-10", output)

    def test_month_ends(self):
        self.assertEqual([str(monthly.last_day(m)) for m in ("2026-12", "2027-02")], ["2026-12-31", "2027-02-28"])


if __name__ == "__main__":
    unittest.main()
