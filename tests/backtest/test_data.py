from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import pandas as pd

from backtest.data import Panel, missing_sessions, nyse_sessions
from quant_research.market import Bar
from tests.optimizer import synthetic


class PanelTests(TestCase):
    def test_aligns_symbols_and_leaves_missing_bars_empty(self):
        days = synthetic.sessions(5)
        panel = Panel.from_bars({"A": [Bar(d, 1, 1, 1) for d in days],
                                 "B": [Bar(d, 2, 2, 2, 0.1) for d in days[2:]]}, days)
        self.assertEqual(panel.symbols, ["A", "B"])
        self.assertEqual(panel.open["B"].isna().tolist(), [True, True, False, False, False])
        self.assertEqual(panel.dividend["B"].tolist()[2:], [0.1] * 3)
        self.assertEqual(missing_sessions(panel, days).tolist(), [0, 0])

    def test_bar_off_the_session_calendar_is_rejected(self):
        days = synthetic.sessions(5)
        with self.assertRaisesRegex(ValueError, "not a session"):
            Panel.from_bars({"A": [Bar(d, 1, 1, 1) for d in days]}, days[1:])

    def test_loads_a_frozen_snapshot_through_its_cutoff(self):
        with TemporaryDirectory() as folder:
            days = synthetic.sessions(60)
            markets = {"AAA": synthetic.random_walk(days, 1), "BBB": synthetic.random_walk(days[10:], 2)}
            path = synthetic.snapshot(Path(folder), markets, days)
            panel = Panel.from_snapshot(path)
        self.assertEqual(panel.symbols, ["AAA", "BBB"])
        self.assertEqual(len(panel.days), 60)
        self.assertEqual(int(panel.close["BBB"].notna().sum()), 50)
        self.assertAlmostEqual(panel.close["AAA"].iloc[-1], markets["AAA"][-1].close)

    def test_nyse_calendar_skips_holidays(self):
        sessions = nyse_sessions(date(2026, 11, 23), date(2026, 11, 30))
        self.assertNotIn(pd.Timestamp("2026-11-26"), sessions)
        self.assertEqual(len(sessions), 5)
