"""Point-in-time weekly feature panel and forward-return labels for SPY/QQQ timing.

Every macro/sentiment input is read through :mod:`store`'s ``available`` timestamps, so a value
dated before a signal only enters the panel once it was actually published.  Features are sampled
on the last trading session of each week; targets are forward 20-session (4-week) and 65-session
(13-week) excess log returns measured next-open to open.
"""

import numpy as np
import pandas as pd

from . import store

try:  # sources.py is produced by the data agent; keep the fallback for fixture-only tests
    from .sources import price_key
except Exception:  # pragma: no cover - exercised only before sources.py lands
    def price_key(symbol):
        return symbol.replace("^", "_").replace("=", "_")


WEEKLY_RULE = "W-FRI"
TARGET_SESSIONS = 20
LONG_TARGET_SESSIONS = 65
Z_WINDOW = 156  # 3 years of weekly observations
PURGE_WEEKS = 4

SECTOR_ETFS = ["XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY", "XLC", "XLRE"]
CYCLICAL = ["XLY", "XLI", "XLF", "XLB"]
DEFENSIVE = ["XLP", "XLU", "XLV"]

FEATURE_GROUPS = {
    "credit": ["baa10y", "baa10y_chg_13w", "baa10y_z_3y", "hyoas", "hyoas_chg_13w",
               "hyoas_z_3y", "hyg_ief_chg_13w"],
    "labor": ["unrate_minus_12m_mean", "sahm", "icsa_4w_yoy", "ccsa_yoy"],
    "housing": ["permit_yoy", "houst_yoy"],
    "activity": ["wei", "indpro_yoy", "rsafs_yoy", "totalsa_yoy", "nfci", "umcsent"],
    "inflation_rates": ["cpi_yoy", "ppi_yoy", "dff_chg_26w", "t10y3m", "t10y2y",
                        "copper_gold_chg_13w", "oil_gold_chg_13w"],
    "volatility": ["vixcls", "vix_vix3m"],
    "sentiment": ["naaim", "naaim_chg_4w", "putcall_10d", "putcall_z_3y", "cot_net_oi_z_3y"],
    "breadth": ["breadth_sma200", "breadth_sma50", "rsp_spy_chg_13w", "iwm_spy_chg_13w"],
    "sector": ["cyclical_defensive_13w", "xlk_relative_13w"],
    "technical": ["tech_sma200_dist", "tech_above_10m_sma", "tech_mom_12_1", "tech_ret_4w",
                  "tech_rsi14", "tech_vol_21d", "tech_dd_52w", "tech_td_setup"],
}
TARGET_COLUMNS = ["fwd_4w_ret", "fwd_cash_4w", "fwd_4w_excess", "label", "fwd_13w_excess"]


def feature_columns():
    return [name for names in FEATURE_GROUPS.values() for name in names]


class Book:
    """Cached series/prices reader that answers ``asof`` queries without re-reading CSVs."""

    def __init__(self):
        self._series = {}
        self._prices = {}

    def series(self, source_id):
        if source_id not in self._series:
            self._series[source_id] = store.read_series(source_id)
        return self._series[source_id]

    def price(self, symbol):
        if symbol not in self._prices:
            frame = store.read_prices(price_key(symbol))
            if len(frame):
                frame = frame.copy()
                frame["date"] = pd.to_datetime(frame.date).dt.normalize()
                frame = frame.sort_values("date").set_index("date")
                frame["adj_open"] = frame.open * frame.adj_close / frame.close
            self._prices[symbol] = frame
        return self._prices[symbol]

    def asof(self, source_id, index):
        return _asof(self.series(source_id), pd.DatetimeIndex(index))

    def derived(self, source_id, fn, index):
        """Transform the native-frequency observations, then sample point in time."""
        frame = self.series(source_id)
        if frame.empty:
            return pd.Series(np.nan, index=index, dtype=float)
        frame = frame.copy()
        frame["value"] = fn(frame["value"])
        return _asof(frame.dropna(subset=["value"]), pd.DatetimeIndex(index))

    def observed_at(self, source_id, index):
        """Observation date of the latest value known at each timestamp."""
        frame = self.series(source_id)
        out = pd.Series(pd.NaT, index=index, dtype="datetime64[ns]")
        if frame.empty:
            return out
        frontier = _frontier(frame)
        known = pd.merge_asof(pd.DataFrame({"t": pd.DatetimeIndex(index)}),
                              frontier[["available", "date"]].sort_values("available"),
                              left_on="t", right_on="available", direction="backward")
        out[:] = known.date.to_numpy()
        return out


