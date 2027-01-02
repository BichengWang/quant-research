"""Offline tests for the index-timing rules and evidence tables."""

import math
import unittest
from itertools import pairwise

from experiments.index_timing import evidence, rsi_lookback, rules
from experiments.index_timing.data import date_of

SPX = next(index for index in rules.INDICES if index["symbol"] == "SPX")


def context_of(closes, days=None, instrument=SPX):
    days = list(range(len(closes))) if days is None else days
    return rules.context_of(instrument, {"days": days, "closes": closes}, {})


class Regime(unittest.TestCase):
    def test_hysteresis_holds_between_the_one_percent_bands(self):
        closes = [100.0] * 200 + [98.0, 100.0, 99.5, 101.5, 100.0, 99.2, 98.0]
        series = rules.timing_series(SPX, context_of(closes), rules.RULES)
        self.assertEqual(series["regime"][199:],
                         ["normal", "risk", "risk", "risk", "normal", "normal", "normal", "risk"])
        self.assertLess(series["trend"][200], -0.01)
        self.assertLess(abs(series["trend"][201]), 0.01)
        self.assertLess(abs(series["trend"][202]), 0.01)
        self.assertGreater(series["trend"][203], 0.01)
        self.assertLess(abs(series["trend"][205]), 0.01)
        self.assertLess(series["trend"][206], -0.01)

    def test_first_computable_session_takes_the_sign_below_the_band(self):
        closes = [100.0] * 199 + [99.5]
        series = rules.timing_series(SPX, context_of(closes), rules.RULES)
        self.assertLess(series["trend"][199], 0)
        self.assertGreater(series["trend"][199], -0.01)
        self.assertEqual(series["regime"][199], "risk")


class FirstDip(unittest.TestCase):
    def test_deeper_dip_without_a_new_high_does_not_rearm(self):
        base = [100.0] * 252
        first = rules.timing_series(SPX, context_of(base + [94.0]), rules.RULES)
        self.assertEqual(first["touch"], 252)
        deeper = rules.timing_series(SPX, context_of(base + [94.0, 92.0]), rules.RULES)
        self.assertEqual(deeper["touch"], 252)
        self.assertTrue(deeper["conditions"]["firstDip"][253])
        rearmed = rules.timing_series(SPX, context_of(base + [94.0, 92.0, 100.0]), rules.RULES)
        self.assertEqual(rearmed["touch"], 252)
        second = rules.timing_series(SPX, context_of(base + [94.0, 92.0, 100.0, 95.0]), rules.RULES)
        self.assertEqual(second["touch"], 255)
        self.assertTrue(second["conditions"]["firstDip"][255])


class WeeklyTd(unittest.TestCase):
    def test_weekly_count_reads_only_past_closes(self):
        days = [4 + week * 7 + offset for week in range(8) for offset in range(5)]
        closes = [100.0 - 10 * week - offset for week in range(8) for offset in range(5)]
        counts = rules.weekly_setup_counts(days, closes)
        self.assertEqual(counts[:20], [None] * 20)
        self.assertEqual(counts[20:25], [-1, -1, -1, -1, -1])
        self.assertEqual(counts[25], -2)
        self.assertEqual(rules.weekly_setup_counts(days[:26], closes[:26]), counts[:26])
        changed = list(closes)
        for index in range(26, len(changed)):
            changed[index] = 1000.0
        self.assertEqual(rules.weekly_setup_counts(days, changed)[:26], counts[:26])


class Rsi(unittest.TestCase):
    def test_matches_hand_computed_wilder_value(self):
        closes = [10.0, 11.0, 10.0, 12.0]
        expected = rsi_lookback.wilder(closes, 2)
        self.assertEqual(expected[:2], [None, None])
        self.assertAlmostEqual(expected[2], 50.0)
        self.assertAlmostEqual(expected[3], 100 - 100 / (1 + 1.25 / 0.25))
        series = context_of(closes)
        values = [rules.RULES["rsi2"]["value"](series, at) for at in range(4)]
        self.assertEqual(values[:2], [None, None])
        self.assertAlmostEqual(values[2], 50.0)
        self.assertAlmostEqual(values[3], expected[3])


class EvidenceEntries(unittest.TestCase):
    def test_entries_never_overlap_within_a_horizon(self):
        starts = [1, 2, 4, 10, 25, 30, 40, 45]
        changes = [0.01] * 50
        for horizon in evidence.HORIZONS:
            kept = evidence.entry_starts(starts, changes, horizon)
            self.assertTrue(kept)
            for previous, current in pairwise(kept):
                self.assertGreaterEqual(current - previous, horizon)
        self.assertEqual(evidence.entry_starts(starts, changes, 21), [1, 25])
        changes[25] = None
        self.assertEqual(evidence.entry_starts(starts, changes, 21), [1, 30])

    def test_table_entries_use_non_overlapping_starts(self):
        dates = [date_of(day) for day in range(400)]
        closes = [100.0 + 0.1 * day for day in range(400)]
        returns = [float("nan")] + [math.log(closes[day] / closes[day - 1]) for day in range(1, 400)]
        state = ["normal" if (day // 10) % 2 == 0 else "risk" for day in range(400)]
        rows = evidence.table(dates, closes, returns, state, ["normal", "risk"], dates[0])
        starts = list(range(0, 400, 20))
        for horizon in evidence.HORIZONS:
            changes = [None] * 400
            for at in range(400 - horizon):
                changes[at] = closes[at + horizon] / closes[at] - 1
            expected = evidence.entry_starts(starts, changes, horizon)
            self.assertEqual(rows["normal"]["entries"][f"h{horizon}"]["n"], len(expected))


if __name__ == "__main__":
    unittest.main()
