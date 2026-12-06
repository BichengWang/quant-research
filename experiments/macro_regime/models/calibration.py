"""Nested walk-forward probability calibration and reliability diagnostics.

Every model is trained only on rows whose forward label was already realised before the
test fold starts (``purge_weeks`` >= label horizon).  Calibration uses the last
``calibration_years`` of the training window: the base model that produced the calibration
inputs is fitted without those years, so the calibrator never sees in-sample predictions.
The frozen configuration then refits the base model on the full training window and applies
that fold's calibrator to the test year.
"""

import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score

from ..backtest import folds

MIN_BASE_ROWS = 100
MIN_CAL_ROWS = 30
ISOTONIC_MIN = 150
PROB_MIN, PROB_MAX = 0.01, 0.99


class IdentityCalibrator:
    method = "identity"

    def predict(self, p):
        return np.asarray(p, dtype=float)


class PlattCalibrator:
    """Sigmoid scaling on the logit of the base probability."""

    method = "platt"

    def __init__(self):
        self.model = None

    @staticmethod
    def _logit(p):
        p = np.clip(np.asarray(p, dtype=float), 1e-6, 1 - 1e-6)
        return np.log(p / (1.0 - p))

    def fit(self, p, y):
        self.model = LogisticRegression(C=1e6, max_iter=1000, solver="lbfgs")
        self.model.fit(self._logit(p).reshape(-1, 1), np.asarray(y).astype(int))
        return self

    def predict(self, p):
        if self.model is None:
            return np.asarray(p, dtype=float)
        out = self.model.predict_proba(self._logit(p).reshape(-1, 1))[:, 1]
        return np.clip(out, PROB_MIN, PROB_MAX)


class IsotonicCalibrator:
    method = "isotonic"

    def __init__(self):
        self.model = None

    def fit(self, p, y):
        self.model = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0)
        self.model.fit(np.asarray(p, dtype=float), np.asarray(y, dtype=float))
        return self

    def predict(self, p):
        if self.model is None:
            return np.asarray(p, dtype=float)
        return np.clip(self.model.predict(np.asarray(p, dtype=float)), PROB_MIN, PROB_MAX)


def fit_calibrator(p, y, method="auto", context=None):
    """Fit a calibrator on out-of-sample base predictions.

    ``method`` is ``"auto"`` (isotonic with enough rows, else Platt), ``"isotonic"``,
    ``"platt"`` or ``"none"``.  ``context`` is diagnostics only (fold metadata for tests).
    """
    y = np.asarray(y).astype(int)
    if method == "none" or len(p) < MIN_CAL_ROWS or len(np.unique(y)) < 2:
        return IdentityCalibrator()
    if method == "auto":
        method = "isotonic" if len(p) >= ISOTONIC_MIN else "platt"
    if method == "isotonic":
        return IsotonicCalibrator().fit(p, y)
    if method == "platt":
        return PlattCalibrator().fit(p, y)
    raise ValueError(f"unknown calibration method {method}")


def usable_columns(panel, train_index, columns, min_coverage_years=8.0):
    """Drop features without enough point-in-time history inside the training window.

    A feature must start no later than ``max(window start, last - min_coverage_years)``
    (with a 60-day publication tolerance) and be populated on at least half of the window.
    This admits ticker-limited history (QQQ technicals start at its 1999 inception) while
    excluding series that only begin mid-window, so median imputation cannot manufacture
    signal for e.g. HY OAS (2023) or NAAIM (2024).
    """
    first_train = panel.index[train_index[0]]
    last = panel.index[train_index[-1]]
    required_start = max(first_train, last - pd.DateOffset(years=min_coverage_years))
    required_start = required_start + pd.Timedelta(days=60)
    keep = []
    for column in columns:
        values = panel[column].iloc[train_index]
        first = values.first_valid_index()
        if first is None or first > required_start:
            continue
        if values.notna().sum() < 0.5 * len(values):
            continue
        keep.append(column)
    return keep