def _frontier(frame):
    frame = frame.sort_values(["available", "date"])
    return frame[frame.date >= frame.date.cummax()].drop_duplicates("available", keep="last")


def _asof(frame, index):
    out = pd.Series(np.nan, index=index, name="value", dtype=float)
    if frame.empty:
        return out
    frontier = _frontier(frame)
    known = pd.merge_asof(pd.DataFrame({"t": index}), frontier[["available", "value"]],
                          left_on="t", right_on="available", direction="backward")
    out[:] = known.value.to_numpy()
    return out


def _zscore(series, window=Z_WINDOW):
    mean = series.rolling(window, min_periods=window).mean()
    std = series.rolling(window, min_periods=window).std()
    return (series - mean) / std.replace(0.0, np.nan)


def weekly_index(sessions):
    """Last trading session of each ISO week."""
    stamps = pd.Series(pd.DatetimeIndex(sessions))
    return pd.DatetimeIndex(stamps.groupby(stamps.dt.to_period(WEEKLY_RULE)).max().sort_values())


def _at(series, weekly):
    return series.reindex(pd.DatetimeIndex(weekly))


def _ratio_change(prices, numerator, denominator, weekly, bars):
    num, den = prices[numerator].adj_close, prices[denominator].adj_close
    ratio = (num / den).reindex(pd.DatetimeIndex(weekly))
    return np.log(ratio).diff(bars)


def _daily_log_change(close, bars, weekly):
    return np.log(close).diff(bars).reindex(pd.DatetimeIndex(weekly))


def _above_share(prices, symbols, window, weekly):
    flags = []
    for symbol in symbols:
        frame = prices[symbol]
        flags.append((frame.adj_close > frame.adj_close.rolling(window).mean()).astype(float)
                     .reindex(pd.DatetimeIndex(weekly)))
    joined = pd.concat(flags, axis=1)
    return joined.mean(axis=1, skipna=True).where(joined.notna().any(axis=1))


def _rsi(close, span=14):
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_gain = gain.ewm(alpha=1 / span, adjust=False, min_periods=span).mean()
    avg_loss = loss.ewm(alpha=1 / span, adjust=False, min_periods=span).mean()
    rs = avg_gain / avg_loss.replace(0.0, np.nan)
    return 100.0 - 100.0 / (1.0 + rs)


def _td_setup(weekly_close):
    """Consecutive weekly closes beyond the close 4 bars back, capped at +/-9 (TD9-style)."""
    values = weekly_close.to_numpy()
    out = np.full(len(values), np.nan)
    run = 0
    for i in range(4, len(values)):
        if not np.isfinite(values[i]) or not np.isfinite(values[i - 4]):
            run = 0
        elif values[i] > values[i - 4]:
            run = run + 1 if run > 0 else 1
        elif values[i] < values[i - 4]:
            run = run - 1 if run < 0 else -1
        else:
            run = 0
        out[i] = run
    return pd.Series(np.clip(out, -9, 9), index=weekly_close.index)


