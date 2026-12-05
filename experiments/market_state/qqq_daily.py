"""Build the QQQ transfer panel and execution bars from the same archived equity release."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .daily import daily_panel, file_digest, observed, read_trades


def build(source, output, bars_output):
    prices, no_trade = source / "prices.parquet", source / "no_trade_days.csv"
    excluded = pd.MultiIndex.from_frame(pd.read_csv(no_trade, usecols=["ticker", "date"],
                                                    parse_dates=["date"])[["ticker", "date"]])
    bars = read_trades(prices, [("ticker", "in", ["QQQ", "SPY"])], excluded,
                       extra_columns=("dividends", "stock_splits"))
    qqq = bars.loc[bars.ticker == "QQQ"].sort_values("date")
    spy = bars.loc[bars.ticker == "SPY"].sort_values("date")
    if qqq.empty or spy.empty:
        raise ValueError("the source must contain both QQQ and SPY")
    calendar = pd.DatetimeIndex(spy.loc[spy.date >= qqq.date.min(), "date"], name="date")
    if len(calendar) < 61:
        raise ValueError("insufficient SPY history for the rolling 60-session beta")
    if not qqq.date.isin(calendar).all():
        raise ValueError("QQQ has bars outside the observed SPY calendar")

    # Execution OHLC already uses a common split basis. Keep provider events separately.
    tape = qqq.rename(columns={"date": "day", "adj_close": "adjusted_close", "dividends": "dividend"})
    tape = tape[["day", "open", "high", "low", "close", "volume", "adjusted_close", "dividend", "stock_splits"]]
    price_fields = tape[["open", "high", "low", "close", "volume", "adjusted_close"]]
    actions = tape[["dividend", "stock_splits"]]
    if (not np.isfinite(price_fields).all().all() or (price_fields <= 0).any().any()
            or (tape.high < tape[["open", "close"]].max(axis=1)).any()
            or (tape.low > tape[["open", "close"]].min(axis=1)).any()
            or not np.isfinite(actions).all().all() or (actions < 0).any().any()):
        raise ValueError("invalid QQQ execution bars or corporate actions")

    # The identical stock-study feature builder sees QQQ only as an observation sequence.
    panel = daily_panel(observed(qqq, calendar), observed(spy, calendar)).reset_index(drop=True)
    panel["symbol"] = "QQQ"
    decision_columns = [c for c in panel if c.startswith(("own_", "ctx_", "hist_"))]
    ready = np.isfinite(panel[decision_columns]).all(axis=1) & panel.delta.gt(0)
    panel = panel.loc[ready & panel.bar_return.notna()].copy()
    # Join realized OHLCV/actions by target session. Model inputs use only own_/ctx_ columns.
    panel = panel.merge(tape.drop(columns="open").rename(columns={"day": "session"}),
                        on="session", validate="one_to_one")
    if panel.empty:
        raise ValueError("no QQQ targets with complete decision-time features")
    output.parent.mkdir(parents=True, exist_ok=True)
    bars_output.parent.mkdir(parents=True, exist_ok=True)
    panel.to_parquet(output, index=False)
    tape.to_csv(bars_output, index=False, date_format="%Y-%m-%d")
    metadata = {
        "source_sha256": {p.name: file_digest(p) for p in (prices, no_trade)},
        "output_sha256": {p.name: file_digest(p) for p in (output, bars_output)},
        "bars": len(tape), "first_bar": str(tape.day.min().date()), "last_bar": str(tape.day.max().date()),
        "scored_targets": len(panel), "first_target": str(panel.session.min().date()),
        "last_target": str(panel.session.max().date()),
        "coverage": panel.groupby(panel.session.dt.year).size().to_dict(),
        "split_events": {str(row.day.date()): row.stock_splits
                         for row in tape[tape.stock_splits > 0].itertuples()},
    }
    output.with_suffix(".json").write_text(json.dumps(metadata, indent=2) + "\n")
    return panel


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("data/market-state/qqq-daily.parquet"))
    parser.add_argument("--bars-output", type=Path, default=Path("data/market-state/qqq-bars.csv"))
    args = parser.parse_args()
    panel = build(args.source, args.output, args.bars_output)
    print(f"{len(panel):,} QQQ forecasts from {panel.session.min().date()} to {panel.session.max().date()}")


if __name__ == "__main__":
    main()
