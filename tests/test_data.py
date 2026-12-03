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


def test_full_cancellations_are_removed_but_partial_returns_kept():
    raw = pd.DataFrame({
        "Invoice": ["100", "C101", "102", "C103"],
        "StockCode": ["23843", "23843", "22423", "22423"],
        "Description": ["Paper Craft", "Paper Craft", "Cake Stand", "Cake Stand"],
        "Quantity": [80995, -80995, 4, -1],
        "InvoiceDate": ["2011-12-09 09:15", "2011-12-09 09:27", "2011-12-01 10:00", "2011-12-05 10:00"],
        "Price": [2.08, 2.08, 12.75, 12.75],
        "Customer ID": [16446, 16446, 17850, 17850],
        "Country": ["United Kingdom"] * 4,
    })
    df = data.clean(raw)
    assert list(df["invoice"]) == ["102", "C103"]
    assert df.loc[~df["is_return"], "revenue"].sum() == 51.0
