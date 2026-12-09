"""Performance statistics of a daily return series, defined as in `quant_research.report.STANDARD`.

Sharpe and alpha use 252 sessions a year and a 0% risk-free rate; CAGR uses calendar years of
365.2425 days between the first and last session; drawdown is measured from the running peak of
equity, starting at the initial capital.
"""

from math import sqrt

import numpy as np
import pandas as pd

YEAR = 252


def sharpe(returns) -> float | None:
    r = np.asarray(returns, float)
    if len(r) < 2:
        return None
    volatility = r.std(ddof=1)
    return sqrt(YEAR) * r.mean() / volatility if volatility else None


def sortino(returns) -> float | None:
    r = np.asarray(returns, float)
    if len(r) < 2:
        return None
    downside = sqrt(np.mean(np.minimum(r, 0.0) ** 2))
    return sqrt(YEAR) * r.mean() / downside if downside else None


def max_drawdown(equity, capital: float) -> float:
    e = np.asarray(equity, float)
    peak = np.maximum.accumulate(np.maximum(e, capital))
    return float(np.max(1 - e / peak)) if len(e) else 0.0


def cagr(total_return: float, first, last) -> float | None:
    years = (pd.Timestamp(last) - pd.Timestamp(first)).days / 365.2425
    if not years:
        return None
    return (1 + total_return) ** (1 / years) - 1 if total_return > -1 else -1.0


def alpha_beta(returns, benchmark) -> tuple[float | None, float | None]:
    r, b = np.asarray(returns, float), np.asarray(benchmark, float)
    ok = np.isfinite(r) & np.isfinite(b)
    r, b = r[ok], b[ok]
    if len(r) < 2:
        return None, None
    variance = b.var(ddof=1)
    if not variance:
        return None, None
    beta = float(np.cov(r, b, ddof=1)[0, 1] / variance)
    return YEAR * (r.mean() - beta * b.mean()), beta


def summarize(returns: pd.Series, equity: pd.Series, capital: float, benchmark: pd.Series | None = None, *,
              orders: int | None = None, turnover: pd.Series | None = None,
              gross: pd.Series | None = None, net: pd.Series | None = None) -> dict:
    """One row of statistics. Turnover is annualized; exposures are averages over sessions."""
    first, last = returns.index[0], returns.index[-1]
    total = float(equity.iloc[-1] / capital - 1)
    out = {
        "first_day": first.date(), "last_day": last.date(), "sessions": len(returns),
        "final_equity": float(equity.iloc[-1]), "total_return": total, "cagr": cagr(total, first, last),
        "volatility": float(returns.std(ddof=1) * sqrt(YEAR)) if len(returns) > 1 else None,
        "sharpe": sharpe(returns), "sortino": sortino(returns), "max_drawdown": max_drawdown(equity, capital),
    }
    out["calmar"] = out["cagr"] / out["max_drawdown"] if out["cagr"] is not None and out["max_drawdown"] else None
    if benchmark is not None:
        out["benchmark_return"] = float((1 + benchmark.fillna(0)).prod() - 1)
        out["alpha"], out["beta"] = alpha_beta(returns, benchmark)
    if orders is not None:
        out["orders"] = orders
    if turnover is not None:
        out["turnover"] = float(turnover.mean() * YEAR)
    if gross is not None:
        out["gross_exposure"] = float(gross.mean())
    if net is not None:
        out["net_exposure"] = float(net.mean())
    return out
