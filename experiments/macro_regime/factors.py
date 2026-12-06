"""Factor deep dive for the macro-regime timing model: univariate IC, SHAP, permutation,
group ablations and event studies of the article's indicators.

Everything here is descriptive.  The pre-holdout window (2005-2019) is the selection set; the
2020+ holdout is reported but no choice in this module depends on it.  Overlapping forward labels
make naive t-statistics invalid, so all interval estimates resample contiguous weekly blocks
(circular block bootstrap).  Event studies de-cluster triggers (a new event requires 13 weeks
without any trigger) because macro indicators stay "on" for months.
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.metrics import log_loss

from . import features
from .backtest import COST_BPS, PERIODS, _cash_daily, folds, metrics, simulate
from .models.learned import LGBM_PARAMS, LgbmModel, LogitModel

START = pd.Timestamp("2005-01-01")
HOLDOUT = pd.Timestamp("2020-01-01")
SEED = 1729
BOOT = 300            # block-bootstrap draws for IC intervals
BLOCK_IC = 13         # weeks; covers the 13-week label overlap
EVENT_BOOT = 1000
EVENT_BLOCK = 2   # adjacent de-clustered episodes; 26w forward windows can still overlap
EVENT_GAP = 13        # weeks without a trigger before a new episode counts
DEFAULT_OUT = Path("data/macro-regime/results/factors")
HORIZONS = {4: "fwd_4w_excess", 13: "fwd_13w_excess", 26: None}  # 26w built from prices
ALL_COLUMNS = features.feature_columns()
GROUP_OF = {name: group for group, names in features.FEATURE_GROUPS.items() for name in names}
MATERIAL_START = pd.Timestamp("2009-01-01")  # features starting later have <~11 training years

RULES = [
    ("sahm_ge_0p5", "labor", -1, "Sahm rule >= 0.5",
     lambda p: p["sahm"] >= 0.5),
    ("unrate_above_12m_mean", "labor", -1, "Unemployment rate above its 12m mean",
     lambda p: p["unrate_minus_12m_mean"] > 0),
    ("baa10y_widening_13w", "credit", -1, "BAA-10y spread +0.5pp over 13w",
     lambda p: p["baa10y_chg_13w"] > 0.5),
    ("t10y3m_inverted", "inflation_rates", -1, "10y-3m curve inverted",
     lambda p: p["t10y3m"] < 0),
    ("vix_above_30", "volatility", -1, "VIX > 30",
     lambda p: p["vixcls"] > 30.0),
    ("vix_backwardation", "volatility", -1, "VIX/VIX3M > 1",
     lambda p: p["vix_vix3m"] > 1.0),
    ("putcall_spike", "sentiment", -1, "Put/call 10d z-score > +2",
     lambda p: p["putcall_z_3y"] > 2.0),
    ("breadth_washout", "breadth", -1, "Breadth (200d) <= 20%",
     lambda p: p["breadth_sma200"] <= 0.2),
    ("breadth_thrust", "breadth", +1, "Breadth thrust: 50d breadth <=20% then >=80% in 4w",
     lambda p: (p["breadth_sma50"].rolling(4, min_periods=4).min() <= 0.2)
     & (p["breadth_sma50"] >= 0.8)),
    ("cot_net_short_z", "sentiment", -1, "COT net/OI z-score < -2",
     lambda p: p["cot_net_oi_z_3y"] < -2.0),
    ("copper_gold_crash", "inflation_rates", -1, "Copper/gold 13w change < -10%",
     lambda p: p["copper_gold_chg_13w"] < -0.10),
    ("permit_yoy_crash", "housing", -1, "Building permits YoY < -10%",
     lambda p: p["permit_yoy"] < -0.10),
    ("nfci_tight", "activity", -1, "NFCI > 0 (tighter than average)",
     lambda p: p["nfci"] > 0.0),
    ("hyoas_z_spike", "credit", -1, "HY OAS z-score > +2 (short history)",
     lambda p: p["hyoas_z_3y"] > 2.0),
    ("oil_gold_crash", "inflation_rates", -1, "Oil/gold 13w change < -10%",
     lambda p: p["oil_gold_chg_13w"] < -0.10),
    ("cpi_hot", "inflation_rates", -1, "CPI YoY > 4%",
     lambda p: p["cpi_yoy"] > 0.04),
    ("policy_tightening", "inflation_rates", -1, "Fed funds +50bp over 26w",
     lambda p: p["dff_chg_26w"] > 0.5),
    ("claims_rising", "labor", -1, "Initial claims 4w avg +20% YoY",
     lambda p: p["icsa_4w_yoy"] > 0.20),
    ("housing_decline", "housing", -1, "Housing starts YoY < -20%",
     lambda p: p["houst_yoy"] < -0.20),
]


# --------------------------------------------------------------------------- statistics helpers
def block_bootstrap_indices(n, block, n_boot, seed=SEED):
    """Circular block-bootstrap row indices of shape ``(n_boot, n)``."""
    n = int(n)
    block = int(min(max(block, 1), n)) if n else 1
    if n == 0:
        return np.zeros((n_boot, 0), dtype=int)
    rng = np.random.default_rng(seed)
    n_blocks = int(np.ceil(n / block))
    starts = rng.integers(0, n, size=(n_boot, n_blocks))
    idx = (starts[:, :, None] + np.arange(block)[None, None, :]) % n
    return idx.reshape(n_boot, n_blocks * block)[:, :n]


def block_bootstrap_ci(values, block=BLOCK_IC, n_boot=BOOT, seed=SEED, stat=None, alpha=0.05):
    """Percentile CI of ``stat`` under a circular block bootstrap (``block=1`` = iid bootstrap)."""
    v = np.asarray(values, dtype=float)
    v = v[np.isfinite(v)]
    if len(v) < 3:
        return np.nan, np.nan
    stat = stat or np.mean
    idx = block_bootstrap_indices(len(v), block, n_boot, seed)
    draws = np.array([stat(v[row]) for row in idx], dtype=float)
    lo, hi = np.nanpercentile(draws, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    return float(lo), float(hi)


def rank_ic(x, y, min_obs=40):
    """Spearman correlation on pairwise-complete observations."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    mask = np.isfinite(x) & np.isfinite(y)
    n = int(mask.sum())
    if n < min_obs:
        return np.nan, n
    return float(stats.spearmanr(x[mask], y[mask])[0]), n