def _targets(prices, weekly, dff):
    sessions = prices.index
    adj_open = prices.adj_open.to_numpy()
    if dff.empty:
        cash_daily = pd.Series(0.0, index=sessions)
    else:
        level = dff.set_index("date").value.sort_index()
        cash_daily = level.reindex(sessions, method="ffill").fillna(0.0) / (100.0 * 252.0)
    where = {stamp: i for i, stamp in enumerate(sessions)}
    short_ret = np.full(len(weekly), np.nan)
    short_cash = np.full(len(weekly), np.nan)
    long_ret = np.full(len(weekly), np.nan)
    long_cash = np.full(len(weekly), np.nan)
    for k, stamp in enumerate(weekly):
        i = where.get(stamp)
        if i is None:
            continue
        if i + 1 + TARGET_SESSIONS < len(sessions):
            short_ret[k] = np.log(adj_open[i + 1 + TARGET_SESSIONS] / adj_open[i + 1])
            short_cash[k] = cash_daily.iloc[i + 1:i + 1 + TARGET_SESSIONS].sum()
        if i + 1 + LONG_TARGET_SESSIONS < len(sessions):
            long_ret[k] = np.log(adj_open[i + 1 + LONG_TARGET_SESSIONS] / adj_open[i + 1])
            long_cash[k] = cash_daily.iloc[i + 1:i + 1 + LONG_TARGET_SESSIONS].sum()
    excess = short_ret - short_cash
    return pd.DataFrame({
        "fwd_4w_ret": short_ret,
        "fwd_cash_4w": short_cash,
        "fwd_4w_excess": excess,
        "label": np.where(np.isfinite(excess), (excess > 0).astype(float), np.nan),
        "fwd_13w_excess": long_ret - long_cash,
    }, index=weekly)


