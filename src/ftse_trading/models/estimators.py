"""The models compared and their small tuning grids. All use fixed seeds."""

from collections.abc import Callable
from dataclasses import dataclass
from itertools import product

import numpy as np
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier
from xgboost import XGBClassifier

from ftse_trading.features import sets
from ftse_trading.models.data import NO_MACRO

SEED = 7
ONE_SIGNAL = "rel_sector_20d"  # the strongest single stock feature in the training-period EDA


class Clip(TransformerMixin, BaseEstimator):
    """Cut each column at its 1st and 99th percentile of the fitting rows."""

    def fit(self, x, y=None):
        self.low_, self.high_ = np.nanquantile(np.asarray(x, dtype=float), [0.01, 0.99], axis=0)
        return self

    def transform(self, x):
        return np.clip(x, self.low_, self.high_)


def logistic(C: float = 0.01):
    return make_pipeline(
        Clip(),
        SimpleImputer(strategy="median", keep_empty_features=True),
        StandardScaler(),
        LogisticRegression(C=C, max_iter=2000),
    )


def tree(**params):
    return DecisionTreeClassifier(random_state=SEED, **params)


def forest(**params):
    return RandomForestClassifier(
        n_estimators=200,
        max_features="sqrt",
        max_samples=0.5,
        n_jobs=-1,
        random_state=SEED,
        **params,
    )


def boosted(**params):
    return XGBClassifier(
        learning_rate=0.02,
        min_child_weight=200,
        subsample=0.7,
        colsample_bytree=0.5,
        reg_lambda=5.0,
        tree_method="hist",
        n_jobs=-1,
        random_state=SEED,
        **params,
    )


def grid(**values) -> list[dict]:
    return [dict(zip(values, combo, strict=True)) for combo in product(*values.values())]


@dataclass(frozen=True)
class Spec:
    make: Callable
    columns: list[str]
    grid: list[dict]


BOOSTED_GRID = grid(max_depth=[2, 3, 5], n_estimators=[200, 600])

# Listed from the simplest to the most complex.
MODELS = {
    "base_rate": Spec(lambda: DummyClassifier(strategy="prior"), [ONE_SIGNAL], [{}]),
    "one_signal": Spec(lambda: logistic(C=1.0), [ONE_SIGNAL], [{}]),
    "logistic": Spec(logistic, sets.FEATURES, grid(C=[0.0003, 0.003, 0.03])),
    "decision_tree": Spec(
        tree, sets.FEATURES, grid(max_depth=[3, 5, 7], min_samples_leaf=[500, 2000])
    ),
    "random_forest": Spec(
        forest, sets.FEATURES, grid(max_depth=[5, 10], min_samples_leaf=[200, 1000])
    ),
    "xgboost": Spec(boosted, sets.FEATURES, BOOSTED_GRID),
    "xgboost_no_macro": Spec(boosted, NO_MACRO, BOOSTED_GRID),
}
