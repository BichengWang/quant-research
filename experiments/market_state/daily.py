"""Build a next-session US equity candle panel from the offline S&P 500 release."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

OHLCV = ["open", "high", "low", "close", "adj_close", "volume"]


def read_trades(path, filters, excluded, extra_columns=()):
    bars = pd.read_parquet(path, columns=["date", "ticker", *OHLCV, *extra_columns], filters=filters)
    if bars.duplicated(["ticker", "date"]).any():
        raise ValueError("duplicate price observations")
    usable = bars[["open", "close", "volume"]]
    valid = np.isfinite(usable).all(axis=1) & (usable > 0).all(axis=1)
    marked = pd.MultiIndex.from_frame(bars[["ticker", "date"]]).isin(excluded)
    return bars.loc[valid & ~marked].copy()


def select_cohorts(prices, members, calendar, excluded, years, size):
    formation = {}
    for year in years:
        history = calendar[calendar < pd.Timestamp(year, 1, 1)][-60:]
        if len(history) < 60 or history[-1].year != year - 1:
            raise ValueError(f"insufficient prior sessions for the {year} cohort")
        formation[year] = history
    # Filter by short date ranges so ticker selection never requires a later price.
    filters = [[("date", ">=", h[0]), ("date", "<=", h[-1])] for h in formation.values()]
    bars = read_trades(prices, filters, excluded)
    bars["dollar_volume"] = bars.close * bars.volume
    result, records = {}, {}
    for year, history in formation.items():
        snapshot = members.index.asof(history[-1])
        if pd.isna(snapshot):
            raise ValueError(f"missing prior membership for {year}")
        current = members.loc[snapshot]
        sample = bars[bars.date.isin(history) & bars.ticker.isin(current[current].index)]
        stats = sample.groupby("ticker").dollar_volume.agg(["size", "median"])
        ranking = (stats[stats["size"] == 60].reset_index()
                   .sort_values(["median", "ticker"], ascending=[False, True]))
        if len(ranking) < size:
            raise ValueError(f"only {len(ranking)} eligible constituents for {year}")
        result[year] = ranking.ticker.iloc[:size].tolist()
        records[year] = {"formation": str(history[-1].date()), "roster_date": str(snapshot.date()),
                         "members": int(current.sum()), "liquidity_eligible": len(ranking),
                         "selected": result[year]}
    return result, records


def observed(bars, calendar):
    """Missing tradable rows remain NaN on the SPY session grid."""
    raw = bars.set_index("date").reindex(calendar)
    adj = raw.adj_close.where(np.isfinite(raw.adj_close) & (raw.adj_close > 0))
    dollar_volume = raw.close * raw.volume
    candle = np.log(raw.close / raw.open)
    held = np.log(adj / adj.shift(1))
    limits_ok = (np.isfinite(raw.high) & np.isfinite(raw.low) & (raw.low > 0)
                 & (raw.high >= raw[["open", "close"]].max(axis=1))
                 & (raw.low <= raw[["open", "close"]].min(axis=1)))
    return pd.DataFrame({
        "candle": candle, "return": held, "gap": held - candle,
        "range": np.log(raw.high.where(limits_ok) / raw.low.where(limits_ok)),
        "activity": np.log(dollar_volume / dollar_volume.rolling(20).median()),
        "open": raw.open,
    }, index=calendar)


def daily_panel(stock, market):
    """Compute fields at close t; only target session, open, bar_return and y look ahead."""
    candle, ret = stock.candle, stock["return"]
    benchmark = market["return"]
    market_vol = benchmark.rolling(60).var()
    beta = ret.rolling(60).cov(benchmark) / market_vol.where(market_vol > 0)
    delta = 0.5 * candle.rolling(20).std(ddof=1)
    own = pd.DataFrame({
        "candle": candle, "gap": stock.gap, "range": stock["range"],
        "return_1d": ret, "return_5d": ret.rolling(5).sum(),
        "return_20d": ret.rolling(20).sum(), "vol_20d": ret.rolling(20).std(),
        "candle_vol_20d": 2 * delta, "volume_relative": stock.activity,
    }).add_prefix("own_")
    context = pd.DataFrame({
        "spy_candle": market.candle, "spy_gap": market.gap, "spy_return_1d": benchmark,
        "spy_return_5d": benchmark.rolling(5).sum(), "spy_return_20d": benchmark.rolling(20).sum(),
        "spy_vol_20d": benchmark.rolling(20).std(), "spy_range": market["range"],
        "spy_volume_relative": market.activity, "beta_60d": beta,
        "beta_market_return": beta * benchmark, "residual_1d": ret - beta * benchmark,
    }).add_prefix("ctx_")

    # Smooth the trailing empirical distribution under this decision's neutral band.
    hist = pd.DataFrame(np.nan, index=stock.index, columns=["hist_down", "hist_keep", "hist_up"])
    windows = sliding_window_view(candle.to_numpy(), 60)
    threshold = delta.iloc[59:].to_numpy()[:, None]
    counts_down = (windows < -threshold).sum(axis=1)
    counts_up = (windows > threshold).sum(axis=1)
    valid = np.isfinite(windows).all(axis=1) & np.isfinite(threshold[:, 0])
    counts = np.column_stack((counts_down, 60 - counts_down - counts_up, counts_up))
    hist.loc[stock.index[59:][valid]] = (counts[valid] + 1) / 63

    target = candle.shift(-1)
    decision = pd.DataFrame({
        "asof": stock.index, "session": stock.index.to_series().shift(-1),
        "open": stock.open.shift(-1), "bar_return": target, "delta": delta,
        "y": np.where(target < -delta, 0, np.where(target > delta, 2, 1)),
    }, index=stock.index)
    return pd.concat([decision, hist, own, context], axis=1)


def build(source, output, first_year=2015, last_year=2025, size=30):
    if last_year < first_year or size < 1:
        raise ValueError("invalid years or cohort size")
    source, output = Path(source), Path(output)
    prices, rosters, no_trade = (source / name for name in
                                 ("prices.parquet", "members.parquet", "no_trade_days.csv"))
    start = pd.Timestamp(first_year - 1, 1, 1)
    end = pd.Timestamp(last_year, 12, 31)
    period = [("date", ">=", start), ("date", "<=", end)]
    excluded = pd.MultiIndex.from_frame(pd.read_csv(no_trade, usecols=["ticker", "date"],
                                                     parse_dates=["date"])[["ticker", "date"]])
    spy = read_trades(prices, [*period, ("ticker", "==", "SPY")], excluded)
    calendar = pd.DatetimeIndex(spy.date.sort_values(), name="date")
    market = observed(spy, calendar)
    years = range(first_year, last_year + 1)
    # A full roster is recorded on change dates. Carry only the latest earlier snapshot forward.
    membership = pd.read_parquet(rosters, columns=["date", "ticker"], filters=[("date", "<=", end)])
    members = membership.assign(member=True).pivot(index="date", columns="ticker", values="member").eq(True)
    cohorts, records = select_cohorts(prices, members, calendar, excluded, years, size)
    symbols = sorted(set().union(*cohorts.values()))
    bars = read_trades(prices, [*period, ("ticker", "in", symbols)], excluded)
    active = members.reindex(calendar, method="ffill")
    target_year = pd.Series(calendar, index=calendar).shift(-1).dt.year
    rows = []
    coverage = {year: {"selected_slots": 0, "out_of_index_at_asof": 0,
                       "features_unavailable": 0, "target_unavailable": 0, "scored": 0}
                for year in years}
    for symbol, history in bars.groupby("ticker", sort=True):
        stock = observed(history, calendar)
        frame = daily_panel(stock, market)
        frame["symbol"] = symbol
        feature_cols = [k for k in frame if k.startswith(("own_", "ctx_", "hist_"))]
        complete = np.isfinite(frame[feature_cols]).all(axis=1)
        target_ok = np.isfinite(frame.bar_return)
        for year, selected in cohorts.items():
            if symbol not in selected:
                continue
            slot = target_year == year
            eligible = slot & active[symbol]
            usable = eligible & complete
            scored = usable & target_ok
            for key, mask in (("selected_slots", slot), ("out_of_index_at_asof", slot & ~eligible),
                              ("features_unavailable", eligible & ~complete),
                              ("target_unavailable", usable & ~target_ok), ("scored", scored)):
                coverage[year][key] += int(mask.sum())
            rows.append(frame.loc[scored])
    panel = pd.concat(rows, ignore_index=True).sort_values(["session", "symbol"], ignore_index=True)
    output.parent.mkdir(parents=True, exist_ok=True)
    panel.to_parquet(output, index=False)
    metadata = {
        "source_sha256": {p.name: file_digest(p) for p in (prices, rosters, no_trade)},
        "cohorts": records, "coverage": coverage, "rows": len(panel), "symbols": len(symbols),
        "first_target": str(panel.session.min().date()), "last_target": str(panel.session.max().date()),
    }
    output.with_suffix(".json").write_text(json.dumps(metadata, indent=2) + "\n")
    return panel


def file_digest(path):
    with path.open("rb") as source:
        digest = hashlib.sha256()
        for chunk in iter(lambda: source.read(1 << 20), b""):
            digest.update(chunk)
        return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--first-year", type=int, default=2015)
    parser.add_argument("--last-year", type=int, default=2025)
    parser.add_argument("--size", type=int, default=30)
    args = parser.parse_args()
    frame = build(args.source, args.output, args.first_year, args.last_year, args.size)
    print(f"{len(frame):,} daily forecasts, {frame.symbol.nunique()} symbols -> {args.output}")


if __name__ == "__main__":
    main()
