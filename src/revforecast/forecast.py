"""Weekly revenue forecasting with a rolling-origin backtest.

Four models compete: two baselines (seasonal naive, 4-week moving average)
and two learned models (ridge regression, gradient boosting) that use lag,
rolling and calendar features. The model with the lowest backtest WAPE is
refit on all history and used for the forward forecast. The 50% and 80%
intervals come from that model's own backtest errors at each horizon step.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from . import config

MIN_HISTORY = 12


def weekly_revenue(tx: pd.DataFrame) -> pd.Series:
    """Gross product sales per week (weeks end on Sunday), partial weeks dropped."""
    sales = tx.loc[~tx["is_return"]].set_index("invoice_date")["revenue"]
    weekly = sales.resample("W-SUN").sum()
    first_day, last_day = tx["invoice_date"].min(), tx["invoice_date"].max()
    if (weekly.index[0] - first_day.normalize()).days < 6:
        weekly = weekly.iloc[1:]
    if weekly.index[-1].normalize() > last_day.normalize():
        weekly = weekly.iloc[:-1]
    weekly.name = "revenue"
    return weekly.astype(float)


def make_features(history: pd.Series, target_week: pd.Timestamp) -> dict:
    v = history.to_numpy()
    feats = {f"lag_{k}": v[-k] for k in range(1, 5)}
    feats["roll_mean_4"] = v[-4:].mean()
    feats["roll_mean_12"] = v[-12:].mean()
    feats["lag_52"] = history.get(target_week - pd.Timedelta(weeks=52), np.nan)
    week = target_week.isocalendar().week
    feats["week_sin"] = np.sin(2 * np.pi * week / 52.18)
    feats["week_cos"] = np.cos(2 * np.pi * week / 52.18)
    xmas = pd.Timestamp(target_week.year, 12, 25)
    feats["weeks_to_xmas"] = float(np.clip((xmas - target_week).days / 7, -2, 20))
    return feats


def _training_matrix(y: pd.Series) -> tuple[pd.DataFrame, np.ndarray]:
    rows = [make_features(y.iloc[:i], y.index[i]) for i in range(MIN_HISTORY, len(y))]
    return pd.DataFrame(rows), y.iloc[MIN_HISTORY:].to_numpy()


class SeasonalNaive:
    name = "seasonal_naive"

    def fit(self, y):
        return self

    def predict_next(self, history, week):
        last_year = history.get(week - pd.Timedelta(weeks=52), np.nan)
        return float(last_year) if pd.notna(last_year) else float(history.iloc[-4:].mean())


class MovingAverage:
    name = "moving_average_4w"

    def fit(self, y):
        return self

    def predict_next(self, history, week):
        return float(history.iloc[-4:].mean())


class FeatureModel:
    def __init__(self, name, estimator):
        self.name = name
        self.estimator = estimator
        self.columns = None

    def fit(self, y):
        X, target = _training_matrix(y)
        self.columns = list(X.columns)
        self.estimator.fit(X, target)
        return self

    def predict_next(self, history, week):
        X = pd.DataFrame([make_features(history, week)])[self.columns]
        return float(max(self.estimator.predict(X)[0], 0.0))


def candidate_models():
    return [
        SeasonalNaive(),
        MovingAverage(),
        FeatureModel("ridge", make_pipeline(SimpleImputer(strategy="median"),
                                            StandardScaler(), Ridge(alpha=3.0))),
        FeatureModel("gradient_boosting", HistGradientBoostingRegressor(
            max_iter=300, learning_rate=0.05, max_leaf_nodes=8,
            min_samples_leaf=5, l2_regularization=1.0, random_state=0)),
    ]


def recursive_forecast(model, history: pd.Series, horizon: int) -> pd.Series:
    hist = history.copy()
    preds = {}
    for _ in range(horizon):
        week = hist.index[-1] + pd.Timedelta(weeks=1)
        yhat = model.predict_next(hist, week)
        preds[week] = yhat
        hist = pd.concat([hist, pd.Series({week: yhat})])
    return pd.Series(preds, name="forecast")


def backtest(y: pd.Series, origins: int = config.BACKTEST_ORIGINS,
             horizon: int = config.BACKTEST_HORIZON_WEEKS) -> pd.DataFrame:
    """Rolling-origin backtest: every model is refit at each origin."""
    records = []
    last_origin = len(y) - horizon
    origin_idx = range(last_origin - (origins - 1) * horizon, last_origin + 1, horizon)
    for o in origin_idx:
        train, test = y.iloc[:o], y.iloc[o:o + horizon]
        for model in candidate_models():
            model.fit(train)
            pred = recursive_forecast(model, train, len(test))
            for step, (week, actual) in enumerate(test.items(), start=1):
                records.append({"model": model.name, "origin": train.index[-1], "week": week,
                                "step": step, "actual": actual, "predicted": pred[week]})
    return pd.DataFrame(records)


def score(bt: pd.DataFrame) -> pd.DataFrame:
    def _metrics(g):
        err = g["predicted"] - g["actual"]
        return pd.Series({
            "wape": err.abs().sum() / g["actual"].abs().sum(),
            # weeks with zero sales (the Christmas shutdown) are left out of MAPE
            "mape": (err.abs() / g["actual"].abs()).replace(np.inf, np.nan).mean(),
            "bias": err.sum() / g["actual"].abs().sum(),
            "mae": err.abs().mean(),
        })
    out = bt.groupby("model")[["predicted", "actual"]].apply(_metrics)
    return out.sort_values("wape").reset_index()


@dataclass
class ForecastResult:
    weekly: pd.Series
    forecast: pd.DataFrame
    backtest: pd.DataFrame
    metrics: pd.DataFrame
    best_model: str
    notes: dict = field(default_factory=dict)


def run(tx: pd.DataFrame, horizon: int = config.FORECAST_HORIZON_WEEKS) -> ForecastResult:
    y = weekly_revenue(tx)
    bt = backtest(y)
    metrics = score(bt)
    best = metrics.iloc[0]["model"]

    # interval from the best model's percentage errors at each step
    best_bt = bt[bt["model"] == best]
    pct_err = (best_bt["actual"] - best_bt["predicted"]) / best_bt["predicted"].clip(lower=1)
    lo_q, q25, q75, hi_q = np.quantile(pct_err, [0.1, 0.25, 0.75, 0.9])

    model = next(m for m in candidate_models() if m.name == best).fit(y)
    point = recursive_forecast(model, y, horizon)
    fc = pd.DataFrame({
        "week": point.index,
        "forecast": point.to_numpy(),
        "lower": (point * (1 + lo_q)).clip(lower=0).to_numpy(),
        "upper": (point * (1 + hi_q)).to_numpy(),
        "lower_50": (point * (1 + q25)).clip(lower=0).to_numpy(),
        "upper_50": (point * (1 + q75)).to_numpy(),
    })
    return ForecastResult(weekly=y, forecast=fc, backtest=bt, metrics=metrics, best_model=best)