def walk_forward_calibrated(panel, factory, columns, label_col="label", purge_weeks=4,
                            calibration_years=3, method="auto", refit_full=True,
                            start_year=2005, stop_year=None, min_coverage_years=8.0):
    """Yearly expanding-window walk-forward with calibration fitted inside each fold.

    Returns a frame aligned to ``panel.index`` with ``p_raw`` (full-window base model),
    ``p_cal``, the fold's test year and the calibration method used.  Test rows after
    ``stop_year`` stay NaN, so selection code can never see the holdout.
    """
    dates = pd.DatetimeIndex(panel.index)
    label = panel[label_col].to_numpy(dtype=float)
    out = pd.DataFrame({"p_raw": np.nan, "p_cal": np.nan, "fold": -1, "calibration": ""},
                       index=dates)
    for year, train_idx, test_idx in folds(dates, start_year=start_year,
                                           purge_weeks=purge_weeks):
        if stop_year is not None and year > stop_year:
            break
        train_idx = train_idx[np.isfinite(label[train_idx])]
        if len(train_idx) < MIN_BASE_ROWS:
            continue
        used = usable_columns(panel, train_idx, columns, min_coverage_years)
        if not used:
            continue
        test_start = dates[test_idx[0]]
        cutoff = test_start - pd.DateOffset(years=calibration_years)
        is_cal = dates[train_idx] >= cutoff
        cal_idx, base_idx = train_idx[is_cal], train_idx[~is_cal]

        test_x = panel.iloc[test_idx][used]
        if (len(base_idx) >= MIN_BASE_ROWS and len(cal_idx) >= MIN_CAL_ROWS
                and len(np.unique(label[cal_idx].astype(int))) > 1):
            base_model = factory().fit(panel.iloc[base_idx][used],
                                       label[base_idx].astype(int))
            cal_input = base_model.predict_proba(panel.iloc[cal_idx][used])
            calibrator = fit_calibrator(
                cal_input, label[cal_idx], method,
                context={"fold": year, "test_start": test_start,
                         "calibration_dates": dates[cal_idx]})
            if refit_full:
                model = factory().fit(panel.iloc[train_idx][used],
                                      label[train_idx].astype(int))
            else:
                model = base_model
        else:
            calibrator = IdentityCalibrator()
            model = factory().fit(panel.iloc[train_idx][used],
                                  label[train_idx].astype(int))

        p_raw = model.predict_proba(test_x)
        out.loc[dates[test_idx], "p_raw"] = p_raw
        out.loc[dates[test_idx], "p_cal"] = calibrator.predict(p_raw)
        out.loc[dates[test_idx], "fold"] = year
        out.loc[dates[test_idx], "calibration"] = calibrator.method
    return out


def reliability(p, y, bins=10):
    """Decile reliability table (mean predicted vs realised) and expected calibration error."""
    frame = pd.DataFrame({"p": np.asarray(p, dtype=float), "y": np.asarray(y, dtype=float)})
    frame = frame.replace([np.inf, -np.inf], np.nan).dropna()
    if frame.empty:
        empty = pd.DataFrame(columns=["bucket", "n", "mean_p", "mean_y", "gap"])
        return empty, np.nan
    p, y = frame.p.to_numpy(), frame.y.to_numpy()
    try:
        bucket = pd.qcut(p, bins, duplicates="drop", labels=False)
        if pd.Series(bucket).nunique() < 2:
            raise ValueError
    except (ValueError, IndexError):
        bucket = pd.cut(p, bins, labels=False, include_lowest=True)
    labels = pd.Series(bucket, index=frame.index, name="bucket")
    grouped = frame.groupby(labels, observed=True)
    table = grouped.agg(n=("p", "size"), mean_p=("p", "mean"), mean_y=("y", "mean"))
    table["gap"] = (table.mean_p - table.mean_y).abs()
    total = table.n.sum()
    ece = float((table.n / total * table.gap).sum()) if total else np.nan
    table = table.reset_index()
    return table, ece


def calibration_stats(p, y):
    """Brier, log loss, AUC and decile ECE for one prediction vector."""
    frame = pd.DataFrame({"p": np.asarray(p, dtype=float), "y": np.asarray(y, dtype=float)})
    frame = frame.replace([np.inf, -np.inf], np.nan).dropna()
    if frame.empty:
        return {"n": 0, "brier": np.nan, "log_loss": np.nan, "auc": np.nan, "ece": np.nan}
    y = frame.y.astype(int).to_numpy()
    p = frame.p.clip(1e-6, 1 - 1e-6).to_numpy()
    _, ece = reliability(p, y)
    auc = float(roc_auc_score(y, p)) if len(np.unique(y)) > 1 else np.nan
    return {
        "n": int(len(frame)),
        "brier": float(brier_score_loss(y, p)),
        "log_loss": float(log_loss(y, p, labels=[0, 1])),
        "auc": auc,
        "ece": ece,
    }


def horizon_label(panel, horizon_weeks):
    """Binary label for the requested horizon (4w uses ``label``, 13w the long excess)."""
    if horizon_weeks <= 4:
        return panel["label"]
    if "label_13w" in panel:
        return panel["label_13w"]
    excess = panel["fwd_13w_excess"].to_numpy(dtype=float)
    return pd.Series(np.where(np.isfinite(excess), (excess > 0).astype(float), np.nan),
                     index=panel.index)
