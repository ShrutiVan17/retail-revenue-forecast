"""Write model outputs as Power BI / Tableau tables and as JSON for the web dashboard."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from . import config


def _r(x, nd=2):
    return None if pd.isna(x) else round(float(x), nd)


def powerbi_tables(tx: pd.DataFrame, fc, churn, out: Path = config.POWERBI_DIR) -> dict[str, Path]:
    out.mkdir(parents=True, exist_ok=True)
    sales = tx[~tx["is_return"]]

    daily = (tx.assign(date=tx["invoice_date"].dt.normalize())
               .groupby(["date", "country", "is_return"])
               .agg(revenue=("revenue", "sum"), orders=("invoice", "nunique"),
                    units=("quantity", "sum"), customers=("customer_id", "nunique"))
               .reset_index())
    daily["type"] = daily.pop("is_return").map({False: "Sale", True: "Return"})

    weekly = pd.DataFrame({"week_ending": fc.weekly.index, "revenue": fc.weekly.to_numpy(), "series": "Actual"})
    future = fc.forecast.rename(columns={"week": "week_ending", "forecast": "revenue"}).assign(series="Forecast")
    weekly_fc = pd.concat([weekly, future], ignore_index=True)

    products = (sales.groupby(["stock_code", "description"])
                .agg(revenue=("revenue", "sum"), units=("quantity", "sum"), orders=("invoice", "nunique"))
                .reset_index().sort_values("revenue", ascending=False))

    customers = churn.scored[["customer_id", "country", "recency_days", "n_orders", "monetary",
                              "expected_90d_spend", "churn_probability", "revenue_at_risk", "risk_band"]]

    bt = fc.backtest.copy()
    tables = {
        "fact_sales_daily": daily,
        "fact_weekly_forecast": weekly_fc,
        "dim_product": products,
        "dim_customer_risk": customers,
        "model_backtest": bt,
        "model_scores_forecast": fc.metrics,
        "model_scores_churn": churn.metrics,
    }
    paths = {}
    for name, df in tables.items():
        p = out / f"{name}.csv"
        df.to_csv(p, index=False, float_format="%.4f")
        paths[name] = p
    return paths


def dashboard_json(tx: pd.DataFrame, fc, churn, notes: list[dict], retrieval: dict,
                   demo: bool) -> dict:
    sales = tx[~tx["is_return"]].copy()
    sales["month"] = sales["invoice_date"].dt.to_period("M")
    end = tx["invoice_date"].max()
    last12 = sales[sales["invoice_date"] > end - pd.DateOffset(months=12)]
    prior12 = sales[(sales["invoice_date"] <= end - pd.DateOffset(months=12))
                    & (sales["invoice_date"] > end - pd.DateOffset(months=24))]

    # full months only for the monthly charts
    months = sales.groupby("month")["revenue"].sum()
    full_months = [m for m in months.index if m != end.to_period("M")
                   and not (m == tx["invoice_date"].min().to_period("M") and tx["invoice_date"].min().day > 1)]
    top_countries = last12.groupby("country")["revenue"].sum().nlargest(5).index.tolist()
    country_month = (sales.assign(c=sales["country"].where(sales["country"].isin(top_countries), "Other"))
                     .groupby(["month", "c"])["revenue"].sum().unstack(fill_value=0))
    order = top_countries + (["Other"] if "Other" in country_month.columns else [])
    country_month = country_month.loc[full_months, order]

    orders = sales.groupby("month")["invoice"].nunique().loc[full_months]
    aov = (months.loc[full_months] / orders)
    ret = tx[tx["is_return"]].assign(month=lambda d: d["invoice_date"].dt.to_period("M"))
    ret_rate = (ret.groupby("month")["revenue"].sum().abs().reindex(full_months).fillna(0)
                / months.loc[full_months])

    products = (last12.groupby("description")["revenue"].sum().nlargest(10).sort_values())

    f = fc.forecast
    next_total = f["forecast"].sum()
    same_last_year = fc.weekly.reindex(f["week"] - pd.Timedelta(weeks=52)).sum()
    best_fc = fc.metrics.iloc[0]

    s = churn.scored
    bands = (s.groupby("risk_band").agg(customers=("customer_id", "size"),
                                        revenue_at_risk=("revenue_at_risk", "sum"))
             .reindex(["Low", "Medium", "High"]).fillna(0))
    country_risk = s.groupby("country")["revenue_at_risk"].sum().nlargest(6).sort_values()

    bt_best = fc.backtest[fc.backtest["model"] == fc.best_model]

    return {
        "meta": {
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "data_from": f"{tx['invoice_date'].min():%d %b %Y}",
            "data_to": f"{end:%d %b %Y}",
            "rows": int(len(tx)),
            "demo": demo,
            "source": "Synthetic demo data" if demo else "UCI Online Retail II (CC BY 4.0)",
        },
        "kpis": {
            "revenue_last_12m": _r(last12["revenue"].sum(), 0),
            "revenue_growth_12m": _r(last12["revenue"].sum() / prior12["revenue"].sum() - 1, 4)
            if len(prior12) else None,
            "forecast_next_12w": _r(next_total, 0),
            "forecast_low": _r(f["lower"].sum(), 0),
            "forecast_high": _r(f["upper"].sum(), 0),
            "forecast_vs_last_year": _r(next_total / same_last_year - 1, 4) if same_last_year else None,
            "forecast_wape": _r(best_fc["wape"], 4),
            "forecast_model": fc.best_model,
            "customers_scored": int(len(s)),
            "customers_high_risk": int((s["risk_band"] == "High").sum()),
            "revenue_at_risk_90d": _r(s["revenue_at_risk"].sum(), 0),
            "churn_auc": _r(churn.metrics.iloc[0]["roc_auc"], 3),
            "churn_model": churn.best_model,
            "orders_last_12m": int(last12["invoice"].nunique()),
            "active_customers_12m": int(last12["customer_id"].nunique()),
        },
        "weekly": {
            "weeks": [f"{d:%Y-%m-%d}" for d in fc.weekly.index],
            "actual": [_r(v, 0) for v in fc.weekly],
            "fc_weeks": [f"{d:%Y-%m-%d}" for d in f["week"]],
            "forecast": [_r(v, 0) for v in f["forecast"]],
            "lower": [_r(v, 0) for v in f["lower"]],
            "upper": [_r(v, 0) for v in f["upper"]],
            "lower_50": [_r(v, 0) for v in f["lower_50"]],
            "upper_50": [_r(v, 0) for v in f["upper_50"]],
        },
        "backtest": {
            "models": [{"model": r.model, "wape": _r(r.wape, 4), "mape": _r(r.mape, 4),
                        "bias": _r(r.bias, 4)} for r in fc.metrics.itertuples()],
            "best_weeks": [f"{d:%Y-%m-%d}" for d in bt_best["week"]],
            "best_actual": [_r(v, 0) for v in bt_best["actual"]],
            "best_predicted": [_r(v, 0) for v in bt_best["predicted"]],
        },
        "monthly": {
            "months": [str(m) for m in full_months],
            "countries": list(country_month.columns),
            "by_country": {c: [_r(v, 0) for v in country_month[c]] for c in country_month.columns},
            "orders": [int(v) for v in orders],
            "aov": [_r(v, 2) for v in aov],
            "return_rate": [_r(v, 4) for v in ret_rate],
        },
        "products": {"names": [p.title() for p in products.index], "revenue": [_r(v, 0) for v in products]},
        "churn": {
            "metrics": churn.metrics.round(4).to_dict(orient="records"),
            "bands": {"labels": bands.index.tolist(), "customers": [int(v) for v in bands["customers"]],
                      "revenue_at_risk": [_r(v, 0) for v in bands["revenue_at_risk"]]},
            "country_risk": {"countries": country_risk.index.tolist(),
                             "revenue_at_risk": [_r(v, 0) for v in country_risk]},
            "top_customers": [
                {"customer_id": int(r.customer_id), "country": r.country, "recency_days": int(r.recency_days),
                 "orders": int(r.n_orders), "probability": _r(r.churn_probability, 3),
                 "revenue_at_risk": _r(r.revenue_at_risk, 0)}
                for r in s.head(12).itertuples()],
        },
        "notes": notes,
        "retrieval_eval": retrieval,
        **story_views(tx, churn),
    }


def story_views(tx: pd.DataFrame, churn) -> dict:
    """Extra views for the dashboard: calendar, buying hours, bridge, Pareto, cohorts, risk map."""
    sales = tx[~tx["is_return"]].copy()
    end = tx["invoice_date"].max()

    daily = sales.groupby(sales["invoice_date"].dt.normalize())["revenue"].sum()
    calendar = [[f"{d:%Y-%m-%d}", _r(v, 0)] for d, v in daily.items()]

    # orders by weekday and hour (the shop is closed on Saturdays)
    inv = sales.drop_duplicates("invoice")
    wh = inv.groupby([inv["invoice_date"].dt.dayofweek, inv["invoice_date"].dt.hour]).size()
    hours = list(range(int(wh.index.get_level_values(1).min()), int(wh.index.get_level_values(1).max()) + 1))
    heat = [[h, d, int(wh.get((d, h), 0))] for d in range(7) for h in hours]

    # bridge: prior 12 months to last 12 months, by country
    cut = end - pd.DateOffset(months=12)
    last = sales[sales["invoice_date"] > cut].groupby("country")["revenue"].sum()
    prior = sales[(sales["invoice_date"] <= cut)
                  & (sales["invoice_date"] > end - pd.DateOffset(months=24))].groupby("country")["revenue"].sum()
    delta = last.sub(prior, fill_value=0).sort_values(key=abs, ascending=False)
    top = delta.head(5)
    steps = [{"label": c, "value": _r(v, 0)} for c, v in top.items()]
    rest = delta.iloc[5:].sum()
    if abs(rest) > 0:
        steps.append({"label": "Other countries", "value": _r(rest, 0)})
    bridge = {"start": _r(prior.sum(), 0), "end": _r(last.sum(), 0), "steps": steps}

    # Pareto / ABC on products, last 12 months
    prod = sales[sales["invoice_date"] > cut].groupby("stock_code")["revenue"].sum()
    prod = prod[prod > 0].sort_values(ascending=False)
    cum = prod.cumsum() / prod.sum()
    share_items = pd.Series(range(1, len(prod) + 1), index=prod.index) / len(prod)
    idx = sorted(set(list(range(0, len(prod), max(1, len(prod) // 200))) + [len(prod) - 1]))
    abc = pd.cut(cum, [0, 0.8, 0.95, 1.0001], labels=["A", "B", "C"]).value_counts().reindex(["A", "B", "C"])
    pareto = {
        "x": [_r(share_items.iloc[i], 4) for i in idx],
        "y": [_r(cum.iloc[i], 4) for i in idx],
        "n_products": int(len(prod)),
        "abc_counts": {k: int(v) for k, v in abc.items()},
        "top20_share": _r(cum.iloc[max(0, int(len(prod) * 0.2) - 1)], 4),
    }

    # monthly cohorts: share of each first-purchase month still buying k months later
    known = sales[sales["customer_id"].notna()].copy()
    known["m"] = known["invoice_date"].dt.to_period("M")
    first = known.groupby("customer_id")["m"].min().rename("cohort")
    known = known.join(first, on="customer_id")
    known["k"] = (known["m"] - known["cohort"]).apply(lambda x: x.n)
    full_last = end.to_period("M") - 1
    known = known[known["m"] <= full_last]
    counts = known.groupby(["cohort", "k"])["customer_id"].nunique().unstack(fill_value=0)
    counts = counts[counts.index >= known["m"].min() + 1]  # first month mixes in older customers
    counts = counts.iloc[:13, :13]
    cohorts = {
        "cohorts": [str(c) for c in counts.index],
        "sizes": [int(v) for v in counts[0]],
        "cells": [[int(j), int(i), _r(counts.iat[i, j] / counts.iat[i, 0], 4)]
                  for i in range(len(counts)) for j in range(counts.shape[1])
                  if counts.index[i] + j <= full_last],
    }

    s = churn.scored
    sample = s if len(s) <= 1500 else s.sample(1500, random_state=0)
    risk_map = [[int(r.recency_days), _r(r.expected_90d_spend, 0), _r(r.churn_probability, 3),
                 int(r.n_orders), int(r.customer_id), r.country] for r in sample.itertuples()]

    return {"calendar": calendar, "hours": hours, "weekday_hour": heat, "bridge": bridge,
            "pareto": pareto, "cohorts": cohorts, "risk_map": risk_map}


def write_json(obj: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, default=str))
