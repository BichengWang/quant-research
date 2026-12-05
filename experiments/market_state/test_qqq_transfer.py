import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
import pandas as pd

from experiments.market_state.qqq_transfer import execution_panel, transfer


class QqqTransferTest(unittest.TestCase):
    def test_vintage_never_fits_on_target(self):
        source = pd.DataFrame({"symbol": "SPY", "session": pd.to_datetime(["2021-01-04"]),
                               "own_x": 1, "ctx_x": 2})
        target = source.assign(symbol="QQQ", session=pd.to_datetime(["2022-01-03"]))
        fake = pd.DataFrame({"model": ["prior", "boost_move"]})
        with patch("experiments.market_state.qqq_transfer.forecast_year", return_value=fake) as fit:
            rows, _, _ = transfer(source, target, "hourly", 2022, 2022)
        self.assertIs(fit.call_args.args[0], source)
        self.assertEqual(fit.call_args.args[1], 2021)
        self.assertEqual(fit.call_args.kwargs["targets"].symbol.tolist(), ["QQQ"])
        self.assertEqual(rows.vintage.tolist(), [2021, 2021])
        with self.assertRaisesRegex(ValueError, "only in the test"):
            transfer(target, target, "hourly", 2022, 2022)

    def test_execution_keeps_unscored_sessions_and_matches_price_move(self):
        days = pd.date_range("2021-03-01", periods=3)
        tape = pd.DataFrame({"day": days, "open": 10, "high": 12, "low": 8, "close": 11,
                             "volume": 100, "dividend": [0, 0.05, 0]})
        forecast = pd.DataFrame({"bar_time": [days[1]], "expected_return": 0.01,
                                 "bar_return": np.log(1.1)})
        target = pd.DataFrame({"bar_time": [days[1]], "asof": [days[0]]})
        with TemporaryDirectory() as folder:
            path = Path(folder) / "daily.csv"
            tape.to_csv(path, index=False)
            events = execution_panel(forecast, target, path, None, days[0], days[-1])
            self.assertEqual(events.eligible.tolist(), [False, True, False])
            self.assertEqual(events.dividend.tolist(), [0, 0.05, 0])
            with self.assertRaises(AssertionError):
                execution_panel(forecast.assign(bar_return=0), target, path, None, days[0], days[-1])