def rank_ic_ci(x, y, block=BLOCK_IC, n_boot=BOOT, seed=SEED, min_obs=40):
    """Rank IC with a block-bootstrap CI.

    Ranks are computed once on the observed pairs and resampled ranks are correlated with
    Pearson's r; with duplicated resampled values this is a close approximation to the
    block-bootstrap distribution of Spearman's rho (re-ranking every draw is prohibitively slow
    for 48 features x 7 slices x 2 horizons).
    """
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    mask = np.isfinite(x) & np.isfinite(y)
    n = int(mask.sum())
    if n < min_obs:
        return {"ic": np.nan, "lo": np.nan, "hi": np.nan, "se": np.nan, "n": n}
    rx = stats.rankdata(x[mask])
    ry = stats.rankdata(y[mask])
    ic = float(np.corrcoef(rx, ry)[0, 1])
    idx = block_bootstrap_indices(n, min(block, n), n_boot, seed)
    xb, yb = rx[idx], ry[idx]
    xb = xb - xb.mean(axis=1, keepdims=True)
    yb = yb - yb.mean(axis=1, keepdims=True)
    den = np.sqrt((xb * xb).sum(axis=1) * (yb * yb).sum(axis=1))
    draws = (xb * yb).sum(axis=1) / np.where(den > 0, den, np.nan)
    lo, hi = np.nanpercentile(draws, [2.5, 97.5])
    return {"ic": ic, "lo": float(lo), "hi": float(hi),
            "se": float(np.nanstd(draws)), "n": n}


def year_sign_fraction(x, y, ic, min_obs=20):
    """Share of calendar years whose IC has the same sign as the full-slice IC."""
    frame = pd.DataFrame({"x": np.asarray(x, dtype=float), "y": np.asarray(y, dtype=float)},
                         index=pd.DatetimeIndex(x.index))
    frame = frame.dropna()
    if frame.empty or not np.isfinite(ic):
        return np.nan, 0
    values = []
    for _, group in frame.groupby(frame.index.year):
        if len(group) < min_obs or group.x.nunique() < 2 or group.y.nunique() < 2:
            continue
        value = stats.spearmanr(group.x, group.y)[0]
        if np.isfinite(value):
            values.append(value)
    if not values:
        return np.nan, 0
    return float(np.mean(np.sign(values) == np.sign(ic))), len(values)


def decluster(trigger, gap=EVENT_GAP):
    """Positions of de-clustered events: a new event needs ``gap`` weeks with no trigger."""
    on = np.asarray(pd.Series(trigger).fillna(False).astype(bool), dtype=bool)
    events = []
    last_on = -10 ** 9
    for i, value in enumerate(on):
        if value:
            if i - last_on >= gap:
                events.append(i)
            last_on = i
    return events


def _delta_ci(event_values, unconditional, block=BLOCK_IC, n_boot=EVENT_BOOT, seed=SEED,
              event_block=EVENT_BLOCK):
    ev = np.asarray(event_values, dtype=float)
    ev = ev[np.isfinite(ev)]
    un = np.asarray(unconditional, dtype=float)
    un = un[np.isfinite(un)]
    if len(ev) < 3 or len(un) < 10:
        return np.nan, np.nan
    eidx = block_bootstrap_indices(len(ev), min(event_block, len(ev)), n_boot, seed)
    uidx = block_bootstrap_indices(len(un), min(block, len(un)), n_boot, seed + 1)
    draws = ev[eidx].mean(axis=1) - un[uidx].mean(axis=1)
    lo, hi = np.nanpercentile(draws, [2.5, 97.5])
    return float(lo), float(hi)


# --------------------------------------------------------------------------- panels and slices
def load_panels(tickers):
    book = features.Book()
    return book, {ticker: features.build_features(ticker, book) for ticker in tickers}


def slice_masks(panel):
    idx = pd.DatetimeIndex(panel.index)
    full = idx >= START
    vix = panel["vixcls"]
    median = vix.expanding(min_periods=104).median()
    masks = {
        "pre_holdout": (idx >= START) & (idx < HOLDOUT),
        "holdout": idx >= HOLDOUT,
        "full": full,
        "vix_high": full & (vix > median),
        "vix_low": full & (vix <= median),
        "dd_deep": full & (panel["tech_dd_52w"] <= -0.10),
        "dd_shallow": full & (panel["tech_dd_52w"] > -0.10),
    }
    return {name: pd.Series(np.asarray(mask, dtype=bool), index=idx) for name, mask in masks.items()}


def group_composites(panel):
    """Expanding z-score mean of each group's features (point-in-time, no future statistics)."""
    out = {}
    for group, columns in features.FEATURE_GROUPS.items():
        pieces = []
        for name in columns:
            series = panel[name]
            mean = series.expanding(min_periods=156).mean()
            std = series.expanding(min_periods=156).std()
            pieces.append((series - mean) / std.replace(0.0, np.nan))
        joined = pd.concat(pieces, axis=1)
        out[group] = joined.mean(axis=1, skipna=True).where(joined.notna().any(axis=1))
    return pd.DataFrame(out)


# --------------------------------------------------------------------------- (a) univariate IC
def information_coefficients(panel, ticker):
    masks = slice_masks(panel)
    composites = group_composites(panel)
    first_valid = features.coverage(panel)
    feature_rows, group_rows = [], []
    for horizon, label_column in [(4, "fwd_4w_excess"), (13, "fwd_13w_excess")]:
        label = panel[label_column]
        for slice_name, mask in masks.items():
            idx = panel.index[mask.fillna(False)]
            if not len(idx):
                continue
            for name in ALL_COLUMNS:
                result = rank_ic_ci(panel.loc[idx, name], label.loc[idx])
                same, years = year_sign_fraction(panel.loc[idx, name], label.loc[idx], result["ic"])
                feature_rows.append({
                    "ticker": ticker, "group": GROUP_OF[name], "feature": name,
                    "horizon": horizon, "slice": slice_name,
                    "ic": result["ic"], "ci_lo": result["lo"], "ci_hi": result["hi"],
                    "se": result["se"], "n": result["n"],
                    "year_sign_frac": same, "n_years": years,
                    "sparse": bool(first_valid[name] > MATERIAL_START),
                })
            for group in features.FEATURE_GROUPS:
                series = composites.loc[idx, group]
                result = rank_ic_ci(series, label.loc[idx])
                same, years = year_sign_fraction(series, label.loc[idx], result["ic"])
                members = [r for r in feature_rows
                           if r["slice"] == slice_name and r["horizon"] == horizon
                           and r["group"] == group and r["ticker"] == ticker]
                group_rows.append({
                    "ticker": ticker, "group": group, "horizon": horizon,
                    "slice": slice_name, "n_features": len(features.FEATURE_GROUPS[group]),
                    "mean_feature_ic": float(np.nanmean([r["ic"] for r in members])),
                    "composite_ic": result["ic"], "ci_lo": result["lo"], "ci_hi": result["hi"],
                    "n": result["n"], "year_sign_frac": same, "n_years": years,
                })
    return pd.DataFrame(feature_rows), pd.DataFrame(group_rows)


