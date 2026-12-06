"""Frozen model configuration: loading, model factory and reproducible predictions."""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from .. import features
from .baselines import BASELINES
from .calibration import walk_forward_calibrated
from .learned import LgbmModel, LogitModel

CONFIG_PATH = Path(__file__).with_name("frozen.json")

RULE_GROUPS = {
    "sma10m": ["technical"],
    "growth_trend": ["technical", "labor"],
    "credit_rule": ["credit"],
    "vix_rule": ["volatility"],
    "buy_hold": ["technical"],
}
LEARNED = {"logit": LogitModel, "lightgbm": LgbmModel}
RULE = "rule"


def load_config(path=CONFIG_PATH):
    return json.loads(Path(path).read_text())


def column_subset(groups):
    """Feature columns for an ordered list of feature-group names."""
    columns = []
    for group in groups:
        if group not in features.FEATURE_GROUPS:
            raise ValueError(f"unknown feature group {group}")
        columns.extend(features.FEATURE_GROUPS[group])
    return columns


def build_factory(config):
    """Return a zero-argument factory producing a fresh model for one fold."""
    family = config["family"]
    params = dict(config.get("params", {}))
    if family == RULE:
        name = params.pop("rule")
        cls = BASELINES[name]
        return lambda: cls(**params)
    if family == "logit":
        return lambda: LogitModel(**params)
    if family == "lightgbm":
        return lambda: LgbmModel(**params)
    raise ValueError(f"unknown model family {family}")


def exposure_kwargs(config):
    """Keyword arguments for :func:`backtest.simulate` from the config's exposure map."""
    exposure = config.get("exposure", {"type": "binary", "threshold": 0.5})
    out = {"variant": exposure["type"]}
    if exposure["type"] == "binary":
        out["threshold"] = float(exposure.get("threshold", 0.5))
    elif exposure["type"] == "prop":
        out["low"] = float(exposure.get("low", 0.4))
        out["high"] = float(exposure.get("high", 0.6))
    return out


def _with_label(panel, config):
    """Ensure the config's label column exists on a freshly built feature panel."""
    if config.get("label_col") == "label_13w" and "label_13w" not in panel:
        panel = panel.copy()
        excess = panel["fwd_13w_excess"].to_numpy(dtype=float)
        panel["label_13w"] = np.where(np.isfinite(excess), (excess > 0).astype(float), np.nan)
    return panel


def walk_frame(panel, config, stop_year=None):
    """Out-of-sample probabilities for a frozen config, plus calibration diagnostics."""
    panel = _with_label(panel, config)
    family = config["family"]
    if family == RULE:
        model = build_factory(config)()
        p = pd.Series(model.predict_proba(panel), index=panel.index, dtype=float)
        return pd.DataFrame({"p_raw": p, "p_cal": p, "fold": -1,
                             "calibration": "none"}, index=panel.index)
    columns = column_subset(config["groups"])
    calibration = config.get("calibration", {})
    return walk_forward_calibrated(
        panel, build_factory(config), columns,
        label_col=config.get("label_col", "label"),
        purge_weeks=int(config.get("purge_weeks", 4)),
        calibration_years=int(calibration.get("years", 3)),
        method=calibration.get("method", "auto"),
        refit_full=bool(calibration.get("refit_full", True)),
        stop_year=stop_year,
        min_coverage_years=float(config.get("min_coverage_years", 8.0)),
    )


def frozen_predictions(panel, config, stop_year=None):
    """Frozen P(excess > 0) used by both tuning and the final holdout run."""
    return walk_frame(panel, config, stop_year)["p_cal"]


__all__ = [
    "CONFIG_PATH", "RULE_GROUPS", "build_factory", "column_subset", "exposure_kwargs",
    "frozen_predictions", "load_config", "walk_frame",
]