def build_features(ticker, book=None):
    """Weekly feature panel plus forward labels for one ticker (NaN where inputs are missing)."""
    book = book or Book()
    prices = {symbol: book.price(symbol) for symbol in
              [ticker, "SPY", "RSP", "IWM", "HYG", "IEF", "HG=F", "GC=F", "CL=F", "^VIX",
               "^VIX3M", *SECTOR_ETFS]}
    missing = [symbol for symbol, frame in prices.items() if frame.empty]
    if missing:
        raise ValueError(f"missing price history for {', '.join(missing)}")
    weekly = weekly_index(prices[ticker].index)
    panel = pd.DataFrame(index=weekly)

    baa = book.asof("BAA10Y", weekly)
    panel["baa10y"] = baa
    panel["baa10y_chg_13w"] = baa.diff(13)
    panel["baa10y_z_3y"] = _zscore(baa)
    hy = book.asof("HYOAS", weekly)
    panel["hyoas"] = hy
    panel["hyoas_chg_13w"] = hy.diff(13)
    panel["hyoas_z_3y"] = _zscore(hy)
    panel["hyg_ief_chg_13w"] = _ratio_change(prices, "HYG", "IEF", weekly, 13)

    panel["unrate_minus_12m_mean"] = book.derived(
        "UNRATE", lambda v: v - v.rolling(12).mean(), weekly)
    panel["sahm"] = book.asof("SAHMREALTIME", weekly)
    panel["icsa_4w_yoy"] = book.derived(
        "ICSA", lambda v: v.rolling(4).mean().pct_change(52), weekly)
    panel["ccsa_yoy"] = book.derived("CCSA", lambda v: v.pct_change(52), weekly)

    panel["permit_yoy"] = book.derived("PERMIT", lambda v: v.pct_change(12), weekly)
    panel["houst_yoy"] = book.derived("HOUST", lambda v: v.pct_change(12), weekly)

    panel["wei"] = book.asof("WEI", weekly)
    panel["indpro_yoy"] = book.derived("INDPRO", lambda v: v.pct_change(12), weekly)
    panel["rsafs_yoy"] = book.derived("RSAFS", lambda v: v.pct_change(12), weekly)
    panel["totalsa_yoy"] = book.derived("TOTALSA", lambda v: v.pct_change(12), weekly)
    panel["nfci"] = book.asof("NFCI", weekly)
    panel["umcsent"] = book.asof("UMCSENT", weekly)

    panel["cpi_yoy"] = book.derived("CPIAUCSL", lambda v: v.pct_change(12), weekly)
    panel["ppi_yoy"] = book.derived("PPIACO", lambda v: v.pct_change(12), weekly)
    panel["dff_chg_26w"] = book.asof("DFF", weekly).diff(26)
    panel["t10y3m"] = book.asof("T10Y3M", weekly)
    panel["t10y2y"] = book.asof("T10Y2Y", weekly)
    panel["copper_gold_chg_13w"] = _ratio_change(prices, "HG=F", "GC=F", weekly, 13)
    panel["oil_gold_chg_13w"] = _ratio_change(prices, "CL=F", "GC=F", weekly, 13)

    panel["vixcls"] = book.asof("VIXCLS", weekly)
    vix = prices["^VIX"].close.reindex(weekly)
    vix3m = prices["^VIX3M"].close.reindex(weekly)
    panel["vix_vix3m"] = vix / vix3m

    naaim = book.asof("NAAIM", weekly)
    panel["naaim"] = naaim
    panel["naaim_chg_4w"] = naaim.diff(4)
    panel["putcall_10d"] = book.derived(
        "PUTCALL_EQUITY", lambda v: v.rolling(10).mean(), weekly)
    # The Cboe history ends in 2019 and the next snapshot is 2026: carrying a frozen 10-day mean
    # across that gap would shift every holdout probability, so treat it as missing when stale.
    observed = book.observed_at("PUTCALL_EQUITY", weekly)
    age = (pd.Series(pd.DatetimeIndex(weekly), index=weekly) - observed).dt.days
    panel["putcall_10d"] = panel["putcall_10d"].where(age <= 30)
    panel["putcall_z_3y"] = _zscore(panel["putcall_10d"])
    cot = "ES" if ticker == "SPY" else "NQ"
    net = book.asof(f"COT_{cot}_NONCOMM_NET", weekly)
    oi = book.asof(f"COT_{cot}_OI", weekly)
    panel["cot_net_oi_z_3y"] = _zscore((net / oi.replace(0.0, np.nan)))

    panel["breadth_sma200"] = _above_share(prices, SECTOR_ETFS, 200, weekly)
    panel["breadth_sma50"] = _above_share(prices, SECTOR_ETFS, 50, weekly)
    panel["rsp_spy_chg_13w"] = _ratio_change(prices, "RSP", "SPY", weekly, 13)
    panel["iwm_spy_chg_13w"] = _ratio_change(prices, "IWM", "SPY", weekly, 13)

    cyclical = pd.concat([_daily_log_change(prices[s].adj_close, 65, weekly).rename(s)
                          for s in CYCLICAL], axis=1).mean(axis=1, skipna=True)
    defensive = pd.concat([_daily_log_change(prices[s].adj_close, 65, weekly).rename(s)
                           for s in DEFENSIVE], axis=1).mean(axis=1, skipna=True)
    panel["cyclical_defensive_13w"] = cyclical - defensive
    panel["xlk_relative_13w"] = _daily_log_change(prices["XLK"].adj_close, 65, weekly) - \
        _daily_log_change(prices["SPY"].adj_close, 65, weekly)

    own = prices[ticker]
    close = own.adj_close
    panel["tech_sma200_dist"] = np.log(close / close.rolling(200).mean()).reindex(weekly)
    above = (close > close.rolling(210).mean()).astype(float)
    panel["tech_above_10m_sma"] = above.where(close.rolling(210).mean().notna()).reindex(weekly)
    panel["tech_mom_12_1"] = np.log(close.shift(21) / close.shift(252)).reindex(weekly)
    panel["tech_ret_4w"] = np.log(close / close.shift(20)).reindex(weekly)
    panel["tech_rsi14"] = _rsi(close).reindex(weekly)
    panel["tech_vol_21d"] = (np.log(close).diff().rolling(21).std() * np.sqrt(252)).reindex(weekly)
    panel["tech_dd_52w"] = (close / close.rolling(252).max() - 1.0).reindex(weekly)
    panel["tech_td_setup"] = _td_setup(close.reindex(weekly))

    panel = panel[feature_columns()]
    targets = _targets(own, weekly, book.series("DFF"))
    return panel.join(targets)


def coverage(panel):
    """First weekly date with a non-NaN value for each feature."""
    return {name: (panel[name].first_valid_index() or pd.NaT) for name in feature_columns()}