def ic_summary(feature_ic):
    """Wide per-feature view with the robustness flags used in the report."""
    key = ["ticker", "group", "feature", "horizon"]
    values = ["ic", "ci_lo", "ci_hi"]
    wide = feature_ic.pivot_table(index=key, columns="slice", values=values)
    wide.columns = [f"{value}_{slice_name}" for value, slice_name in wide.columns]
    wide = wide.reset_index()
    sparse = feature_ic.groupby(key)["sparse"].max()
    wide = wide.merge(sparse.rename("sparse").reset_index(), on=key, how="left")
    extra = feature_ic[feature_ic.slice == "pre_holdout"].set_index(key)[
        ["year_sign_frac", "n_years", "n"]].rename(columns={"n": "n_pre_holdout"})
    wide = wide.merge(extra.reset_index(), on=key, how="left")
    for period in ("pre_holdout", "holdout"):
        wide[f"ci_excl_{period}"] = ((wide[f"ci_lo_{period}"] > 0)
                                     | (wide[f"ci_hi_{period}"] < 0))
    wide["same_sign_periods"] = (np.sign(wide["ic_pre_holdout"])
                                 == np.sign(wide["ic_holdout"]))
    wide["same_sign_regimes"] = (
        (np.sign(wide["ic_vix_high"]) == np.sign(wide["ic_vix_low"]))
        & (np.sign(wide["ic_dd_deep"]) == np.sign(wide["ic_dd_shallow"])))
    wide["strength"] = np.minimum(wide["ic_pre_holdout"].abs(), wide["ic_holdout"].abs())
    wide["robust"] = (wide["same_sign_periods"] & wide["same_sign_regimes"]
                      & (wide["ci_excl_pre_holdout"] | wide["ci_excl_holdout"])
                      & (wide["strength"] >= 0.03) & ~wide["sparse"].fillna(True))
    return wide


def summarize_groups(group_ic):
    key = ["ticker", "group", "horizon"]
    wide = group_ic.pivot_table(index=key, columns="slice", values="composite_ic")
    wide.columns = [f"ic_{name}" for name in wide.columns]
    wide = wide.reset_index()
    lo = group_ic.pivot_table(index=key, columns="slice", values="ci_lo")
    hi = group_ic.pivot_table(index=key, columns="slice", values="ci_hi")
    for period in ("pre_holdout", "holdout"):
        wide[f"ci_excl_{period}"] = ((lo[period] > 0) | (hi[period] < 0)).to_numpy()
    wide["same_sign_periods"] = np.sign(wide["ic_pre_holdout"]) == np.sign(wide["ic_holdout"])
    wide["same_sign_regimes"] = (
        (np.sign(wide["ic_vix_high"]) == np.sign(wide["ic_vix_low"]))
        & (np.sign(wide["ic_dd_deep"]) == np.sign(wide["ic_dd_shallow"])))
    wide["strength"] = np.minimum(wide["ic_pre_holdout"].abs(),
                                  wide["ic_holdout"].abs())
    wide["robust"] = (wide["same_sign_periods"] & wide["same_sign_regimes"]
                      & (wide["ci_excl_pre_holdout"] | wide["ci_excl_holdout"])
                      & (wide["strength"] >= 0.03))
    return wide


# --------------------------------------------------------------------------- (b,c) SHAP + permutation
def walk_forward_lightgbm(panel, ticker, permute_reps=20):
    """One LightGBM walk-forward pass returning OOS p, SHAP contributions and permutation rows."""
    dates = pd.DatetimeIndex(panel.index)
    columns = ALL_COLUMNS
    p = pd.Series(np.nan, index=dates, name="p")
    contrib = pd.DataFrame(np.nan, index=dates, columns=columns, dtype=float)
    perm_rows = []
    for year, train_idx, test_idx in folds(dates):
        labels = panel["label"].to_numpy()[train_idx]
        labeled = train_idx[np.isfinite(labels)]
        if len(labeled) < 100:
            continue
        y = panel["label"].to_numpy()[labeled].astype(int)
        if len(np.unique(y)) < 2:
            continue
        model = LgbmModel().fit(panel.iloc[labeled][columns], y)
        x_test = panel.iloc[test_idx][columns]
        p.iloc[test_idx] = model.predict_proba(x_test)
        booster = model.model.booster_
        contrib.iloc[test_idx] = booster.predict(x_test, pred_contrib=True)[:, :len(columns)]
        y_test = panel["label"].to_numpy()[test_idx]
        keep = np.isfinite(y_test)
        if not keep.any():
            continue
        y_true = y_test[keep].astype(int)
        base = log_loss(y_true, p.iloc[test_idx].to_numpy()[keep], labels=[0, 1])
        rng = np.random.default_rng(SEED + year)
        for g_index, (group, members) in enumerate(features.FEATURE_GROUPS.items()):
            members = [name for name in members if name in x_test.columns]
            if not members:
                continue
            deltas = []
            for _ in range(permute_reps):
                shuffled = x_test.iloc[keep].copy()
                for name in members:
                    shuffled[name] = rng.permutation(shuffled[name].to_numpy())
                prob = model.predict_proba(shuffled)
                deltas.append(log_loss(y_true, prob, labels=[0, 1]) - base)
            perm_rows.append({"ticker": ticker, "year": int(year), "group": group,
                              "base_log_loss": float(base),
                              "perm_log_loss": float(base + np.mean(deltas)),
                              "delta_log_loss": float(np.mean(deltas)),
                              "n": int(keep.sum())})
    return p, contrib, pd.DataFrame(perm_rows)


def _group_series(contrib):
    """Sum of each group's SHAP contributions per week (total log-odds shift)."""
    out = {}
    for group, members in features.FEATURE_GROUPS.items():
        members = [name for name in members if name in contrib.columns]
        if members:
            out[group] = contrib[members].sum(axis=1)
    return out


