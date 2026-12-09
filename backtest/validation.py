"""Is a backtest's edge real? Significance, selection-bias and look-ahead checks.

* `probabilistic_sharpe` and `min_track_record`: Bailey and López de Prado (2012), "The Sharpe
  Ratio Efficient Frontier", with skewness and kurtosis of the returns.
* `deflated_sharpe`: Bailey and López de Prado (2014); the chance a selected Sharpe beats the best
  of `n_trials` unskilled trials.
* `pbo`: the probability of backtest overfitting by combinatorially symmetric cross-validation
  (Bailey, Borwein, López de Prado and Zhu, 2017).
* `cpcv` and `walk_forward`: pick the best configuration on each training split and keep only
  what it earns out of sample, on skfolio's combinatorial purged and walk-forward splits.
* `spa`: Hansen's (2005) test for superior predictive ability of the best of many strategies over a
  benchmark, from the `arch` package; `sharpe_interval`: a stationary-bootstrap confidence interval.
* `lookahead`: re-runs a strategy on truncated panels and reports any decision that changes.

Return matrices are sessions × configurations of daily returns. Sharpe ratios are annualized with
252 sessions unless noted.
"""

from itertools import combinations
from math import e, sqrt
from statistics import NormalDist

import numpy as np
import pandas as pd

EULER_GAMMA = 0.5772156649015329
YEAR = 252


def moments(r: np.ndarray) -> tuple[float, float, float]:
    """Per-session Sharpe, skewness and (non-excess) kurtosis."""
    centered = r - r.mean()
    m2 = float(np.mean(centered ** 2))
    return (float(r.mean() / r.std(ddof=1)), float(np.mean(centered ** 3) / m2 ** 1.5),
            float(np.mean(centered ** 4) / m2 ** 2))


def probabilistic_sharpe(returns, benchmark: float = 0.0) -> float:
    """Probability that the true annualized Sharpe exceeds `benchmark`, given non-normal returns."""
    r = np.asarray(returns, float)
    sr, g3, g4 = moments(r)
    spread = sqrt(max(1 - g3 * sr + (g4 - 1) / 4 * sr * sr, 1e-12))
    return NormalDist().cdf((sr - benchmark / sqrt(YEAR)) * sqrt(len(r) - 1) / spread)


def min_track_record(returns, benchmark: float = 0.0, confidence: float = 0.95) -> float:
    """Sessions of returns like these needed before the Sharpe beats `benchmark` with `confidence`."""
    r = np.asarray(returns, float)
    sr, g3, g4 = moments(r)
    excess = sr - benchmark / sqrt(YEAR)
    if excess <= 0:
        return float("inf")
    return 1 + (1 - g3 * sr + (g4 - 1) / 4 * sr * sr) * (NormalDist().inv_cdf(confidence) / excess) ** 2


def deflated_sharpe(r: np.ndarray, trial_sharpes: list[float], n_trials: int) -> dict:
    """Probability that the selected Sharpe beats the best of `n_trials` unskilled trials."""
    sr, g3, g4 = moments(np.asarray(r, float))
    sharpes = np.array([s for s in trial_sharpes if np.isfinite(s)]) / sqrt(YEAR)
    out = {"n_trials": n_trials, "sharpe": sr * sqrt(YEAR), "skew": g3, "kurtosis": g4, "dsr": None}
    if len(sharpes) < 2 or n_trials < 2:
        return out
    z = NormalDist().inv_cdf
    sr0 = float(np.std(sharpes, ddof=1)) * ((1 - EULER_GAMMA) * z(1 - 1 / n_trials)
                                            + EULER_GAMMA * z(1 - 1 / (n_trials * e)))
    spread = sqrt(max(1 - g3 * sr + (g4 - 1) / 4 * sr * sr, 1e-12))
    out.update(expected_max_sharpe=sr0 * sqrt(YEAR),
               dsr=NormalDist().cdf((sr - sr0) * sqrt(len(r) - 1) / spread))
    return out


def block_sharpe(count: np.ndarray, total: np.ndarray, squares: np.ndarray) -> np.ndarray:
    """Annualized Sharpe from summed counts, sums and sums of squares (last axis: configurations)."""
    mean = total / count
    variance = (squares - count * mean ** 2) / (count - 1)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(variance > 0, mean / np.sqrt(variance) * sqrt(YEAR), 0.0)


