"""Tail-risk model, set at gate 5.

An event is a close at least 10% below today's dividend-adjusted close within the next 20 trading
days. That is also the stop-loss level, so the event is the stop being hit. Frequency is a binomial
GLM (logistic regression). Severity is a gamma GLM for the loss beyond the 10%, capped at a 100%
loss. Expected loss without a stop is the frequency times (10% plus the expected excess). Read it as
an excess-of-loss layer above a 10% deductible.
"""

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import GammaRegressor
from sklearn.metrics import log_loss, mean_gamma_deviance
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ftse_trading.models import data
from ftse_trading.models.estimators import Clip, logistic

THRESHOLD = 0.10
LOSS_CAP = 1.0
MIN_EXCESS = 1e-4  # a gamma model needs a positive value
C_GRID = [0.0001, 0.0003, 0.003, 0.03]
ALPHA_GRID = [0.1, 1.0, 10.0, 100.0]


def labelled(frame: pd.DataFrame) -> pd.DataFrame:
    """Rows with a tail label, with the event flag, the capped loss and the excess beyond 10%."""
    rows = frame[frame[data.WORST].notna()].copy()
    loss = (-rows[data.WORST].astype(float)).clip(lower=0.0, upper=LOSS_CAP)
    rows["event"] = (loss >= THRESHOLD).astype(int)
    rows["loss"] = np.where(rows["event"] == 1, loss, 0.0)  # the loss the model covers
    rows["excess"] = np.where(rows["event"] == 1, (loss - THRESHOLD).clip(lower=MIN_EXCESS), np.nan)
    return rows


def gamma(alpha: float):
    return make_pipeline(
        Clip(),
        SimpleImputer(strategy="median", keep_empty_features=True),
        StandardScaler(),
        GammaRegressor(alpha=alpha, max_iter=1000),
    )


class TailModel:
    """Frequency and severity fitted on the same rows and the same columns."""

    def __init__(self, columns: list[str], C: float, alpha: float):
        self.columns, self.C, self.alpha = columns, C, alpha

    def fit(self, rows: pd.DataFrame) -> "TailModel":
        rows = labelled(rows)
        x = rows[self.columns].to_numpy()
        self.frequency_ = logistic(self.C).fit(x, rows["event"].to_numpy())
        hit = rows["event"].to_numpy() == 1
        self.severity_ = gamma(self.alpha).fit(x[hit], rows["excess"].to_numpy()[hit])
        return self

    def frequency(self, rows: pd.DataFrame) -> np.ndarray:
        return self.frequency_.predict_proba(rows[self.columns].to_numpy())[:, 1]

    def excess(self, rows: pd.DataFrame) -> np.ndarray:
        return self.severity_.predict(rows[self.columns].to_numpy())

    def expected_loss(self, rows: pd.DataFrame) -> np.ndarray:
        return self.frequency(rows) * (THRESHOLD + self.excess(rows))


def tune(train: pd.DataFrame, columns: list[str], years: list[int]) -> tuple[float, float]:
    """C by mean log loss and alpha by mean gamma deviance over the expanding-window folds."""
    log_losses, deviances = np.zeros(len(C_GRID)), np.zeros(len(ALPHA_GRID))
    for fitting, checking in data.folds(train, years):
        fitting, checking = labelled(fitting), labelled(checking)
        hit = fitting["event"].to_numpy() == 1
        x, seen = fitting[columns].to_numpy(), checking[columns].to_numpy()
        for i, C in enumerate(C_GRID):
            p = logistic(C).fit(x, fitting["event"].to_numpy()).predict_proba(seen)[:, 1]
            log_losses[i] += log_loss(checking["event"], p, labels=[0, 1]) / len(years)
        events = checking["event"].to_numpy() == 1
        for i, alpha in enumerate(ALPHA_GRID):
            model = gamma(alpha).fit(x[hit], fitting["excess"].to_numpy()[hit])
            deviances[i] += mean_gamma_deviance(
                checking["excess"].to_numpy()[events], model.predict(seen[events])
            ) / len(years)
    return C_GRID[int(np.argmin(log_losses))], ALPHA_GRID[int(np.argmin(deviances))]


def shift_intercept(p: np.ndarray, target_share: float) -> float:
    """The logit shift that makes the mean probability equal `target_share`."""
    logit = np.log(np.clip(p, 1e-9, 1 - 1e-9) / (1 - np.clip(p, 1e-9, 1 - 1e-9)))
    low, high = -5.0, 5.0
    for _ in range(60):
        mid = (low + high) / 2
        mean = (1 / (1 + np.exp(-(logit + mid)))).mean()
        low, high = (mid, high) if mean < target_share else (low, mid)
    return (low + high) / 2


def apply_shift(p: np.ndarray, shift: float) -> np.ndarray:
    p = np.clip(p, 1e-9, 1 - 1e-9)
    return 1 / (1 + np.exp(-(np.log(p / (1 - p)) + shift)))