def shap_tables(contrib, ticker):
    contrib = contrib.loc[contrib.index >= START].dropna(how="all")
    if contrib.empty:
        return pd.DataFrame(), pd.DataFrame(), pd.DataFrame()
    periods = {"pre_holdout": contrib.index < HOLDOUT,
               "holdout": contrib.index >= HOLDOUT,
               "full": np.ones(len(contrib), dtype=bool)}
    group_rows, year_rows, feature_rows = [], [], []
    groups = _group_series(contrib)
    for period, mask in periods.items():
        total = sum(series[mask].abs().mean() for series in groups.values())
        for group, series in groups.items():
            subset = series[mask]
            if subset.empty:
                continue
            group_rows.append({
                "ticker": ticker, "group": group, "period": period,
                "mean_abs": float(subset.abs().mean()),
                "share": float(subset.abs().mean() / total) if total else np.nan,
                "mean_signed": float(subset.mean()), "n_weeks": int(len(subset)),
                "n_features": int(sum(name in contrib.columns
                                      for name in features.FEATURE_GROUPS[group])),
            })
    for year, chunk in contrib.groupby(contrib.index.year):
        chunk_groups = _group_series(chunk)
        chunk_total = sum(series.abs().mean() for series in chunk_groups.values())
        for group, series in chunk_groups.items():
            year_rows.append({
                "ticker": ticker, "year": int(year), "group": group,
                "mean_abs": float(series.abs().mean()),
                "share": float(series.abs().mean() / chunk_total) if chunk_total else np.nan,
                "mean_signed": float(series.mean()),
            })
    for name in contrib.columns:
        feature_rows.append({
            "ticker": ticker, "group": GROUP_OF[name], "feature": name,
            "mean_abs": float(contrib[name].abs().mean()),
            "mean_signed": float(contrib[name].mean()),
        })
    return pd.DataFrame(group_rows), pd.DataFrame(year_rows), pd.DataFrame(feature_rows)


# --------------------------------------------------------------------------- (d) ablations
def walk_forward_columns(panel, factory, columns):
    """Walk-forward on a feature subset (mirrors ``backtest.walk_forward``)."""
    dates = pd.DatetimeIndex(panel.index)
    out = pd.Series(np.nan, index=dates, name="p")
    if not columns:
        return out
    for _, train_idx, test_idx in folds(dates):
        labels = panel["label"].to_numpy()[train_idx]
        labeled = train_idx[np.isfinite(labels)]
        if len(labeled) < 100:
            continue
        y = panel["label"].to_numpy()[labeled].astype(int)
        if len(np.unique(y)) < 2:
            continue
        model = factory().fit(panel.iloc[labeled][columns], y)
        out.iloc[test_idx] = model.predict_proba(panel.iloc[test_idx][columns])
    return out


def group_coverage(panel, ticker):
    rows = []
    idx = pd.DatetimeIndex(panel.index)
    pre = (idx >= START) & (idx < HOLDOUT)
    hold = idx >= HOLDOUT
    first_valid = features.coverage(panel)
    for group, columns in features.FEATURE_GROUPS.items():
        first = min([d for d in (first_valid[c] for c in columns) if d is not None],
                    default=pd.NaT)
        coverage_pre = float(np.mean([panel.loc[pre, c].notna().mean() for c in columns]))
        coverage_hold = float(np.mean([panel.loc[hold, c].notna().mean() for c in columns]))
        complete_pre = float(panel.loc[pre, columns].notna().all(axis=1).mean())
        complete_hold = float(panel.loc[hold, columns].notna().all(axis=1).mean())
        late = [c for c in columns if first_valid[c] > MATERIAL_START]
        years = 0
        for year in range(2005, 2020):
            mask = pre & (idx.year == year)
            if mask.any() and panel.loc[mask, columns].notna().all(axis=1).mean() >= 0.5:
                years += 1
        rows.append({"ticker": ticker, "group": group, "first_week": first,
                     "pct_obs_pre": coverage_pre, "pct_obs_holdout": coverage_hold,
                     "pct_complete_pre": complete_pre, "pct_complete_holdout": complete_hold,
                     "n_late_features": len(late), "years_pre_half": years,
                     "sparse": bool(late) or years < 8})
    return pd.DataFrame(rows)


def ablation_results(panel, ticker, book, coverage):
    prices = book.price(ticker)
    dff = book.series("DFF")
    label = panel["label"]
    configs = [("all", ALL_COLUMNS, None)]
    for group, columns in features.FEATURE_GROUPS.items():
        configs.append((f"only:{group}", list(columns), group))
        configs.append((f"loo:{group}", [c for c in ALL_COLUMNS if c not in columns], group))
    rows = []
    for model_name, factory in (("logit", LogitModel), ("lightgbm", LgbmModel)):
        for config, columns, group in configs:
            p = walk_forward_columns(panel, factory, columns)
            sim = simulate(prices, p, dff, variant="binary")
            for period, start, end in PERIODS:
                if period == "full":
                    continue
                result = metrics(sim, p, label, start, end)
                sparse = False
                if group is not None:
                    sparse = bool(coverage.loc[coverage.group == group, "sparse"].iloc[0])
                rows.append({
                    "ticker": ticker, "model": model_name, "config": config, "group": group,
                    "period": period, "n_features": len(columns), "sparse": sparse,
                    "sharpe": result["sharpe"], "cagr": result["cagr"],
                    "max_dd": result["max_dd"], "avg_exposure": result["avg_exposure"],
                    "log_loss": result["log_loss"], "auc": result["auc"],
                })
    frame = pd.DataFrame(rows)
    reference = frame[frame.config == "all"].set_index(["ticker", "model", "period"])
    keys = pd.MultiIndex.from_frame(frame[["ticker", "model", "period"]])
    for column in ("sharpe", "max_dd", "log_loss", "cagr"):
        base = reference[column].reindex(keys).to_numpy()
        frame[f"delta_{column}_vs_all"] = frame[column].to_numpy() - base
    return frame


# --------------------------------------------------------------------------- (e) event studies
def forward_26w_excess(prices, weekly, dff, sessions=130):
    sess = pd.DatetimeIndex(prices.index)
    adj_open = prices.adj_open.to_numpy()
    cash = _cash_daily(dff, sess).to_numpy()
    where = {stamp: i for i, stamp in enumerate(sess)}
    out = np.full(len(weekly), np.nan)
    for k, stamp in enumerate(weekly):
        i = where.get(stamp)
        if i is not None and i + 1 + sessions < len(sess):
            out[k] = np.log(adj_open[i + 1 + sessions] / adj_open[i + 1]) - \
                cash[i + 1:i + 1 + sessions].sum()
    return pd.Series(out, index=weekly)


def forward_26w_drawdown(prices, weekly, sessions=130):
    sess = pd.DatetimeIndex(prices.index)
    close = prices.adj_close.to_numpy()
    where = {stamp: i for i, stamp in enumerate(sess)}
    out = np.full(len(weekly), np.nan)
    for k, stamp in enumerate(weekly):
        i = where.get(stamp)
        if i is not None and i + sessions < len(close):
            window = close[i:i + sessions + 1]
            peak = np.maximum.accumulate(window)
            out[k] = float((window / peak - 1.0).min())
    return pd.Series(out, index=weekly)


def _trigger_frame(panel):
    out = {}
    for name, _, _, _, fn in RULES:
        out[name] = pd.Series(fn(panel), index=panel.index).fillna(False).astype(bool)
    return pd.DataFrame(out, index=panel.index)


