"""FTLT ("TQQQ For The Long Term") daily rotation backtest.

Decision tree, evaluated on each close with RSI(10) (Wilder) on adjusted closes:

    SPY > SMA200 (bull):
        TQQQ RSI > 79 or SPXL RSI > 80   -> UVXY
        else                             -> TQQQ
    SPY <= SMA200 (bear):
        TQQQ RSI < 31                    -> TECL
        SPY RSI < 30                     -> UPRO
        TQQQ < SMA20                     -> higher RSI of SQQQ / TLT
        SQQQ RSI < 31                    -> SQQQ
        else                             -> TQQQ

The pick made on close t is held from close t to close t+1 (Composer-style
end-of-day rebalancing). Each switch pays `--cost-bps` on the traded notional
(sell + buy = 2x).

    python3 experiments/ftlt/ftlt.py --start 2011-10-04 --cost-bps 5
"""

import argparse
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from quant_research.market import fetch_yahoo, load_csv, save_csv

TICKERS = ("SPY", "QQQ", "TQQQ", "SPXL", "UVXY", "TECL", "UPRO", "SQQQ", "TLT")
DATA = Path(__file__).resolve().parents[2] / "data"
RSI_N = 10


def closes(start: date, end: date, refresh: bool) -> pd.DataFrame:
    cols = {}
    for t in TICKERS:
        path = DATA / f"{t}.csv"
        bars = load_csv(path) if path.exists() and not refresh else None
        if bars is None or bars[0].day > start or bars[-1].day < end:
            bars = fetch_yahoo(t, date(2008, 1, 1), end)
            save_csv(path, bars)
        cols[t] = pd.Series({b.day: b.adjusted_close for b in bars})
    df = pd.DataFrame(cols)
    df.index = pd.to_datetime(df.index)
    return df.dropna()  # common history starts with UVXY (2011-10)


def rsi(s: pd.Series, n: int = RSI_N) -> pd.Series:
    d = s.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn)


def signals(px: pd.DataFrame) -> pd.DataFrame:
    """Per-day pick plus the branch that produced it."""
    r = {t: rsi(px[t]) for t in ("SPY", "TQQQ", "SPXL", "SQQQ", "TLT")}
    bull = px.SPY > px.SPY.rolling(200).mean()
    tqqq_lt_20 = px.TQQQ < px.TQQQ.rolling(20).mean()
    sqqq_or_tlt = np.where(r["SQQQ"] > r["TLT"], "SQQQ", "TLT")
    conds = [
        bull & ((r["TQQQ"] > 79) | (r["SPXL"] > 80)),
        bull,
        r["TQQQ"] < 31,
        r["SPY"] < 30,
        tqqq_lt_20,
        r["SQQQ"] < 31,
    ]
    branches = ["bull/overbought", "bull/trend", "bear/tqqq-oversold", "bear/spy-oversold",
                "bear/below-sma20", "bear/sqqq-oversold"]
    picks = [np.full(len(px), "UVXY"), np.full(len(px), "TQQQ"), np.full(len(px), "TECL"),
             np.full(len(px), "UPRO"), sqqq_or_tlt, np.full(len(px), "SQQQ")]
    out = pd.DataFrame({
        "pick": np.select(conds, picks, "TQQQ"),
        "branch": np.select(conds, branches, "bear/rebound"),
    }, index=px.index)
    return out.iloc[200:]  # SMA200 warm-up


def run(px: pd.DataFrame, picks: pd.Series, cost_bps: float) -> pd.Series:
    """Daily net returns of holding picks[t] over (t, t+1]."""
    rets = px.pct_change().shift(-1).loc[picks.index]
    gross = pd.Series(rets.to_numpy()[np.arange(len(picks)), rets.columns.get_indexer(picks)],
                      index=picks.index)
    switched = picks.ne(picks.shift()).astype(float)
    switched.iloc[0] = 0.5  # initial buy only
    return (gross - switched * 2 * cost_bps / 1e4).dropna()


def stats(r: pd.Series) -> dict:
    eq = (1 + r).cumprod()
    yrs = len(r) / 252
    dd = eq / eq.cummax() - 1
    cagr = eq.iloc[-1] ** (1 / yrs) - 1
    return {
        "CAGR": cagr,
        "Vol": r.std() * 252 ** 0.5,
        "Sharpe": r.mean() / r.std() * 252 ** 0.5,
        "MaxDD": dd.min(),
        "Calmar": cagr / -dd.min(),
        "Final x": eq.iloc[-1],
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", type=date.fromisoformat, default=date(2011, 10, 4))
    ap.add_argument("--end", type=date.fromisoformat, default=date.today())
    ap.add_argument("--cost-bps", type=float, default=5.0)
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--lag", type=int, default=0, help="extra days between signal close and trade close")
    a = ap.parse_args()

    px = closes(a.start, a.end, a.refresh)
    sig = signals(px).shift(a.lag).dropna().loc[str(a.start):str(a.end)]
    ftlt = run(px, sig.pick, a.cost_bps)
    idx = ftlt.index

    def hold(t):
        return run(px, pd.Series(t, index=sig.index), 0).loc[idx]

    gate = pd.Series(np.where(px.SPY > px.SPY.rolling(200).mean(), "TQQQ", "TLT"), index=px.index)
    rows = {
        "FTLT": ftlt,
        "SPY>200 ? TQQQ : TLT": run(px, gate.loc[sig.index], a.cost_bps).loc[idx],
        "TQQQ hold": hold("TQQQ"),
        "QQQ hold": hold("QQQ"),
        "SPY hold": hold("SPY"),
    }
    print(f"{idx[0].date()} -> {idx[-1].date()}  ({len(idx)} days, cost {a.cost_bps} bp/side, lag {a.lag}d)\n")
    print(pd.DataFrame({k: stats(v) for k, v in rows.items()}).T.to_string(
        float_format=lambda x: f"{x:,.2f}"))

    yearly = pd.DataFrame({k: (1 + v).groupby(v.index.year).prod() - 1 for k, v in rows.items()})
    print("\nCalendar-year returns\n" + yearly.to_string(float_format=lambda x: f"{x:+.1%}"))

    s = sig.loc[idx]
    contrib = ftlt.groupby(s.branch).agg(days="size", mean_bp=lambda x: x.mean() * 1e4,
                                         hit=lambda x: (x > 0).mean(),
                                         log_contrib=lambda x: np.log1p(x).sum())
    contrib["share"] = contrib.days / len(s)
    print("\nBy branch (log_contrib = sum of log returns)\n" + contrib.sort_values("days", ascending=False)
          .to_string(float_format=lambda x: f"{x:,.3f}"))
    print(f"\nTQQQ held {(s.pick == 'TQQQ').mean():.1%} of days; "
          f"{int(s.pick.ne(s.pick.shift()).sum())} switches "
          f"({s.pick.ne(s.pick.shift()).sum() / (len(s) / 252):.1f}/yr)")
    print(f"Latest signal {sig.index[-1].date()}: {sig.pick.iloc[-1]} ({sig.branch.iloc[-1]})")


if __name__ == "__main__":
    main()
