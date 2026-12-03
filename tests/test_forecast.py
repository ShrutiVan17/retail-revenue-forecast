import pandas as pd

from revforecast import forecast


def test_weekly_series_has_no_partial_weeks(tx):
    y = forecast.weekly_revenue(tx)
    assert y.index.dayofweek.unique().tolist() == [6]  # all Sundays
    assert y.index[-1] <= tx["invoice_date"].max()
    assert (y >= 0).all()


def test_features_never_look_ahead(tx):
    y = forecast.weekly_revenue(tx)
    target = y.index[60]
    feats = forecast.make_features(y.iloc[:60], target)
    assert feats["lag_1"] == y.iloc[59]
    assert feats["lag_52"] == y.loc[target - pd.Timedelta(weeks=52)]


def test_backtest_and_forecast(tx):
    result = forecast.run(tx, horizon=6)
    assert len(result.forecast) == 6
    assert (result.forecast["lower"] <= result.forecast["forecast"]).all()
    assert (result.forecast["forecast"] <= result.forecast["upper"]).all()
    assert set(result.metrics["model"]) == {"seasonal_naive", "moving_average_4w", "ridge", "gradient_boosting"}
    # every backtest origin trains only on weeks before the ones it predicts
    assert (result.backtest["origin"] < result.backtest["week"]).all()
    assert result.metrics["wape"].iloc[0] < 0.5