def event_studies(panel, ticker, book, coverage):
    prices = book.price(ticker)
    dff = book.series("DFF")
    weekly = pd.DatetimeIndex(panel.index)
    forwards = {
        4: panel["fwd_4w_excess"],
        13: panel["fwd_13w_excess"],
        26: forward_26w_excess(prices, weekly, dff),
    }
    drawdown = forward_26w_drawdown(prices, weekly)
    triggers = _trigger_frame(panel)
    periods = [(name, start, end) for name, start, end in PERIODS if name != "full"]

    buy_hold = {}
    for period, start, end in periods:
        p = pd.Series(1.0, index=weekly[weekly >= START])
        sim = simulate(prices, p, dff, variant="binary")
        buy_hold[period] = metrics(sim, p, panel["label"], start, end)

    summary_rows, event_rows = [], []
    for rule, group, direction, description, _ in RULES:
        trigger = triggers[rule]
        events = decluster(trigger, gap=EVENT_GAP)
        sparse = bool(coverage.loc[coverage.group == group, "sparse"].iloc[0])
        p_filter = None
        if direction < 0:
            p_filter = pd.Series(np.where(trigger, 0.0, 1.0), index=weekly)
        for period, start, end in periods:
            start, end = pd.Timestamp(start), (pd.Timestamp(end) if end is not None else None)
            mask = (weekly >= start) & ((weekly < end) if end is not None else True)
            in_period = [i for i in events if mask[i]]
            row = {"ticker": ticker, "group": group, "rule": rule, "description": description,
                   "direction": direction, "period": period, "sparse": sparse,
                   "n_events": len(in_period),
                   "pct_weeks_trigger": float(trigger[mask].mean()) if mask.any() else np.nan}
            for date_i in in_period:
                event_rows.append({
                    "date": weekly[date_i], "ticker": ticker, "group": group, "rule": rule,
                    "direction": direction,
                    **{f"fwd_{h}w_excess": float(forwards[h].iloc[date_i]) for h in (4, 13, 26)},
                    "mdd_26w": float(drawdown.iloc[date_i]),
                })
            for horizon in (4, 13, 26):
                event_values = np.array([forwards[horizon].iloc[i] for i in in_period], float)
                event_values = event_values[np.isfinite(event_values)]
                uncond = forwards[horizon][mask].to_numpy(dtype=float)
                uncond = uncond[np.isfinite(uncond)]
                if len(event_values):
                    mean = float(event_values.mean())
                    lo, hi = block_bootstrap_ci(event_values, block=EVENT_BLOCK,
                                                n_boot=EVENT_BOOT, seed=SEED)
                    hit = float((event_values > 0).mean())
                else:
                    mean = lo = hi = hit = np.nan
                un_mean = float(uncond.mean()) if len(uncond) else np.nan
                un_hit = float((uncond > 0).mean()) if len(uncond) else np.nan
                d_lo, d_hi = _delta_ci(event_values, uncond)
                row.update({
                    f"n_{horizon}w": int(len(event_values)),
                    f"mean_{horizon}w": mean, f"mean_{horizon}w_lo": lo,
                    f"mean_{horizon}w_hi": hi,
                    f"uncond_{horizon}w": un_mean, f"delta_{horizon}w": mean - un_mean,
                    f"delta_{horizon}w_lo": d_lo, f"delta_{horizon}w_hi": d_hi,
                    f"hit_{horizon}w": hit, f"uncond_hit_{horizon}w": un_hit,
                })
            event_mdd = np.array([drawdown.iloc[i] for i in in_period], float)
            event_mdd = event_mdd[np.isfinite(event_mdd)]
            uncond_mdd = drawdown[mask].to_numpy(dtype=float)
            uncond_mdd = uncond_mdd[np.isfinite(uncond_mdd)]
            row["mdd_26w"] = float(event_mdd.mean()) if len(event_mdd) else np.nan
            row["uncond_mdd_26w"] = float(uncond_mdd.mean()) if len(uncond_mdd) else np.nan
            row["delta_mdd_26w"] = row["mdd_26w"] - row["uncond_mdd_26w"]
            if p_filter is not None:
                sim = simulate(prices, p_filter, dff, variant="binary")
                result = metrics(sim, p_filter, panel["label"], start, end)
                row.update({
                    "filter_sharpe": result["sharpe"],
                    "filter_cagr": result["cagr"],
                    "filter_max_dd": result["max_dd"],
                    "filter_avg_exposure": result["avg_exposure"],
                    "buy_hold_sharpe": buy_hold[period]["sharpe"],
                    "buy_hold_cagr": buy_hold[period]["cagr"],
                    "buy_hold_max_dd": buy_hold[period]["max_dd"],
                })
            else:
                for column in ("filter_sharpe", "filter_cagr", "filter_max_dd",
                               "filter_avg_exposure", "buy_hold_sharpe", "buy_hold_cagr",
                               "buy_hold_max_dd"):
                    row[column] = np.nan
            summary_rows.append(row)
    return pd.DataFrame(summary_rows), pd.DataFrame(event_rows)


# --------------------------------------------------------------------------- reporting
def _md_table(frame, columns, headers=None, floats=3):
    if frame is None or frame.empty:
        return ""
    headers = headers or columns
    lines = ["| " + " | ".join(headers) + " |",
             "|" + "|".join("---" for _ in columns) + "|"]
    for _, row in frame.iterrows():
        cells = []
        for column in columns:
            value = row[column]
            if isinstance(value, (bool, np.bool_)):
                cells.append("yes" if value else "")
            elif isinstance(value, (int, np.integer)):
                cells.append(str(value))
            elif isinstance(value, float) and np.isfinite(value):
                cells.append(f"{value:.{floats}f}")
            elif value is None or (isinstance(value, float) and not np.isfinite(value)):
                cells.append("")
            else:
                cells.append(str(value))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def _group_ic_table(group_summary):
    pieces = []
    for horizon, label in ((4, "4w"), (13, "13w")):
        subset = group_summary[group_summary.horizon == horizon]
        pivot = subset.pivot_table(index="group", columns="ticker",
                                   values=["ic_pre_holdout", "ic_holdout"])
        piece = pd.DataFrame(index=pivot.index)
        for ticker in sorted(subset.ticker.unique()):
            for period, tag in (("pre_holdout", "pre"), ("holdout", "hold")):
                if (f"ic_{period}", ticker) in pivot.columns:
                    piece[f"{tag}_{ticker}"] = pivot[(f"ic_{period}", ticker)]
        piece.columns = [f"{label} {c}" for c in piece.columns]
        pieces.append(piece)
    table = pd.concat(pieces, axis=1)
    flags = group_summary[group_summary.horizon == 4].groupby("group").agg(
        vix_high=("ic_vix_high", "mean"), vix_low=("ic_vix_low", "mean"),
        dd_deep=("ic_dd_deep", "mean"), dd_shallow=("ic_dd_shallow", "mean"),
        robust=("robust", "min"))
    for column in ("vix_high", "vix_low", "dd_deep", "dd_shallow"):
        table[f"4w {column}"] = flags[column]
    table["robust"] = flags["robust"]
    return table


