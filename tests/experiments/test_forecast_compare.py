"""Offline checks of fixed clocks, blind selection and paired prompt comparisons."""

import hashlib
import io
import json
import math
import tempfile
import unittest
from contextlib import redirect_stdout
from dataclasses import replace
from datetime import date
from pathlib import Path
from unittest.mock import patch

from experiments.altair_tradingagents.study import Series
from experiments.forecast_evaluation import compare, evaluate, skill
from experiments.forecast_evaluation.forecasts import Closes, parse_index
from quant_research.market import Bar
from tests.experiments.test_forecast_evaluation import index, weekdays


def decision(i=0, **extra):
    return {"cell": f"AAA/run-{i}", "version": "K0", "ticker": "AAA", "date": "2026-10-01",
            "made": "2026-10-01T12:00:00", "model": "m", "rating": "Buy", "price": 100, "target": 110,
            "confidence": "Medium", "horizon_text": "6 weeks", "llm_calls": 18, "tokens_in": 1,
            "tokens_out": 1, "seconds": 1.0, "error": None, **extra}


class Compare(unittest.TestCase):
    def setUp(self):
        self.days = weekdays(65)
        self.end = date.fromordinal(self.days[-1])
        self.closes = {t: Closes(self.days, [100 * g ** k for k in range(65)])
                       for t, g in {"AAA": 1.001, "BBB": 0.999, "CCC": 1, "SPY": 1, "QQQ": 1, "SOXX": 1}.items()}
        self.forecasts = parse_index(index({"day": "20261001", "horizon": "n/a"},
                                           {"day": "20261001", "ticker": "BBB", "horizon": "10 years"}))

    def test_marks_replace_missing_and_stated_horizons(self):
        result = compare.marks(self.forecasts, self.closes, self.end, [21, 42])
        self.assertEqual([m["scorecard"][0]["count"] for m in result], [2, 2])
        self.assertEqual([len(m["scorecard"]) for m in result], [6, 6])
        fixed = [replace(f, horizon=("sessions", 21)) for f in self.forecasts]
        self.assertEqual(result[0]["scorecard"], evaluate.scorecard(compare.at_mark(fixed, self.closes, self.end, 21)))

    def test_cells_are_blind_stable_and_limited_per_ticker_and_model(self):
        forecasts = [replace(f, model=m, url=f.url.replace("model-", f"{m}-").replace("120000", f"12000{k}"))
                     for f in self.forecasts for m in ("a", "b") for k in range(2)]
        missing = replace(forecasts[0], ticker="CCC", url="CCC/missing/complete_report/")
        with tempfile.TemporaryDirectory() as folder:
            runs = Path(folder)
            for f in forecasts:
                path = runs / f.url.removesuffix("/complete_report/") / "5_portfolio/decision.md"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
            (runs / "CCC/unindexed/5_portfolio").mkdir(parents=True)
            (runs / "CCC/unindexed/5_portfolio/decision.md").touch()
            selected = compare.cells(forecasts + [missing], self.closes, self.end, runs, ["b", "a"], 9, "seed")
            self.assertEqual(selected, compare.cells(list(reversed(forecasts)) + [missing], self.closes, self.end, runs, ["b", "a"], 9, "seed"))
            order = sorted({f.url.removesuffix("/complete_report/") for f in forecasts},
                           key=lambda cell: hashlib.sha256(f"seed|{cell}".encode()).hexdigest())
            expected = []
            for model in ("b", "a"):
                seen = set()
                for cell in order:
                    ticker = cell.split("/")[0]
                    if f"_{model}-" in cell and ticker not in seen:
                        expected.append(cell)
                        seen.add(ticker)
            self.assertEqual(selected, expected)
            self.assertEqual(len(selected), 4)
            with patch.object(evaluate, "load_through", return_value=(forecasts + [missing], self.closes, {})), redirect_stdout(io.StringIO()) as out:
                with patch("sys.argv", ["compare", "cells", "--runs", folder, "--since", "2026-10-01", "--until", "2026-10-01",
                                        "--models", "b,a", "--per-model", "9", "--seed", "seed"]):
                    compare.main()
            self.assertEqual(out.getvalue().splitlines(), selected)
            self.assertEqual(len(compare.cells(forecasts, self.closes, self.end, runs, ["b", "a"], 1, "seed")), 2)

    def test_track_record_uses_the_42nd_session_and_keeps_open_ratings_without_a_result(self):
        forecasts = [replace(self.forecasts[1], day=self.days[1], made=self.days[1]), self.forecasts[0],
                     replace(self.forecasts[0], day=self.days[40], made=self.days[40], url="AAA/open/complete_report/"),
                     replace(self.forecasts[0], rating=None), replace(self.forecasts[0], ticker="SPY")]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "track.json")
            compare.write_track_record(path, forecasts, self.closes, self.end, 42)
            result = json.loads(path.read_text())
            self.assertEqual((result["sessions"], result["through"]), (42, str(self.end)))
            self.assertEqual([(r["ticker"], r["end_date"]) for r in result["rows"]], [
                ("AAA", str(date.fromordinal(self.days[42]))), ("BBB", str(date.fromordinal(self.days[43]))), ("AAA", None)])
            self.assertEqual([r["adjusted"] is None for r in result["rows"]], [False, False, True])
            series = {t: Series([Bar(date.fromordinal(d), c, c, c) for d, c in zip(v.days, v.closes)]) for t, v in self.closes.items()}
            before = evaluate.evaluate(forecasts, self.closes, series, self.end)
            with patch.object(evaluate, "load_through", return_value=(forecasts, self.closes, series)) as load, redirect_stdout(io.StringIO()):
                with patch("sys.argv", ["evaluate", "--output", str(Path(folder, "latest.json")), "--track-record", str(path)]):
                    evaluate.main()
            load.assert_called_once()
            after = json.loads(Path(folder, "latest.json").read_text())
            before.pop("generated"), after.pop("generated")
            self.assertEqual(before, after)

    def test_hand_computed_change_and_ticker_clustered_error(self):
        control = [decision(i, ticker=t, rating=r) for i, (t, r) in enumerate(zip(
            ["AAA", "AAA", "BBB", "CCC", "DDD", "EEE"], ["Sell", "Sell", "Sell", "Buy", "Hold", "Hold"]))]
        version = [{**r, "rating": rating} for r, rating in zip(control, ["Sell", "Hold", "Buy", "Sell", "Sell", "Hold"])]
        outcomes = {r["cell"]: a for r, a in zip(control, [-0.14, -0.10, -0.06, -0.02, 0.02, 0.06])}
        result = compare.paired(compare.pair_rows(control, version), outcomes)
        self.assertEqual((result["pairs"], result["settled"], result["changed_side"], result["tickers"]), (6, 6, 4, 5))
        self.assertAlmostEqual(result["change"], -1 / 30)
        # Cluster influences are [1, -1, -1, -4, 5] / 900.
        self.assertAlmostEqual(result["se"], math.sqrt(55) / 900)
        self.assertAlmostEqual(result["p"], skill.p_value(-30 / math.sqrt(55), 4) / 2)
        gain = compare.paired(compare.pair_rows(control, version), {cell: -a for cell, a in outcomes.items()})
        self.assertAlmostEqual(gain["p"], 1 - result["p"])
        self.assertEqual(compare.paired(compare.pair_rows(control, version), dict.fromkeys(outcomes, -0.04))["change"], 0)
        version[0]["error"], version[1]["rating"] = "failed", None
        result = compare.paired(compare.pair_rows(control, version), outcomes)
        self.assertEqual((result["settled"], result["scored"]), (6, 4))

    def test_last_row_wins_and_forward_pairing_uses_control_outcome(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "decisions.jsonl")
            path.write_text("\n".join(json.dumps(r) for r in [decision(rating="Sell"), decision()]))
            control = compare.read_decisions(path)
        self.assertEqual([r["rating"] for r in control], ["Buy"])
        version = [decision(cell="AAA/other", rating="Sell", price=None, made="2027-01-01T12:00:00")]
        result = compare.report(control, version, self.closes, self.end, [21, 42])
        self.assertEqual([r["settled"] for r in result["marks"]], [1, 1])
        self.assertEqual([r["changed_side"] for r in result["marks"]], [1, 1])
        self.assertEqual(compare.pair_rows(control, [decision(ticker="BBB", cell="other")]), [])
        self.assertEqual(len(compare.pair_rows([*control, decision(1)], [decision(), decision(cell="other")])), 1)
        self.assertIsNone(compare.report([], [], self.closes, self.end, [42])["marks"][0]["change"])

    def test_report_cli_prints_json_and_rule_lines(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "decisions.jsonl")
            path.write_text(json.dumps(decision()) + "\n")
            for flags in (["--json"], []):
                with patch.object(evaluate, "load_market", return_value=(self.closes, {})), redirect_stdout(io.StringIO()) as out:
                    with patch("sys.argv", ["compare", "report", "--control", str(path), "--version", str(path), "--sessions", "21,42", *flags]):
                        compare.main()
                if flags:
                    self.assertEqual([r["settled"] for r in json.loads(out.getvalue())["marks"]], [1, 1])
                else:
                    self.assertEqual([line.split(":")[0] for line in out.getvalue().splitlines() if line.startswith("RULE")],
                                     ["RULE horizon", "RULE two-sided", "RULE no-harm"])

    def test_rule_boundaries_and_horizon_units(self):
        def check(control, version, change=0, p=0.5):
            return compare.rules(compare.summary(control), compare.summary(version), {"change": change, "p": p})

        rows = [decision(i, rating="Buy" if i < 6 else "Hold") for i in range(10)]
        self.assertTrue(check(rows, rows)["two-sided"]["pass"])  # exactly 0.60, including Hold
        before = [decision(i, rating="Buy" if i < 16 else "Sell") for i in range(20)]
        after = [decision(i, rating="Buy" if i < 13 else "Sell") for i in range(20)]
        self.assertTrue(check(before, after)["two-sided"]["pass"])  # exactly 0.15 improvement
        self.assertFalse(check(after, before)["two-sided"]["pass"])
        for text, inside in [("20 sessions", 1), ("3 months", 1), ("28 days", 1), ("93 days", 1), ("94 days", 0), ("", 0)]:
            self.assertEqual(compare.summary([decision(horizon_text=text)])["horizon_inside"], inside)
        rows = [decision(i) for i in range(32)]
        rows[0]["error"] = "failed"
        self.assertTrue(check(rows, rows)["horizon"]["pass"])
        self.assertTrue(check(rows, rows[:1])["horizon"]["pass"])
        rows[1]["horizon_text"] = "earnings"
        self.assertFalse(check(rows, rows)["horizon"]["pass"])
        self.assertTrue(check(rows, rows[:2] + [decision()] * 62)["horizon"]["pass"])
        for change, p, passed in [(-0.1, 0.049, False), (-0.1, 0.05, True), (0.1, 0.99, True), (None, None, None)]:
            self.assertEqual(check(rows, rows, change, p)["no-harm"]["pass"], passed)


if __name__ == "__main__":
    unittest.main()
