import pandas as pd

from revforecast import data


def test_clean_handles_both_column_spellings():
    raw = pd.DataFrame({
        "InvoiceNo": ["1", "C2", "3", "4"],
        "StockCode": ["85123A", "85123A", "POST", "22423"],
        "Description": ["Heart", "Heart", "Postage", None],
        "Quantity": [6, -1, 1, 2],
        "InvoiceDate": ["2010-12-01 08:26", "2010-12-02 09:00", "2010-12-01 08:26", "2010-12-03 10:00"],
        "UnitPrice": [2.55, 2.55, 18.0, 0.0],
        "CustomerID": [17850, 17850, 17850, None],
        "Country": ["United Kingdom"] * 4,
    })
    df = data.clean(raw)
    assert list(df["invoice"]) == ["1", "C2"]  # postage and zero-price rows dropped
    assert df["is_return"].tolist() == [False, True]
    assert df["revenue"].round(2).tolist() == [15.3, -2.55]


def test_demo_data_looks_like_the_real_thing(tx):
    assert {"invoice", "stock_code", "revenue", "is_return", "customer_id"} <= set(tx.columns)
    assert tx["invoice_date"].min() < pd.Timestamp("2010-01-01")
    assert tx["is_return"].any() and (~tx["is_return"]).any()