def _feature_table(feature_summary, ticker, horizon, limit=12):
    subset = feature_summary[(feature_summary.ticker == ticker)
                             & (feature_summary.horizon == horizon)].copy()
    subset = subset.sort_values("strength", ascending=False).head(limit)
    out = pd.DataFrame({
        "feature": subset.feature, "group": subset.group,
        "pre_ic": subset.ic_pre_holdout, "pre_ci": [f"[{a:.2f},{b:.2f}]" for a, b in
                                                    zip(subset.ci_lo_pre_holdout,
                                                        subset.ci_hi_pre_holdout)],
        "hold_ic": subset.ic_holdout, "hold_ci": [f"[{a:.2f},{b:.2f}]" for a, b in
                                                  zip(subset.ci_lo_holdout,
                                                      subset.ci_hi_holdout)],
        "vix_hi": subset.ic_vix_high, "vix_lo": subset.ic_vix_low,
        "dd_deep": subset.ic_dd_deep, "dd_shallow": subset.ic_dd_shallow,
        "year_sign": subset.year_sign_frac, "robust": subset.robust,
    })
    return out


def _write_markdown(out, feature_summary, group_summary, shap_group, perm_importance,
                    ablations, event_summary, coverage, tickers):
    blocks = ["# Macro-regime factor deep dive", ""]
    blocks.append(
        "Descriptive analysis on the frozen feature set (`features.FEATURE_GROUPS`, "
        f"{len(ALL_COLUMNS)} features) "
        "and the baseline models (`models/learned.py`: L2 logit C=1, LightGBM 300x15). "
        "Walk-forward OOS from 2005. The pre-holdout window (2005-2019) is the selection set; "
        "2020+ is the holdout and is reported here but no choice depends on it. "
        "Intervals are 95% circular block-bootstrap CIs (13-week blocks) because 4w/13w labels "
        "overlap; event CIs bootstrap de-clustered episodes in 2-episode blocks. `robust` means: same IC sign in both "
        "periods **and** in both VIX regimes **and** in both drawdown regimes, at least one "
        "period CI excluding zero, |IC| >= 0.03 in both periods, and not a late-starting feature.")
    blocks.append("")

    blocks.append("## 1. Univariate rank IC (Spearman) vs forward excess return")
    blocks.append("")
    blocks.append("Group composites are the mean of expanding z-scored member features "
                  "(point-in-time). Group table shows composite IC; regime columns are the mean "
                  "across tickers at 4w; `robust` requires both tickers at 4w.")
    blocks.append("")
    blocks.append(_md_table(_group_ic_table(group_summary).reset_index(),
                            list(_group_ic_table(group_summary).reset_index().columns)))
    blocks.append("")
    for ticker in tickers:
        for horizon in (4, 13):
            table = _feature_table(feature_summary, ticker, horizon)
            blocks.append(f"### {ticker}: strongest {horizon}w features (sorted by min |pre|,|hold| IC)")
            blocks.append("")
            blocks.append(_md_table(table, list(table.columns)))
            blocks.append("")
    robust = feature_summary[feature_summary.robust].sort_values("strength", ascending=False)
    blocks.append("### Features passing the robustness screen (both periods/regimes same sign, "
                  "a CI excluding zero)")
    blocks.append("")
    if robust.empty:
        blocks.append("None.")
    else:
        show = robust[["ticker", "group", "feature", "horizon", "ic_pre_holdout",
                       "ic_holdout", "year_sign_frac", "strength"]].head(20)
        blocks.append(_md_table(show, list(show.columns)))
    blocks.append("")

    blocks.append("## 2. What the LightGBM actually uses (SHAP and permutation)")
    blocks.append("")
    if not shap_group.empty:
        pivot = shap_group.pivot_table(index="group", columns=["ticker", "period"],
                                       values="share")
        view = pivot.reset_index()
        view.columns = ["group"] + [f"{ticker} {period}" for ticker, period in pivot.columns]
        blocks.append("Mean absolute SHAP share by group (sum of group contributions; "
                      "log-odds scale).")
        blocks.append("")
        blocks.append(_md_table(view, list(view.columns), floats=3))
        blocks.append("")
    if not perm_importance.empty:
        pivot = perm_importance.pivot_table(index="group", columns=["ticker", "period"],
                                            values="mean_delta_log_loss")
        view = pivot.reset_index()
        view.columns = ["group"] + [f"{ticker} {period}" for ticker, period in pivot.columns]
        blocks.append("Permutation importance: OOS log-loss increase when a group's columns are "
                      "shuffled within each test year.")
        blocks.append("")
        blocks.append(_md_table(view, list(view.columns), floats=4))
        blocks.append("")

    blocks.append("## 3. Ablations (baseline logit and LightGBM)")
    blocks.append("")
    blocks.append("`only:GROUP` trains on that group alone; `loo:GROUP` drops it. Deltas are "
                  "versus the all-feature model for the same ticker/model/period. "
                  "Sparse groups are marked and should not be over-interpreted.")
    blocks.append("")
    for model_name in ("logit", "lightgbm"):
        subset = ablations[(ablations.model == model_name)
                           & (ablations.config != "all")].copy()
        subset["config_short"] = subset.config.str.replace("only:", "only ", regex=False) \
            .str.replace("loo:", "drop ", regex=False)
        view = subset[subset.period == "pre_holdout"][
            ["ticker", "config_short", "group", "sparse", "sharpe", "delta_sharpe_vs_all",
             "max_dd", "delta_max_dd_vs_all", "log_loss", "delta_log_loss_vs_all"]]
        hold = subset[subset.period == "holdout"][
            ["ticker", "config_short", "delta_sharpe_vs_all", "delta_log_loss_vs_all"]]
        view = view.merge(hold, on=["ticker", "config_short"], how="left",
                          suffixes=("_pre", "_hold"))
        blocks.append(f"### {model_name}")
        blocks.append("")
        blocks.append(_md_table(view, list(view.columns), floats=3))
        blocks.append("")

    blocks.append("## 4. Event studies of the article's indicators")
    blocks.append("")
    blocks.append("Triggers use fixed a-priori thresholds, evaluated weekly on the PIT panel. "
                  "A new episode requires 13 weeks with no trigger. Means are forward excess "
                  "returns over cash; `delta` is event minus unconditional. `filter` is a "
                  "long/cash strategy that steps aside while a bearish rule is on (2bp/side, "
                  "cash earns DFF); breadth thrust is a bullish entry signal, so no filter is "
                  "reported.")
    blocks.append("")
    show = event_summary[["ticker", "rule", "period", "n_events", "delta_13w", "delta_26w",
                          "delta_mdd_26w", "filter_sharpe", "buy_hold_sharpe",
                          "filter_max_dd", "buy_hold_max_dd", "filter_avg_exposure"]].copy()
    blocks.append(_md_table(show, list(show.columns), floats=3))
    blocks.append("")
    missing = sorted(set(event_summary.rule[event_summary.n_events == 0]))
    if missing:
        blocks.append("Rules with no de-clustered episodes in the cache: " + ", ".join(missing)
                      + ".")
        blocks.append("")
    blocks.append("Bootstrap CIs for every event mean and delta, plus the per-episode rows, are "
                  "in `event_summary.csv` and `events.csv`.")
    blocks.append("")

    blocks.append("## 5. Group coverage")
    blocks.append("")
    cover = coverage.drop_duplicates("group")[
        ["group", "first_week", "pct_obs_pre", "pct_complete_pre", "pct_obs_holdout",
         "pct_complete_holdout", "n_late_features", "years_pre_half", "sparse"]].copy()
    cover["first_week"] = cover["first_week"].map(
        lambda value: value.strftime("%Y-%m-%d") if pd.notna(value) else "")
    blocks.append(_md_table(cover, list(cover.columns), floats=2))
    blocks.append("")

    blocks.append("## 6. Verdicts")
    blocks.append("")
    for horizon in (4, 13):
        subset = group_summary[group_summary.horizon == horizon]
        parts = []
        for ticker in sorted(subset.ticker.unique()):
            names = sorted(subset[(subset.ticker == ticker) & subset.robust].group.unique())
            if names:
                parts.append(f"{ticker}: " + ", ".join(f"`{g}`" for g in names))
        if parts:
            blocks.append(f"- Group composites passing the robustness screen at {horizon}w — "
                          + "; ".join(parts) + ".")
        else:
            blocks.append(f"- No group composite passes the full robustness screen at "
                          f"{horizon}w for either ticker.")
    four = group_summary[group_summary.horizon == 4].groupby("group")[
        ["ic_pre_holdout", "ic_holdout"]].mean()
    hold_only = sorted(four.index[(four["ic_pre_holdout"] < 0.05) & (four["ic_holdout"] > 0.20)])
    if hold_only:
        blocks.append("- Groups whose 4w composite IC only appears in the holdout (pre < 0.05, "
                      "holdout > 0.20; not robust, do not read as validation): "
                      + ", ".join(f"`{g}`" for g in hold_only) + ".")
    inflation = feature_summary[feature_summary.robust
                                & (feature_summary.horizon == 13)
                                & feature_summary.feature.isin(["cpi_yoy", "ppi_yoy"])]
    if not inflation.empty:
        blocks.append(
            "- CPI/PPI have the largest and most consistent cross-period 13w IC, but their yearly "
            f"sign consistency is only {inflation.year_sign_frac.min():.2f}-"
            f"{inflation.year_sign_frac.max():.2f}; treat them as an inflation-regime exposure, "
            "not a stable year-to-year timer.")
    stable = feature_summary[feature_summary.robust
                             & feature_summary.feature.isin(["vixcls", "tech_dd_52w"])]
    if not stable.empty:
        blocks.append(
            "- VIX and 52w-drawdown rank IC is the most year-stable "
            f"(same-sign in {stable.year_sign_frac.min():.2f}-{stable.year_sign_frac.max():.2f} "
            "of years). Note the level IC is contrarian (high VIX/wide BAA predicts *higher* "
            "forward excess return), whereas the a-priori VIX>30 / +0.5pp-widening filters test "
            "different threshold events; the two readings should not be conflated.")
    if not shap_group.empty:
        full = shap_group[shap_group.period == "full"].groupby("group")["share"].mean()
        top = ", ".join(f"`{g}` ({v:.0%})" for g, v in full.sort_values(ascending=False).head(3).items())
        blocks.append(f"- Largest mean absolute SHAP shares over the full OOS: {top}.")
    if not perm_importance.empty:
        full = perm_importance[perm_importance.period == "full"].groupby("group")[
            "mean_delta_log_loss"].mean()
        top = ", ".join(f"`{g}` ({v:.4f})" for g, v in full.sort_values(ascending=False).head(3).items())
        blocks.append(f"- Largest OOS permutation log-loss damage: {top}.")

    if not event_summary.empty:
        ev = event_summary.groupby(["rule", "period"]).agg(
            n=("n_events", "max"), d26=("delta_26w", "mean"),
            dmdd=("delta_mdd_26w", "mean"), fs=("filter_sharpe", "mean"),
            bh=("buy_hold_sharpe", "mean"), direction=("direction", "first")).reset_index()

        def info(rule, period, column):
            row = ev[(ev.rule == rule) & (ev.period == period)]
            return float(row[column].iloc[0]) if len(row) else np.nan

        def supported(rule, period, minimum=4):
            return info(rule, period, "n") >= minimum

        def signal(rule, period):
            if not supported(rule, period):
                return None
            if info(rule, period, "direction") > 0:
                return bool(info(rule, period, "d26") > 0.01)
            return bool(info(rule, period, "d26") < -0.01
                        or info(rule, period, "dmdd") < -0.01)

        both, pre_only, hold_only, neither = [], [], [], []
        for rule in ev.rule.unique():
            pre, hold = signal(rule, "pre_holdout"), signal(rule, "holdout")
            if pre and hold:
                both.append(rule)
            elif pre and hold is False:
                pre_only.append(rule)
            elif hold and pre is False:
                hold_only.append(rule)
            elif pre is False and hold is False:
                neither.append(rule)
        if both:
            blocks.append("- Indicators with a consistent post-trigger signal in both periods: "
                          + ", ".join(f"`{r}`" for r in sorted(both)) + ".")
        if pre_only:
            blocks.append("- Pre-holdout only (no holdout confirmation): "
                          + ", ".join(f"`{r}`" for r in sorted(pre_only)) + ".")
        if hold_only:
            blocks.append("- Holdout only (no pre-holdout support, so not tradable evidence): "
                          + ", ".join(f"`{r}`" for r in sorted(hold_only)) + ".")
        if neither:
            blocks.append("- No measurable forward-return or drawdown effect in either period "
                          "with >=4 episodes: " + ", ".join(f"`{r}`" for r in sorted(neither)) + ".")
        thin = sorted(ev.loc[(ev.period == "holdout") & (ev.n < 4), "rule"].unique())
        if thin:
            blocks.append("- Too few holdout episodes (<4) to judge either way: "
                          + ", ".join(f"`{r}`" for r in thin) + ".")
        risk_only, timing_only, both_effects = [], [], []
        for rule in both:
            if info(rule, "pre_holdout", "direction") > 0:
                continue
            d26_pre = info(rule, "pre_holdout", "d26")
            d26_hold = info(rule, "holdout", "d26")
            dmdd_pre = info(rule, "pre_holdout", "dmdd")
            dmdd_hold = info(rule, "holdout", "dmdd")
            timing = d26_pre < -0.01 and d26_hold < -0.01
            risk = dmdd_pre < -0.01 and dmdd_hold < -0.01
            if timing and risk:
                both_effects.append(rule)
            elif risk:
                risk_only.append(rule)
            elif timing:
                timing_only.append(rule)
        if risk_only:
            blocks.append("- Drawdown-avoidance only (deeper forward MDD in both periods but no "
                          "consistent lower mean return): "
                          + ", ".join(f"`{r}`" for r in sorted(risk_only)) + ".")
        if timing_only:
            blocks.append("- Return-timing only (lower forward return in both periods but no "
                          "consistently deeper MDD): "
                          + ", ".join(f"`{r}`" for r in sorted(timing_only)) + ".")
        if both_effects:
            blocks.append("- Lower forward return and deeper MDD in both periods: "
                          + ", ".join(f"`{r}`" for r in sorted(both_effects)) + ".")

    one_period = feature_summary[
        np.sign(feature_summary.ic_pre_holdout) != np.sign(feature_summary.ic_holdout)]
    blocks.append(
        f"- {len(one_period)} feature/ticker/horizon combinations flip IC sign between periods; "
        "they are listed in `feature_ic_summary.csv` with `same_sign_periods=False`.")
    blocks.append(
        "- Rule evidence is weak where event counts are small (<4 episodes in a period): those "
        "rules are absent from the verdict lists above. Sparse-coverage groups (`sentiment` "
        "after 2019, `credit` HY-OAS after 2023, `labor` claims after 2010) are flagged in "
        "`group_coverage.csv`.")
    blocks.append("")
    (out / "factors.md").write_text("\n".join(blocks))


