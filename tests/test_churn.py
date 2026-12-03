from revforecast import churn


def test_out_of_time_split_and_scores(tx):
    res = churn.run(tx)
    assert res.train_cutoff < res.test_cutoff < res.score_date
    assert res.metrics["roc_auc"].iloc[0] > 0.6
    s = res.scored
    assert s["churn_probability"].between(0, 1).all()
    assert (s["revenue_at_risk"] >= 0).all()
    assert s["revenue_at_risk"].is_monotonic_decreasing


def test_features_ignore_future_orders(tx):
    cutoff = tx["invoice_date"].min() + (tx["invoice_date"].max() - tx["invoice_date"].min()) / 2
    f = churn.customer_features(tx, cutoff)
    assert (f["last_order"] < cutoff).all()
    assert (f["recency_days"] >= 0).all()
