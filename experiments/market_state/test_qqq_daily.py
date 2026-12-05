import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from experiments.market_state.qqq_daily import build
from experiments.market_state.test_daily import candles
from strategy_backtesting.market import load_csv


class QqqTransferPanelTest(unittest.TestCase):
    def test_cash_actions_and_realized_bars_use_target_date(self):
        dates = pd.bdate_range("2000-01-03", periods=100)
        qqq = candles("QQQ", dates, 1_000).assign(dividends=0., stock_splits=0.)
        spy = candles("SPY", dates, 3_000).assign(dividends=0., stock_splits=0.)
        with TemporaryDirectory() as temp:
            root = Path(temp)
            inputs, output, tape = root / "prices.parquet", root / "target.parquet", root / "qqq.csv"
            (root / "no_trade_days.csv").write_text("ticker,date,kind\n")
            pd.concat([qqq, spy]).to_parquet(inputs, index=False)
            original = build(root, output, tape)
            qqq.loc[73, ["close", "high", "dividends"]] = [124., 125., 0.74]
            pd.concat([qqq, spy]).to_parquet(inputs, index=False)
            changed = build(root, output, tape)
            bars = load_csv(tape)
        before = original[original.session == dates[73]].iloc[0]
        after = changed[changed.session == dates[73]].iloc[0]
        features = [k for k in changed if k.startswith(("own_", "ctx_", "hist_"))]
        self.assertTrue(before[features].equals(after[features]))
        self.assertEqual((after["asof"], after.dividend), (dates[72], 0.74))
        self.assertEqual((bars[73].day, bars[73].dividend), (dates[73].date(), 0.74))
        self.assertAlmostEqual(after.bar_return, np.log(124. / qqq.loc[73, "open"]))
        self.assertEqual(set(changed.symbol), {"QQQ"})


if __name__ == "__main__":
    unittest.main()
