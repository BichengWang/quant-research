"""Walk-forward folds, weekly-rebalanced backtest and period metrics."""

import numpy as np
import pandas as pd
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score

from .features import PURGE_WEEKS, feature_columns

START_YEAR = 2005
MIN_TRAIN_YEARS = 5
COST_BPS = 2.0
PERIODS = [
    ("full", "2005-01-01", None),
    ("pre_holdout", "2005-01-01", "2020-01-01"),
    ("holdout", "2020-01-01", None),
]


def folds(dates, start_year=START_YEAR, min_train_years=MIN_TRAIN_YEARS,
          purge_weeks=PURGE_WEEKS):
    """Expanding-window yearly folds; the ``purge_weeks`` rows before each test year are dropped."""
    dates = pd.DatetimeIndex(dates)
    for year in range(start_year, dates.max().year + 1):
        test_idx = np.flatnonzero(dates.year == year)
        if not len(test_idx):
            continue
        train_end = test_idx[0] - purge_weeks
        if train_end < 2:
            continue
        train_idx = np.arange(train_end)
        if (dates[train_idx[-1]] - dates[0]).days < min_train_years * 365.25:
            continue
        yield year, train_idx, test_idx


def walk_forward(panel, factory, start_year=START_YEAR):
    """Refit each January on an expanding window; return concatenated out-of-sample P(excess > 0)."""
    dates = pd.DatetimeIndex(panel.index)
    columns = feature_columns()
    out = pd.Series(np.nan, index=dates, name="p")
    for _, train_idx, test_idx in folds(dates, start_year=start_year):
        labels = panel["label"].to_numpy()[train_idx]
        labeled = train_idx[np.isfinite(labels)]
        if len(labeled) < 100:
            continue
        y = panel["label"].to_numpy()[labeled].astype(int)
        if len(np.unique(y)) < 2:
            continue
        model = factory()
        model.fit(panel.iloc[labeled][columns], y)
        out.iloc[test_idx] = model.predict_proba(panel.iloc[test_idx][columns])
    return out


def exposures(p, variant="binary", threshold=0.5, low=0.4, high=0.6):
    p = pd.Series(p).dropna()
    if variant == "binary":
        return (p > threshold).astype(float)
    if variant == "prop":
        return ((p - low) / (high - low)).clip(0.0, 1.0)
    raise ValueError(f"unknown variant {variant}")


def _cash_daily(dff, sessions):
    if dff is None or dff.empty:
        return pd.Series(0.0, index=sessions)
    level = dff.set_index("date").value.sort_index()
    return level.reindex(sessions, method="ffill").fillna(0.0) / (100.0 * 252.0)


def simulate(prices, p, dff=None, variant="binary", cost_bps=COST_BPS, **exposure_kwargs):
    """Signal at close, fill next open, 2 bp per side; cash earns DFF. Marks at each open."""
    sessions = pd.DatetimeIndex(prices.index)
    n = len(sessions)
    expo = exposures(p, variant, **exposure_kwargs)
    found = sessions.get_indexer(expo.index)
    target = {}
    for j, value in zip(found, expo.to_numpy()):
        if j >= 0 and j + 1 < n:
            target[j + 1] = value
    if not target:
        return pd.DataFrame(columns=["equity", "position", "traded", "port_ret", "cash"])

    adj_open = prices.adj_open.to_numpy()
    cash = _cash_daily(dff, sessions).to_numpy()
    pos = np.zeros(n)
    traded = np.zeros(n)
    current = 0.0
    for i in range(n):
        if i in target:
            traded[i] = abs(target[i] - current)
            current = target[i]
        pos[i] = current

    gross = np.full(n, np.nan)
    gross[:-1] = adj_open[1:] / adj_open[:-1] - 1.0
    port = pos * gross + (1.0 - pos) * cash
    rate = cost_bps / 10000.0
    port[-1] = 0.0

    first = min(target)
    idx = np.arange(first, n)
    wealth = np.ones(len(idx))
    wealth[0] = 1.0 - traded[first] * rate
    for k in range(1, len(idx)):
        i = idx[k]
        wealth[k] = wealth[k - 1] * (1.0 + port[i - 1]) * (1.0 - traded[i] * rate)
    return pd.DataFrame({
        "equity": wealth,
        "position": pos[idx],
        "traded": traded[idx],
        "port_ret": port[idx],
        "cash": cash[idx],
    }, index=sessions[idx])


def _classification(p, label):
    frame = pd.DataFrame({"p": p, "y": label}).dropna()
    if frame.empty:
        return {"auc": np.nan, "brier": np.nan, "log_loss": np.nan, "hit_rate": np.nan}
    y = frame.y.astype(int)
    prob = frame.p.clip(1e-6, 1 - 1e-6)
    both = y.nunique() > 1
    return {
        "auc": float(roc_auc_score(y, prob)) if both else np.nan,
        "brier": float(brier_score_loss(y, prob)),
        "log_loss": float(log_loss(y, prob, labels=[0, 1])),
        "hit_rate": float(((frame.p > 0.5).astype(int) == y).mean()),
    }


def metrics(sim, p, label, start="2005-01-01", end=None):
    """Performance and probability metrics over ``[start, end)``."""
    stop = p.index < pd.Timestamp(end) if end is not None else np.ones(len(p), bool)
    mask = (p.index >= pd.Timestamp(start)) & stop
    classification = _classification(p[mask], label.reindex(p.index)[mask])
    empty = {"cagr": np.nan, "vol": np.nan, "sharpe": np.nan, "sortino": np.nan,
             "max_dd": np.nan, "calmar": np.nan, "avg_exposure": np.nan, "turnover": np.nan,
             "switches": np.nan, "days": 0}
    if sim.empty:
        return {**empty, **classification}
    keep = (sim.index >= pd.Timestamp(start)) & \
        (sim.index < pd.Timestamp(end) if end is not None else np.ones(len(sim), bool))
    sub = sim[keep]
    if len(sub) < 2:
        return {**empty, **classification}
    rets = sub.equity.pct_change().dropna()
    cash = sub.cash.iloc[:-1].to_numpy()  # return at d earns session d-1's cash rate
    excess = rets.to_numpy() - cash
    years = len(rets) / 252.0
    total = sub.equity.iloc[-1] / sub.equity.iloc[0]
    cagr = total ** (1.0 / years) - 1.0 if years > 0 else np.nan
    vol = rets.std(ddof=1) * np.sqrt(252.0)
    downside = excess[excess < 0]
    sortino_den = downside.std(ddof=1) * np.sqrt(252.0) if len(downside) > 1 else np.nan
    dd = (sub.equity / sub.equity.cummax() - 1.0).min()
    return {
        "cagr": float(cagr),
        "vol": float(vol),
        "sharpe": float(excess.mean() / excess.std(ddof=1) * np.sqrt(252.0))
        if excess.std(ddof=1) > 0 else np.nan,
        "sortino": float(excess.mean() * 252.0 / sortino_den) if sortino_den else np.nan,
        "max_dd": float(dd),
        "calmar": float(cagr / abs(dd)) if dd < 0 else np.nan,
        "avg_exposure": float(sub.position.mean()),
        "turnover": float(sub.traded.sum() / years),
        "switches": int((sub.traded > 1e-9).sum()),
        "days": int(len(rets)),
        **classification,
    }
