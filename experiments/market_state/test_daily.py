import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from experiments.market_state.daily import build, daily_panel, observed


def candles(symbol, days, volume):
    i = np.arange(len(days))
    price = 100 + i / 10
    close = price * np.exp(0.005 * np.sin(i))
    return pd.DataFrame({
        "date": days, "ticker": symbol, "open": price, "close": close,
        "high": np.maximum(price, close) + 0.1, "low": np.minimum(price, close) - 0.1,
        "adj_close": close, "volume": volume,
    })


class DailyPanelTest(unittest.TestCase):
    def test_features_unchanged_by_next_candle_and_gap_resets_history(self):
        days = pd.bdate_range("2014-01-02", periods=150, name="date")
        raw = candles("A", days, 1000)
        market = observed(candles("SPY", days, 1_000_000), days)
        sample = daily_panel(observed(raw, days), market)
        i = 80
        raw.loc[i + 1, "close"] = raw.loc[i + 1, "open"] * 1.20
        revised = daily_panel(observed(raw, days), market)
        predictors = [k for k in revised if k.startswith(("own_", "ctx_", "hist_")) or k == "delta"]
        pd.testing.assert_frame_equal(sample[predictors].iloc[:i + 1], revised[predictors].iloc[:i + 1])
        self.assertAlmostEqual(revised.bar_return.iloc[i], np.log(1.2))
        self.assertEqual(revised.y.iloc[i], 2)
        gapped = daily_panel(observed(raw.drop(index=i + 1), days), market)
        self.assertTrue(np.isnan(gapped.bar_return.iloc[i]))
        self.assertTrue(gapped.hist_down.iloc[i + 1:i + 61].isna().all())
        self.assertTrue(np.isfinite(gapped.hist_down.iloc[i + 61]))

    def test_formation_and_membership_use_last_known_roster(self):
        days = pd.bdate_range("2014-01-02", "2015-12-31", name="date")
        roster = pd.DataFrame({"date": pd.to_datetime(["2014-01-01", "2014-01-01", "2015-01-08"]),
                               "ticker": ["A", "B", "B"]})
        a = candles("A", days, 2000)
        b = candles("B", days, np.where(days.year == 2014, 1000, 1e8))
        prices = pd.concat([a, b, candles("SPY", days, 1000)])
        with TemporaryDirectory() as directory:
            root = Path(directory)
            prices.to_parquet(root / "prices.parquet", index=False)
            roster.to_parquet(root / "members.parquet", index=False)
            (root / "no_trade_days.csv").write_text("ticker,date,kind\n")
            panel = build(root, root / "panel.parquet", 2015, 2015, 1)
        self.assertEqual(panel.symbol.unique().tolist(), ["A"])
        self.assertEqual(panel.session.min(), pd.Timestamp("2015-01-01"))
        # The Jan 8 target was forecast on Jan 7, before the removal record.
        self.assertEqual(panel.session.max(), pd.Timestamp("2015-01-08"))
        np.testing.assert_allclose(panel[["hist_down", "hist_keep", "hist_up"]].sum(axis=1), 1)


if __name__ == "__main__":
    unittest.main()
