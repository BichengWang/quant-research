import unittest

import numpy as np
import pandas as pd

from experiments.market_state.evaluate import CLASSES, economics, metrics, split_move


class ForecastEvaluationTest(unittest.TestCase):
    def test_restoring_training_sign_preserves_move_loss(self):
        frame = pd.DataFrame({
            "y": [0, 1, 2, 2], "session": pd.date_range("2020-01-01", periods=4),
            "down": [.4, .2, .3, .1], "keep": [.4, .5, .2, .7], "up": [.2, .3, .5, .2],
        })
        original = metrics(frame)
        frame[CLASSES] = split_move(1 - frame.keep, 0.55)
        fixed = metrics(frame)
        self.assertAlmostEqual(original["move_loss"], fixed["move_loss"])
        self.assertAlmostEqual(fixed["log_loss"], fixed["move_loss"] + 0.75 * fixed["side_loss"])

    def test_equity_averages_parallel_slots_and_compounds_sequential_bars(self):
        day = pd.Timestamp("2021-01-04")
        rows = pd.DataFrame({
            "session": [day] * 3, "bar_time": [day, day, day + pd.Timedelta(hours=1)],
            "expected_return": [.1, .1, .1], "bar_return": np.log1p([.1, -.1, .2]),
        })
        result = economics(rows, slots=2, cost_bps=5)
        self.assertAlmostEqual(result["net_return"], (1 - .0005) * (1 + (.2 - .0005) / 2) - 1)
