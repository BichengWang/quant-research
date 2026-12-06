"""Deterministic tests for look-ahead, purge and execution accounting."""

import os
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.macro_regime import backtest, features, store

SYMBOLS = ["SPY", "QQQ", "RSP", "IWM", "HYG", "IEF", "HG=F", "GC=F", "CL=F", "^VIX", "^VIX3M",
           *features.SECTOR_ETFS]
DAILY = ["BAA10Y", "HYOAS", "VIXCLS", "T10Y3M", "T10Y2Y", "DFF", "PUTCALL_EQUITY"]
WEEKLY = ["ICSA", "CCSA", "WEI", "NFCI"]
MONTHLY = ["UNRATE", "SAHMREALTIME", "PERMIT", "HOUST", "CPIAUCSL", "PPIACO", "RSAFS",
           "TOTALSA", "UMCSENT", "INDPRO"]


def _bars(sessions, seed):
    rng = np.random.default_rng(seed)
    close = 100.0 * np.exp(np.cumsum(rng.normal(0.0002, 0.008, len(sessions))))
    return pd.DataFrame({
        "date": sessions, "open": close * 0.999, "high": close * 1.01, "low": close * 0.99,
        "close": close, "adj_close": close, "volume": 1e6,
    })


def _series(dates, values, lag_days):
    return pd.DataFrame({
        "date": pd.to_datetime(dates), "value": np.asarray(values, dtype=float),
        "available": pd.to_datetime(dates) + pd.Timedelta(days=lag_days),
    })


def make_fixture(root):
    os.environ["MACRO_REGIME_DATA"] = str(root)
    sessions = pd.bdate_range("2016-01-01", "2022-12-30")
    for i, symbol in enumerate(SYMBOLS):
        store.write_prices(features.price_key(symbol), _bars(sessions, i), replace=True)

    n = np.arange(len(sessions))
    for i, source_id in enumerate(DAILY):
        store.append_series(source_id, _series(sessions, 1.0 + 0.1 * np.sin(n / 30 + i), 1))
    weekly = pd.date_range("2015-01-02", "2022-12-30", freq="W-FRI")
    m = np.arange(len(weekly))
    for i, source_id in enumerate(WEEKLY):
        store.append_series(source_id, _series(weekly, 2.0 + np.cos(m / 20 + i), 2))
    store.append_series("NAAIM", _series(weekly, 50.0 + 20 * np.sin(m / 25), 1))
    monthly = pd.date_range("2015-01-01", "2022-12-01", freq="MS")
    k = np.arange(len(monthly))
    for i, source_id in enumerate(MONTHLY):
        store.append_series(source_id, _series(monthly, 100.0 + k + 3 * np.sin(k / 7 + i), 25))
    tuesday = pd.date_range("2015-01-06", "2022-12-27", freq="W-TUE")
    j = np.arange(len(tuesday))
    for side in ("ES", "NQ"):
        store.append_series(f"COT_{side}_NONCOMM_NET",
                            _series(tuesday, 1000.0 + 200 * np.sin(j / 9), 4))
        store.append_series(f"COT_{side}_OI", _series(tuesday, 2_000_000.0 + 1000 * np.cos(j / 9), 4))


class FixtureTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.previous = os.environ.get("MACRO_REGIME_DATA")
        make_fixture(self.root)

    def tearDown(self):
        if self.previous is None:
            os.environ.pop("MACRO_REGIME_DATA", None)
        else:
            os.environ["MACRO_REGIME_DATA"] = self.previous
        self.tmp.cleanup()

    def test_feature_available_before_use(self):
        path = self.root / "series" / "SAHMREALTIME.csv"
        path.unlink()
        available = pd.date_range("2020-01-01", "2022-12-01", freq="MS")
        store.append_series("SAHMREALTIME", _series(available, np.arange(len(available)), 31))
        panel = features.build_features("SPY")
        # 2020-02-14 sees the observation dated 2020-01-01 (available 2020-02-01); the
        # 2020-02-01 observation is not published until 2020-03-03.
        self.assertEqual(panel.loc[pd.Timestamp("2020-02-14"), "sahm"], 0.0)
        self.assertEqual(panel.loc[pd.Timestamp("2020-03-06"), "sahm"], 1.0)

    def test_stale_daily_series_is_not_carried_across_a_gap(self):
        path = self.root / "series" / "PUTCALL_EQUITY.csv"
        path.unlink()
        days = pd.bdate_range("2019-01-02", "2020-01-31")
        store.append_series("PUTCALL_EQUITY", _series(days, np.linspace(0.6, 0.8, len(days)), 1))
        panel = features.build_features("SPY")
        self.assertTrue(np.isfinite(panel.loc[pd.Timestamp("2020-01-17"), "putcall_10d"]))
        self.assertTrue(np.isnan(panel.loc[pd.Timestamp("2020-06-05"), "putcall_10d"]))

    def test_appending_the_future_leaves_past_features_unchanged(self):
        panel = features.build_features("SPY")
        last_series = store.read_series("BAA10Y").date.iloc[-1]
        last_bar = store.read_prices("SPY").date.iloc[-1]
        store.append_series("BAA10Y", _series([last_series + pd.Timedelta(days=5)], [9.9], 6))
        next_bar = _bars([last_bar + pd.Timedelta(days=4)], 99)
        store.write_prices("SPY", next_bar)
        rebuilt = features.build_features("SPY")
        common = panel.index.intersection(rebuilt.index)
        for column in ("baa10y", "baa10y_chg_13w", "sahm", "tech_sma200_dist",
                       "tech_td_setup", "tech_dd_52w", "tech_ret_4w"):
            pd.testing.assert_series_equal(panel.loc[common, column], rebuilt.loc[common, column],
                                           check_names=False)