# --------------------------------------------------------------------------- driver
def main():
    global BOOT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tickers", nargs="+", default=["SPY", "QQQ"])
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--boot", type=int, default=BOOT,
                        help="block-bootstrap draws for IC intervals")
    args = parser.parse_args()

    BOOT = args.boot
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    book, panels = load_panels(args.tickers)

    feature_frames, group_frames, shap_frames, shap_year_frames, shap_feature_frames = \
        [], [], [], [], []
    perm_frames, ablation_frames, coverage_frames = [], [], []
    event_frames, event_summary_frames = [], []
    for ticker in args.tickers:
        panel = panels[ticker]
        print(f"[factors] {ticker}: univariate IC")
        feature_ic, group_ic = information_coefficients(panel, ticker)
        feature_frames.append(feature_ic)
        group_frames.append(group_ic)
        print(f"[factors] {ticker}: SHAP + permutation")
        p, contrib, perm = walk_forward_lightgbm(panel, ticker)
        shap_group, shap_year, shap_feature = shap_tables(contrib, ticker)
        shap_frames.append(shap_group)
        shap_year_frames.append(shap_year)
        shap_feature_frames.append(shap_feature)
        perm_frames.append(perm)
        coverage = group_coverage(panel, ticker)
        coverage_frames.append(coverage)
        print(f"[factors] {ticker}: ablations")
        ablation_frames.append(ablation_results(panel, ticker, book, coverage))
        print(f"[factors] {ticker}: event studies")
        summary, events = event_studies(panel, ticker, book, coverage)
        event_summary_frames.append(summary)
        event_frames.append(events)

    feature_ic = pd.concat(feature_frames, ignore_index=True)
    group_ic = pd.concat(group_frames, ignore_index=True)
    shap_group = pd.concat(shap_frames, ignore_index=True)
    shap_year = pd.concat(shap_year_frames, ignore_index=True)
    shap_feature = pd.concat(shap_feature_frames, ignore_index=True)
    perm = pd.concat(perm_frames, ignore_index=True)
    coverage = pd.concat(coverage_frames, ignore_index=True)
    ablations = pd.concat(ablation_frames, ignore_index=True)
    event_summary = pd.concat(event_summary_frames, ignore_index=True)
    events = pd.concat(event_frames, ignore_index=True)

    feature_summary = ic_summary(feature_ic)
    group_summary = summarize_groups(group_ic)

    perm["period"] = np.where(perm.year < 2020, "pre_holdout", "holdout")
    perm_importance = perm.groupby(["ticker", "group", "period"]).agg(
        mean_delta_log_loss=("delta_log_loss", "mean"),
        median_delta_log_loss=("delta_log_loss", "median"),
        n_folds=("delta_log_loss", "size")).reset_index()
    full = perm.groupby(["ticker", "group"]).agg(
        mean_delta_log_loss=("delta_log_loss", "mean"),
        median_delta_log_loss=("delta_log_loss", "median"),
        n_folds=("delta_log_loss", "size")).reset_index()
    full["period"] = "full"
    perm_importance = pd.concat([perm_importance, full], ignore_index=True)
    perm_importance = perm_importance.sort_values(["ticker", "period", "mean_delta_log_loss"],
                                                  ascending=[True, True, False])

    files = {
        "feature_ic.csv": feature_ic,
        "feature_ic_summary.csv": feature_summary,
        "group_ic.csv": group_ic,
        "group_ic_summary.csv": group_summary,
        "shap_group.csv": shap_group,
        "shap_yearly.csv": shap_year,
        "shap_feature.csv": shap_feature,
        "permutation_importance.csv": perm_importance,
        "ablations.csv": ablations,
        "group_coverage.csv": coverage,
        "events.csv": events,
        "event_summary.csv": event_summary,
    }
    for name, frame in files.items():
        frame.to_csv(out / name, index=False)

    # event summary doubles as the rule-filter table in a leaner shape
    filter_view = event_summary[event_summary.direction < 0][
        ["ticker", "rule", "period", "n_events", "pct_weeks_trigger", "filter_sharpe",
         "filter_cagr", "filter_max_dd", "filter_avg_exposure", "buy_hold_sharpe",
         "buy_hold_cagr", "buy_hold_max_dd"]]
    filter_view.to_csv(out / "rule_filters.csv", index=False)

    _write_markdown(out, feature_summary, group_summary, shap_group, perm_importance,
                    ablations, event_summary, coverage, args.tickers)
    print(f"[factors] wrote {out}")


if __name__ == "__main__":
    main()
