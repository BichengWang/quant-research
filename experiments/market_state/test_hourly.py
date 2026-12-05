import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
import pandas as pd

from experiments.market_state.hourly import HOUR, ZONE, aggregate_minutes, execution_bars, make_panel, regular_slots


class HourlyPanelTest(unittest.TestCase):
    def test_execution_requires_both_boundary_minutes(self):
        # A half-day with a late opening print for 10:00 and zero volume at 12:59.
        slots = pd.date_range("2020-11-27 09:00", periods=4, freq="h", tz=ZONE)
        ticks = pd.date_range("2020-11-27 09:00", "2020-11-27 13:30", freq="min", tz=ZONE)
        minutes = pd.DataFrame({"open": 15.0, "high": 16.0, "low": 14.0,
                                "close": 15.5, "volume": 100}, index=ticks)
        minutes.loc[slots[0], "open"] = 14.0
        minutes.loc[slots[3] + pd.Timedelta(minutes=59), "volume"] = 0
        bars = execution_bars(aggregate_minutes(minutes.drop(slots[1]), slots))
        self.assertEqual(bars.target_open_time.to_list(), [slots[0] + HOUR / 2, slots[2]])
        self.assertEqual(bars.target_close_time.to_list(), [slots[1], slots[3]])
        self.assertEqual(bars.observed_minutes.to_list(), [30, 60])
        self.assertEqual(bars.volume.to_list(), [3000, 6000])
        self.assertEqual(bars.open.iloc[0], 15.0)

    def test_target_edits_preserve_forecast_and_early_close_ends_session(self):
        with TemporaryDirectory() as location:
            folder = Path(location)
            schedule = {"holidays": ["7/4/2019"], "earlyCloses": {"7/3/2019": "13:00:00"}}
            (folder / "market-hours-database.json").write_text(json.dumps({
                "entries": {"Equity-usa-[*]": schedule},
            }))
            slots = regular_slots(folder, pd.Timestamp("2019-01-02"), pd.Timestamp("2019-07-05"))
            returns = np.sin(np.arange(len(slots))) / 100
            frame = pd.DataFrame({
                "open": 100, "high": 102, "low": 98, "close": 100 * np.exp(returns), "volume": 10_000,
            }, index=slots)
            with patch("experiments.market_state.hourly.read_bars", return_value=frame):
                baseline = make_panel(folder)
                target = pd.Timestamp("2019-07-03 12:00", tz=ZONE)
                frame.loc[target:, "close"] = 101.9
                frame.loc[target:, "volume"] *= 2
                perturbed = make_panel(folder)
        self.assertEqual(baseline.loc[baseline.session == "2019-07-03", "target_open_time"].to_list(),
                         [target - HOUR, target])
        self.assertFalse((baseline.session == "2019-07-04").any())
        self.assertTrue(baseline["asof"].eq(baseline.target_open_time).all())
        self.assertTrue((baseline.target_close_time - baseline.target_open_time).eq(HOUR).all())
        self.assertTrue(baseline.target_open_time.dt.hour.between(11, 15).all())
        known = [c for c in baseline if c.startswith(("own_", "ctx_", "hist_")) or c == "delta"]
        pd.testing.assert_frame_equal(baseline.loc[baseline.target_open_time <= target, known],
                                      perturbed.loc[perturbed.target_open_time <= target, known])
        updated = perturbed.loc[perturbed.target_open_time == target].iloc[0]
        self.assertEqual(updated.y, 2)
        self.assertAlmostEqual(updated.bar_return, np.log(101.9 / 100))
        prior_slot = returns[(slots < target) & (slots.hour == target.hour)][-60:]
        expected = ((prior_slot > updated.delta).sum() + 1) / 63
        self.assertAlmostEqual(updated.hist_up, expected)


if __name__ == "__main__":
    unittest.main()
