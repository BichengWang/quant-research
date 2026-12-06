"""Learned P(excess > 0) models: imputed L2 logit and a small regularized LightGBM."""

import numpy as np
from lightgbm import LGBMClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

SEED = 1729
LOGIT_C = 1.0
LGBM_PARAMS = dict(
    n_estimators=300,
    learning_rate=0.03,
    num_leaves=15,
    min_child_samples=40,
    colsample_bytree=0.7,
    reg_lambda=1.0,
    random_state=SEED,
    n_jobs=1,
    deterministic=True,
    verbose=-1,
)


class LogitModel:
    def __init__(self, C=LOGIT_C):
        self.C = C
        self.constant = None

    def fit(self, X, y):
        y = np.asarray(y).astype(int)
        if len(np.unique(y)) < 2:
            self.constant = float(y[0]) if len(y) else 0.5
            self.model = None
            return self
        self.constant = None
        self.model = make_pipeline(
            SimpleImputer(strategy="median", keep_empty_features=True),
            StandardScaler(),
            LogisticRegression(C=self.C, max_iter=2000, random_state=SEED),
        )
        self.model.fit(X, y)
        return self

    def predict_proba(self, X):
        if self.constant is not None:
            return np.full(len(X), self.constant)
        return self.model.predict_proba(X)[:, 1]


class LgbmModel:
    def __init__(self, **params):
        self.params = {**LGBM_PARAMS, **params}

    def fit(self, X, y):
        y = np.asarray(y).astype(int)
        if len(np.unique(y)) < 2:
            self.constant = float(y[0]) if len(y) else 0.5
            self.model = None
            return self
        self.constant = None
        self.model = LGBMClassifier(**self.params)
        self.model.fit(X, y)
        return self

    def predict_proba(self, X):
        if self.constant is not None:
            return np.full(len(X), self.constant)
        return self.model.predict_proba(X)[:, 1]
