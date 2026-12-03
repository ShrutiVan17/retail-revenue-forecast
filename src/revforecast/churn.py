"""Customer churn risk and revenue at risk.

A customer is labelled churned at a cutoff date if they place no order in the
next CHURN_WINDOW_DAYS days. Validation is out-of-time: the model is trained
on a cutoff 180 days before the end of the data and tested on a cutoff 90
days before the end, so it is always judged on a later period than it saw.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler

from . import config

FEATURES = ["recency_days", "tenure_days", "n_orders", "monetary", "avg_order_value",
            "orders_per_month", "n_products", "spend_last_90", "orders_last_90",
            "return_rate", "is_uk"]


def customer_features(tx: pd.DataFrame, cutoff: pd.Timestamp, lookback_days: int = 365) -> pd.DataFrame:
    """Features for customers who bought in the year before the cutoff."""
    hist = tx[(tx["invoice_date"] < cutoff) & tx["customer_id"].notna()]
    sales = hist[~hist["is_return"]]
    recent = sales[sales["invoice_date"] >= cutoff - pd.Timedelta(days=lookback_days)]
    active_ids = recent["customer_id"].unique()
    sales = sales[sales["customer_id"].isin(active_ids)]

    g = sales.groupby("customer_id")
    f = pd.DataFrame({
        "last_order": g["invoice_date"].max(),
        "first_order": g["invoice_date"].min(),
        "n_orders": g["invoice"].nunique(),
        "monetary": g["revenue"].sum(),
        "n_products": g["stock_code"].nunique(),
        "country": g["country"].agg(lambda s: s.mode().iat[0]),
    })
    f["recency_days"] = (cutoff - f["last_order"]).dt.days
    f["tenure_days"] = (cutoff - f["first_order"]).dt.days
    f["avg_order_value"] = f["monetary"] / f["n_orders"]
    f["orders_per_month"] = f["n_orders"] / np.maximum(f["tenure_days"] / 30.4, 1)

    last90 = sales[sales["invoice_date"] >= cutoff - pd.Timedelta(days=90)].groupby("customer_id")
    f["spend_last_90"] = last90["revenue"].sum().reindex(f.index).fillna(0)
    f["orders_last_90"] = last90["invoice"].nunique().reindex(f.index).fillna(0)

    returns = hist[hist["is_return"]].groupby("customer_id")["revenue"].sum().abs()
    returns = returns.reindex(f.index).fillna(0)
    f["return_rate"] = returns / (f["monetary"] + returns)
    f["is_uk"] = (f["country"] == "United Kingdom").astype(int)
    # what a customer spends in a typical 90 days, used for revenue at risk
    f["expected_90d_spend"] = f["monetary"] / np.maximum(f["tenure_days"], 90) * 90
    return f


def labels(tx: pd.DataFrame, cutoff: pd.Timestamp, window: int = config.CHURN_WINDOW_DAYS) -> pd.Series:
    future = tx[(tx["invoice_date"] >= cutoff)
                & (tx["invoice_date"] < cutoff + pd.Timedelta(days=window))
                & ~tx["is_return"]]
    return pd.Series(1, index=pd.Index(future["customer_id"].dropna().unique(), name="customer_id"))


def build_dataset(tx: pd.DataFrame, cutoff: pd.Timestamp) -> pd.DataFrame:
    f = customer_features(tx, cutoff)
    bought = labels(tx, cutoff)
    f["churned"] = (~f.index.isin(bought.index)).astype(int)
    return f


def candidate_models():
    log_scale = FunctionTransformer(np.log1p)
    return {
        "logistic_regression": make_pipeline(log_scale, StandardScaler(),
                                             LogisticRegression(max_iter=2000, C=0.5)),
        "gradient_boosting": HistGradientBoostingClassifier(
            max_iter=200, learning_rate=0.05, max_leaf_nodes=15,
            min_samples_leaf=20, l2_regularization=1.0, random_state=0),
    }


@dataclass
class ChurnResult:
    metrics: pd.DataFrame
    best_model: str
    scored: pd.DataFrame
    train_cutoff: pd.Timestamp
    test_cutoff: pd.Timestamp
    score_date: pd.Timestamp


def run(tx: pd.DataFrame, window: int = config.CHURN_WINDOW_DAYS) -> ChurnResult:
    end = tx["invoice_date"].max().normalize() + pd.Timedelta(days=1)
    test_cutoff = end - pd.Timedelta(days=window)
    train_cutoff = test_cutoff - pd.Timedelta(days=window)

    train = build_dataset(tx, train_cutoff)
    test = build_dataset(tx, test_cutoff)
    X_train, y_train = train[FEATURES].clip(lower=0), train["churned"]
    X_test, y_test = test[FEATURES].clip(lower=0), test["churned"]

    rows, fitted = [], {}
    for name, model in candidate_models().items():
        model.fit(X_train, y_train)
        p = model.predict_proba(X_test)[:, 1]
        top = np.argsort(-p)[: max(1, len(p) // 5)]
        rows.append({
            "model": name,
            "roc_auc": roc_auc_score(y_test, p),
            "pr_auc": average_precision_score(y_test, p),
            "brier": brier_score_loss(y_test, p),
            "precision_top_20pct": y_test.to_numpy()[top].mean(),
            "churn_rate": y_test.mean(),
            "n_test_customers": len(y_test),
        })
        fitted[name] = model
    metrics = pd.DataFrame(rows).sort_values("roc_auc", ascending=False).reset_index(drop=True)
    best = metrics.iloc[0]["model"]

    # refit on both labelled snapshots, then score everyone active at the end of the data
    final = candidate_models()[best]
    both = pd.concat([train, test])
    final.fit(both[FEATURES].clip(lower=0), both["churned"])
    now = customer_features(tx, end)
    now["churn_probability"] = final.predict_proba(now[FEATURES].clip(lower=0))[:, 1]
    now["revenue_at_risk"] = now["churn_probability"] * now["expected_90d_spend"]
    now["risk_band"] = pd.cut(now["churn_probability"], [0, 0.4, 0.7, 1.0],
                              labels=["Low", "Medium", "High"], include_lowest=True).astype(str)
    scored = now.sort_values("revenue_at_risk", ascending=False).reset_index()
    return ChurnResult(metrics, best, scored, train_cutoff, test_cutoff, end)
