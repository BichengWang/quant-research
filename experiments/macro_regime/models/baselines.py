"""Fixed, a-priori rule-based timing models. ``predict_proba`` returns P(forward excess > 0)."""

import numpy as np

RULE_THRESHOLDS = {"credit_pp": 0.5, "vix": 30.0}  # frozen before any 2020+ evaluation


class BuyHold:
    def fit(self, X, y=None):
        return self

    def predict_proba(self, X):
        return np.ones(len(X))


class Sma10M:
    """Invest while the close is above its 10-month (210-session) mean."""

    def fit(self, X, y=None):
        return self

    def predict_proba(self, X):
        return (X["tech_above_10m_sma"].fillna(0.0) > 0.5).astype(float).to_numpy()


class GrowthTrend:
    """Growth-trend timing: cash only when unemployment is above its 12-month mean and price < 10m SMA."""

    def fit(self, X, y=None):
        return self

    def predict_proba(self, X):
        cash = (X["unrate_minus_12m_mean"].fillna(0.0) > 0) & \
               (X["tech_above_10m_sma"].fillna(1.0) < 0.5)
        return (~cash).astype(float).to_numpy()


class CreditRule:
    """Cash when the BAA-10y spread widened more than the fixed threshold over 13 weeks."""

    def __init__(self, threshold=RULE_THRESHOLDS["credit_pp"]):
        self.threshold = threshold

    def fit(self, X, y=None):
        return self

    def predict_proba(self, X):
        return (X["baa10y_chg_13w"].fillna(0.0) <= self.threshold).astype(float).to_numpy()


class VixRule:
    """Cash when VIX is above the fixed level."""

    def __init__(self, threshold=RULE_THRESHOLDS["vix"]):
        self.threshold = threshold

    def fit(self, X, y=None):
        return self

    def predict_proba(self, X):
        return (X["vixcls"].fillna(0.0) < self.threshold).astype(float).to_numpy()


BASELINES = {
    "buy_hold": BuyHold,
    "sma10m": Sma10M,
    "growth_trend": GrowthTrend,
    "credit_rule": CreditRule,
    "vix_rule": VixRule,
}