class FoldsTest(unittest.TestCase):
    def test_purge_gap_and_expanding_window(self):
        dates = pd.date_range("1998-01-02", "2021-12-31", freq="W-FRI")
        folds = list(backtest.folds(dates))
        self.assertEqual(folds[0][0], 2005)
        for _, train_idx, test_idx in folds:
            self.assertEqual(train_idx[0], 0)
            gap = dates[test_idx.min()] - dates[train_idx.max()]
            self.assertGreaterEqual(gap, pd.Timedelta(weeks=4))
            self.assertEqual(train_idx.max(), test_idx.min() - backtest.PURGE_WEEKS - 1)
            self.assertGreaterEqual((dates[train_idx.max()] - dates[0]).days, 5 * 365)

    def test_walk_forward_fits_before_the_purged_gap(self):
        dates = pd.date_range("1998-01-02", "2021-12-31", freq="W-FRI")
        panel = pd.DataFrame(0.0, index=dates, columns=features.feature_columns())
        panel["label"] = np.arange(len(dates)) % 2
        seen = []

        class Recorder:
            def fit(self, X, y):
                seen.append(X.index.max())
                self.p = float(np.mean(y))
                return self

            def predict_proba(self, X):
                return np.full(len(X), self.p)

        predictions = backtest.walk_forward(panel, Recorder)
        folds = list(backtest.folds(dates))
        self.assertEqual(len(seen), len(folds))
        for fitted_through, (_, _, test_idx) in zip(seen, folds):
            self.assertLessEqual(fitted_through, dates[test_idx.min()] - pd.Timedelta(weeks=4))
        self.assertGreater(predictions.notna().sum(), 100)
        self.assertTrue(predictions.loc["2005-01-01":].notna().all())


class BacktestTest(unittest.TestCase):
    def setUp(self):
        dates = pd.to_datetime(["2020-01-06", "2020-01-07", "2020-01-08", "2020-01-09",
                                "2020-01-10", "2020-01-13", "2020-01-14", "2020-01-15",
                                "2020-01-16", "2020-01-17", "2020-01-20"])
        opens = np.array([100.0, 101, 102, 103, 104, 105, 106, 107, 108, 109, 110])
        self.prices = pd.DataFrame({"adj_open": opens}, index=dates)
        self.signals = pd.Series([1.0, 0.0], index=pd.to_datetime(["2020-01-10", "2020-01-17"]))
        self.dff = pd.DataFrame({"date": dates, "value": 25.2})

    def test_signal_friday_fills_next_open(self):
        sim = backtest.simulate(self.prices, self.signals, self.dff)
        friday = pd.Timestamp("2020-01-10")
        monday = pd.Timestamp("2020-01-13")
        self.assertNotIn(friday, sim.index)
        self.assertAlmostEqual(sim.loc[monday, "equity"], 0.9998)  # 2 bp entry only
        # the Friday-close decision earns nothing from Friday's close through Monday's open
        self.assertAlmostEqual(sim.loc[monday, "equity"], 1.0 - 0.0002)
        self.assertTrue((sim.loc[:pd.Timestamp("2020-01-17"), "position"] == 1.0).all())

    def test_cost_and_cash_accounting(self):
        sim = backtest.simulate(self.prices, self.signals, self.dff)
        entry, exit_ = pd.Timestamp("2020-01-13"), pd.Timestamp("2020-01-20")
        expected = (1 - 0.0002) * (110.0 / 105.0) * (1 - 0.0002)
        self.assertAlmostEqual(sim.loc[exit_, "equity"], expected)
        self.assertAlmostEqual(sim.loc[entry, "traded"], 1.0)
        self.assertAlmostEqual(sim.loc[exit_, "traded"], 1.0)
        # cash earns DFF/252 while invested only the equity return matters; after exit cash accrues
        self.assertAlmostEqual(sim.loc[entry, "cash"], 25.2 / 100 / 252)

    def test_exit_earns_market_until_next_open_then_cash(self):
        sim = backtest.simulate(self.prices, self.signals, self.dff)
        prices = pd.concat([self.prices, pd.DataFrame({"adj_open": [111.0]},
                                                       index=pd.DatetimeIndex(["2020-01-21"]))])
        dff = pd.DataFrame({"date": prices.index, "value": 25.2})
        extended = backtest.simulate(prices, self.signals, dff)
        base = sim.loc[pd.Timestamp("2020-01-20"), "equity"]
        # position is 0 from the 2020-01-20 open, so the next period only earns cash
        self.assertAlmostEqual(extended.loc[pd.Timestamp("2020-01-21"), "equity"],
                               base * (1 + 25.2 / 100 / 252))


if __name__ == "__main__":
    unittest.main()
