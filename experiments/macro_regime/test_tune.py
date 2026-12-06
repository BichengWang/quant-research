"""Deterministic leakage tests for tuning and nested calibration."""

import unittest
from unittest import mock

import numpy as np
import pandas as pd

from experiments.macro_regime import tune
from experiments.macro_regime.models import calibration


def _synthetic_panel(start="1998-01-02", end="2011-12-30"):
    dates = pd.date_range(start, end, freq="W-FRI")
    rng = np.random.default_rng(7)
    x = rng.normal(size=len(dates))
    z = rng.normal(size=len(dates))
    label = ((x + 0.5 * z + rng.normal(scale=0.5, size=len(dates))) > 0).astype(float)
    return pd.DataFrame({"x": x, "z": z, "label": label}, index=dates)


class CalibrationLeakageTest(unittest.TestCase):
    def test_calibrator_and_model_never_see_test_year_rows(self):
        panel = _synthetic_panel()
        events = []

        class Recorder:
            def fit(self, X, y):
                events.append(("fit", X.index.min(), X.index.max()))
                self.prob = float(np.mean(y))
                return self

            def predict_proba(self, X):
                events.append(("predict", X.index.min(), X.index.max()))
                return np.full(len(X), self.prob)

        def spy_fit(p, y, method="auto", context=None):
            dates = pd.DatetimeIndex(context["calibration_dates"])
            events.append(("calibrate", dates.min(), dates.max(), context["test_start"]))
            return calibration.IdentityCalibrator()

        with mock.patch.object(calibration, "fit_calibrator", side_effect=spy_fit):
            frame = calibration.walk_forward_calibrated(
                panel, Recorder, ["x", "z"], label_col="label", purge_weeks=4,
                calibration_years=3, stop_year=2010)

        calibrations = [event for event in events if event[0] == "calibrate"]
        self.assertTrue(calibrations)
        for _, cal_min, cal_max, test_start in calibrations:
            self.assertLess(cal_max, test_start - pd.Timedelta(weeks=4))
            self.assertLess(cal_min, cal_max)
        for test_start in {event[3] for event in calibrations}:
            position = next(i for i, e in enumerate(events)
                            if e[0] == "calibrate" and e[3] == test_start)
            before = [e for e in events[:position] if e[0] == "fit"]
            after = [e for e in events[position + 1:] if e[0] == "fit"]
            self.assertTrue(before)
            self.assertLessEqual(before[-1][2], test_start - pd.Timedelta(weeks=4))
            if after:
                self.assertLessEqual(after[0][2], test_start - pd.Timedelta(weeks=4))
        self.assertTrue(frame.loc["2010-01-01":"2010-12-31", "p_cal"].notna().all())
        self.assertTrue(frame.loc["2011-01-01":, "p_cal"].isna().all())


class SelectionIsolationTest(unittest.TestCase):
    def _inputs(self):
        weekly = pd.date_range("1998-01-02", "2022-12-30", freq="W-FRI")
        rng = np.random.default_rng(11)
        panel = pd.DataFrame({
            "baa10y_chg_13w": rng.normal(scale=0.3, size=len(weekly)),
            "label": (rng.random(len(weekly)) > 0.5).astype(float),
            "fwd_4w_excess": rng.normal(size=len(weekly)),
            "fwd_13w_excess": rng.normal(size=len(weekly)),
        }, index=weekly)
        sessions = pd.bdate_range("1998-01-02", "2022-12-30")
        prices = pd.DataFrame({"adj_open": 100.0 * np.exp(
            np.cumsum(np.random.default_rng(3).normal(0.0003, 0.01, len(sessions))))},
            index=sessions)
        return panel, prices

    def test_post_2019_labels_cannot_change_selection_inputs(self):
        panel, prices = self._inputs()
        holdout = panel.index >= pd.Timestamp("2020-01-01")
        perturbed = panel.copy()
        perturbed.loc[holdout, ["label", "fwd_4w_excess", "fwd_13w_excess"]] *= -3.0
        perturbed.loc[holdout, "label"] = 1.0 - perturbed.loc[holdout, "label"].clip(0, 1)
        perturbed.loc[holdout, "baa10y_chg_13w"] = 99.0

        view_a = tune.selection_view(panel, 4)
        view_b = tune.selection_view(perturbed, 4)
        pd.testing.assert_frame_equal(view_a, view_b)
        self.assertTrue(view_a.loc[view_a.index >= pd.Timestamp("2020-01-01")].isna().all().all())
        self.assertTrue(np.isnan(view_a.loc["2019-12-27", "label"]))
        self.assertTrue(np.isfinite(view_a.loc["2019-11-01", "label"]))

        # Prices after 2019 are also irrelevant: the selection backtest is truncated.
        prices_b = prices.copy()
        prices_b.loc[prices_b.index >= pd.Timestamp("2020-01-01"), "adj_open"] *= 10.0
        config = tune.make_config("rule", {"rule": "credit_rule"}, ["credit"], 4,
                                  {"type": "binary", "threshold": 0.5}, calibration="none")
        dff = pd.DataFrame({"date": pd.DatetimeIndex([]), "value": []})
        first, _ = tune.evaluate_config(
            tune.Trials(), config, {"SPY": panel, "QQQ": panel},
            {"SPY": prices, "QQQ": prices}, dff, "test")
        second, _ = tune.evaluate_config(
            tune.Trials(), config, {"SPY": perturbed, "QQQ": perturbed},
            {"SPY": prices_b, "QQQ": prices_b}, dff, "test")
        for key in ("objective", "sharpe_spy", "sharpe_qqq", "log_loss", "auc_spy"):
            self.assertEqual(first[key], second[key])


if __name__ == "__main__":
    unittest.main()