def pbo(returns: pd.DataFrame | np.ndarray, splits: int = 16) -> dict:
    """Probability of backtest overfitting by CSCV.

    The sessions are cut into `splits` equal blocks (trailing sessions dropped). For every half of the
    blocks, the configuration with the best in-sample Sharpe is ranked among all configurations on the
    other half. PBO is the share of those splits where it lands at or below the median. Also returns
    the out-of-sample Sharpe of each pick, the share of picks that lost money, and the slope of
    out-of-sample on in-sample Sharpe across splits (negative means the best in sample did worse).
    """
    m = np.asarray(returns, float)
    if splits < 2 or splits % 2 or m.ndim != 2 or m.shape[1] < 2:
        raise ValueError("need an even number of splits and a sessions × configurations matrix with 2+ columns")
    size = m.shape[0] // splits
    if size < 2:
        raise ValueError("too few sessions for that many splits")
    blocks = m[:size * splits].reshape(splits, size, -1)
    count, total, squares = np.full(splits, float(size)), blocks.sum(axis=1), (blocks ** 2).sum(axis=1)
    logits, chosen_in, chosen_out = [], [], []
    k = m.shape[1]
    for train in combinations(range(splits), splits // 2):
        mask = np.zeros(splits, bool)
        mask[list(train)] = True
        inside = block_sharpe(count[mask].sum(), total[mask].sum(axis=0), squares[mask].sum(axis=0))
        outside = block_sharpe(count[~mask].sum(), total[~mask].sum(axis=0), squares[~mask].sum(axis=0))
        best = int(np.argmax(inside))
        rank = (outside < outside[best]).sum() + 0.5 * ((outside == outside[best]).sum() - 1) + 1
        omega = rank / (k + 1)
        logits.append(np.log(omega / (1 - omega)))
        chosen_in.append(inside[best])
        chosen_out.append(outside[best])
    logits, chosen_in, chosen_out = map(np.array, (logits, chosen_in, chosen_out))
    slope = np.polyfit(chosen_in, chosen_out, 1)[0] if np.ptp(chosen_in) else float("nan")
    return {"pbo": float(np.mean(logits <= 0)), "splits": len(logits), "configurations": k,
            "median_logit": float(np.median(logits)), "oos_sharpe_median": float(np.median(chosen_out)),
            "probability_of_loss": float(np.mean(chosen_out < 0)), "degradation_slope": float(slope)}


def select_out_of_sample(returns: pd.DataFrame, folds) -> list[tuple[int, list[np.ndarray]]]:
    """For each (train, tests) fold, the configuration with the best training Sharpe and its test rows."""
    m = returns.to_numpy(float)
    out = []
    for train, tests in folds:
        rows = m[train]
        sharpe = block_sharpe(np.float64(len(rows)), rows.sum(axis=0), (rows ** 2).sum(axis=0))
        out.append((int(np.argmax(sharpe)), tests))
    return out


def cpcv(returns: pd.DataFrame, folds: int = 6, test_folds: int = 2, purge: int = 0, embargo: int = 0) -> dict:
    """Combinatorial purged cross-validation of picking the best configuration (López de Prado, 2018).

    Each split picks the configuration with the best training Sharpe (training sessions within `purge`
    sessions of a test fold are dropped, and `embargo` sessions after it). Its test-fold returns are
    stitched into complete out-of-sample paths; the result has every path's annualized Sharpe and
    how often each configuration was picked.
    """
    from skfolio.model_selection import CombinatorialPurgedCV

    cv = CombinatorialPurgedCV(n_folds=folds, n_test_folds=test_folds, purged_size=purge, embargo_size=embargo)
    m = returns.to_numpy(float)
    paths = np.full((cv.n_test_paths, len(m)), np.nan)
    path_ids = cv.get_path_ids()
    picks = select_out_of_sample(returns, cv.split(m))
    for (pick, tests), ids in zip(picks, path_ids):
        for test, path in zip(tests, ids):
            paths[path, test] = m[test, pick]
    sharpes = np.array([(p.mean() / p.std(ddof=1)) * sqrt(YEAR) for p in paths])
    counts = pd.Series([returns.columns[p] for p, _ in picks]).value_counts()
    return {"paths": len(sharpes), "path_sharpes": sharpes.tolist(), "sharpe_mean": float(sharpes.mean()),
            "sharpe_std": float(sharpes.std(ddof=1)) if len(sharpes) > 1 else 0.0,
            "picks": {str(k): int(v) for k, v in counts.items()}}


def walk_forward(returns: pd.DataFrame, train: int, test: int, expanding: bool = False, purge: int = 0) -> dict:
    """Pick the best training configuration on rolling windows and stitch the following test windows.

    Returns the out-of-sample return series and the configuration picked for each test window.
    """
    from skfolio.model_selection import WalkForward

    splitter = WalkForward(test_size=test, train_size=train, expand_train=expanding, purged_size=purge)
    m = returns.to_numpy(float)
    picks = select_out_of_sample(returns, ((tr, [te]) for tr, te in splitter.split(m)))
    pieces, windows = [], []
    for pick, (te,) in picks:
        pieces.append(pd.Series(m[te, pick], index=returns.index[te]))
        windows.append({"start": returns.index[te[0]], "end": returns.index[te[-1]], "pick": returns.columns[pick]})
    oos = pd.concat(pieces).rename("walk_forward")
    return {"returns": oos, "windows": windows, "sharpe": float(oos.mean() / oos.std(ddof=1) * sqrt(YEAR))}


def spa(benchmark, models: pd.DataFrame, reps: int = 1000, block: int | None = None, seed: int = 0) -> dict:
    """Hansen's SPA test that no model's mean daily return beats the benchmark's (arch's implementation).

    Small p-values reject that null after accounting for having searched all the models.
    """
    from arch.bootstrap import SPA, optimal_block_length

    bench = np.asarray(benchmark, float)
    losses = -models.to_numpy(float)
    if block is None:
        block = max(1, round(float(optimal_block_length(bench - models.mean(axis=1).to_numpy())["stationary"].iloc[0])))
    test = SPA(-bench, losses, block_size=block, reps=reps, seed=seed)
    test.compute()
    p = test.pvalues
    best = int(np.argmax(models.mean().to_numpy()))
    return {"lower": float(p["lower"]), "consistent": float(p["consistent"]), "upper": float(p["upper"]),
            "block": block, "best": str(models.columns[best])}


def sharpe_interval(returns, size: float = 0.95, reps: int = 2000, block: float | None = None, seed: int = 0) -> dict:
    """Stationary-bootstrap percentile interval for the annualized Sharpe (block length from Politis-White)."""
    from arch.bootstrap import StationaryBootstrap, optimal_block_length

    r = np.asarray(returns, float)
    if block is None:
        block = max(1.0, float(optimal_block_length(r)["stationary"].iloc[0]))
    bootstrap = StationaryBootstrap(block, r, seed=seed)
    low, high = bootstrap.conf_int(lambda x: np.array([x.mean() / x.std(ddof=1) * sqrt(YEAR)]),
                                   reps=reps, method="percentile", size=size)[:, 0]
    return {"sharpe": float(r.mean() / r.std(ddof=1) * sqrt(YEAR)), "low": float(low), "high": float(high),
            "size": size, "block": block}


def lookahead(strategy, panel, cutoffs: int = 12, tolerance: float = 1e-9) -> pd.DataFrame:
    """Decisions that change when the panel ends at a cutoff, i.e. that used later data.

    The cutoffs are `cutoffs` evenly spaced decision days of the full run (after the first fifth of
    the panel when there are any, to clear warm-up). On each, the strategy is re-run on the panel
    through that day and every earlier decision of the full run is compared, including ones the
    truncated run did not make. On the cutoff itself, only decisions both runs make are compared: the
    truncated run cannot know whether another session follows in the same week or month, which a
    trading calendar legitimately tells the full run. Returns one row per mismatch (empty when the
    strategy is causal on these cutoffs).
    """
    full = strategy.weights(panel)
    decided = full.notna().any(axis=1).to_numpy()
    late = decided & (np.arange(len(full)) >= len(full) // 5)
    days = full.index[late if late.any() else decided]
    if not len(days):
        raise ValueError("the strategy made no decisions to check")
    picks = days[np.unique(np.linspace(0, len(days) - 1, min(cutoffs, len(days))).round().astype(int))]
    rows = []
    for cutoff in picks:
        truncated = strategy.weights(panel.window(end=cutoff))
        before = full.loc[:cutoff]
        if not truncated.index.equals(before.index):
            raise ValueError("strategy weights must cover the panel's sessions")
        compare = before.notna().any(axis=1)
        compare.iloc[-1] &= bool(truncated.iloc[-1].notna().any())
        a, b = before[compare].fillna(0.0), truncated[compare].reindex(columns=before.columns).fillna(0.0)
        diff = (a - b).abs() > tolerance
        for day, symbol in zip(*np.nonzero(diff.to_numpy())):
            rows.append((cutoff, a.index[day], a.columns[symbol], a.iat[day, symbol], b.iat[day, symbol]))
    return pd.DataFrame(rows, columns=["cutoff", "day", "symbol", "full", "truncated"])
