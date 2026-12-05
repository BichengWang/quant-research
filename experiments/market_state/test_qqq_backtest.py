import unittest

import numpy as np
import pandas as pd

from experiments.market_state.qqq_backtest import prepare, run


class CandleReplayTest(unittest.TestCase):
    def test_whole_share_round_trips_and_ex_date(self):
        frame = pd.DataFrame({
            "session": ["2024-01-02", "2024-01-03", "2024-01-04"],
            "asof": ["2023-12-29", "2024-01-02", "2024-01-03"],
            "expected_return": [0.001, 0.0005, np.nan],
            "open": [10, 14, 16], "close": [12, 13, 17], "dividend": [100, 0.5, 0],
        })
        bars = prepare(frame)
        result, fills, marks = run(bars, "forecast", 10, capital=101)
        self.assertEqual(fills.shares.tolist(), [10, -10])
        np.testing.assert_allclose(fills.price, [10, 12])
        self.assertAlmostEqual(result["fees"], 0.11)
        np.testing.assert_allclose(marks, [120.89] * 3)
        result, fills, marks = run(bars, "buy_hold", 10, capital=101)
        self.assertEqual(fills.shares.tolist(), [10, -10])
        self.assertEqual(result["dividends"], 5)
        np.testing.assert_allclose(marks, [120.95, 135.95, 175.865])
        baseline, _, _ = run(bars, "always_enter", 10, capital=101)
        self.assertEqual(baseline["entries"], 2)

    def test_orders_on_adjacent_hour_boundaries(self):
        tz = "America/New_York"
        start = pd.date_range("2024-01-02 10:00", periods=2, freq="h", tz=tz)
        frame = pd.DataFrame(dict(asof=start, target_open_time=start, session="2024-01-02",
                                  target_close_time=start + pd.Timedelta(hours=1), expected_return=.001,
                                  open=[10, 20], close=[11, 24], dividend=0))
        bars = prepare(frame)
        _, fills, equity = run(bars, "forecast", 0, capital=100)
        self.assertEqual(fills.shares.tolist(), [10, -10, 5, -5])
        self.assertEqual(fills.price.tolist(), [10, 11, 20, 24])
        self.assertEqual(equity.tolist(), [130])
        frame.loc[1, "asof"] += pd.Timedelta(seconds=1)
        with self.assertRaisesRegex(ValueError, "after"):
            prepare(frame)
