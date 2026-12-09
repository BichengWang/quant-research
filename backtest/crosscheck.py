"""Replay the same target weights in VectorBT, an independent engine, and compare the equity curves.

VectorBT (https://github.com/polakowo/vectorbt) trades `targetpercent` orders from one shared cash
balance at the next open, like `backtest.engine.run`. The two agree to rounding error with
fractional shares and no costs on panels without dividends. They differ where the models differ:

* VectorBT pays no dividends and charges no margin, short or cash interest;
* it sizes a target on the value before fees, where `run` first sets aside each order's fixed fee
  and divides by the proportional one, so with costs VectorBT buys slightly more and may fill partly;
* with whole shares it rounds the change in shares, where `run` rounds the target.

VectorBT's Commons Clause license restricts selling software that substantially derives from it;
this module only uses it to check results.
"""

import numpy as np
import pandas as pd

from .data import Panel
from .engine import Execution, Result


def vectorbt_replay(panel: Panel, weights: pd.DataFrame, execution: Execution = Execution(), *, start=None, end=None):
    """A `vectorbt.Portfolio` trading `weights` as `run` would: each decision at the next session's open."""
    import vectorbt as vbt

    days = panel.days
    decisions = weights.reindex(index=days, columns=panel.symbols)
    decided = decisions.notna().any(axis=1)
    orders = decisions.where(~decided, decisions.fillna(0.0), axis=0).shift(1)
    window = slice(start, end)
    earlier = decided[days < pd.Timestamp(start)] if start is not None else decided.iloc[:0]
    orders = orders.loc[window].copy()
    if earlier.any():
        orders.iloc[0] = decisions.loc[earlier[earlier].index[-1]].fillna(0.0)
    close = panel.close.ffill().loc[window]
    opens = panel.open.loc[window]
    orders = orders.where(opens.notna())
    slippage = execution.slippage / opens.fillna(close) + execution.slippage_bps / 1e4
    return vbt.Portfolio.from_orders(
        close=close, size=orders, size_type="targetpercent", direction="both", price=opens.fillna(close),
        fees=execution.fee_bps / 1e4, fixed_fees=execution.fee, slippage=slippage,
        size_granularity=None if execution.fractional else 1.0, init_cash=execution.capital,
        cash_sharing=True, group_by=True, call_seq="auto", freq="1D")


def compare(result: Result, portfolio) -> dict:
    """Largest relative gap between the two equity curves, and each engine's final equity and order count."""
    theirs = portfolio.value().reindex(result.equity.index)
    gap = (result.equity / theirs - 1).abs()
    return {"max_relative_gap": float(gap.max()), "day_of_max_gap": gap.idxmax().date(),
            "final_equity": float(result.equity.iloc[-1]), "vectorbt_final_equity": float(theirs.iloc[-1]),
            "orders": len(result.trades), "vectorbt_orders": int(np.sum(portfolio.orders.count())),
            "equity_correlation": float(np.corrcoef(result.equity, theirs)[0, 1])}
