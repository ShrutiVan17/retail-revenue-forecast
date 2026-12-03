"""Download, load and clean the Online Retail II transactions."""

from __future__ import annotations

import urllib.request
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

from . import config

# Stock codes that are fees, postage or manual adjustments, not products.
NON_PRODUCT_CODES = {
    "POST", "DOT", "M", "D", "C2", "S", "B", "CRUK", "PADS",
    "BANK CHARGES", "AMAZONFEE", "ADJUST", "ADJUST2",
    "TEST001", "TEST002",
}

COLUMN_MAP = {
    "Invoice": "invoice", "InvoiceNo": "invoice",
    "StockCode": "stock_code",
    "Description": "description",
    "Quantity": "quantity",
    "InvoiceDate": "invoice_date",
    "Price": "price", "UnitPrice": "price",
    "Customer ID": "customer_id", "CustomerID": "customer_id",
    "Country": "country",
}


def download(url: str = config.UCI_URL, dest: Path = config.RAW_ZIP) -> Path:
    """Download the UCI zip (about 44 MB) and extract the Excel file."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        print(f"Downloading {url}")
        urllib.request.urlretrieve(url, dest)
    with zipfile.ZipFile(dest) as zf:
        xlsx = [n for n in zf.namelist() if n.lower().endswith(".xlsx")][0]
        zf.extract(xlsx, dest.parent)
        extracted = dest.parent / xlsx
    if extracted != config.RAW_XLSX:
        extracted.replace(config.RAW_XLSX)
    return config.RAW_XLSX


def read_raw_excel(path: Path = config.RAW_XLSX) -> pd.DataFrame:
    """The workbook has one sheet per year. Reading it takes a few minutes."""
    sheets = pd.read_excel(path, sheet_name=None, dtype={"Invoice": str, "StockCode": str})
    return pd.concat(sheets.values(), ignore_index=True)


def clean(raw: pd.DataFrame) -> pd.DataFrame:
    df = raw.rename(columns=COLUMN_MAP)
    missing = set(COLUMN_MAP.values()) - set(df.columns)
    if missing:
        raise ValueError(f"Missing columns: {sorted(missing)}")
    df = df[list(dict.fromkeys(COLUMN_MAP.values()))].copy()

    df["invoice"] = df["invoice"].astype(str).str.strip()
    df["stock_code"] = df["stock_code"].astype(str).str.strip().str.upper()
    df["description"] = df["description"].fillna("").astype(str).str.strip()
    df["country"] = df["country"].fillna("Unknown").astype(str).str.strip()
    df["invoice_date"] = pd.to_datetime(df["invoice_date"])
    df["quantity"] = pd.to_numeric(df["quantity"], errors="coerce")
    df["price"] = pd.to_numeric(df["price"], errors="coerce")
    df["customer_id"] = pd.to_numeric(df["customer_id"], errors="coerce").astype("Int64")

    df = df.dropna(subset=["quantity", "price"])
    df = df[(df["price"] > 0) & (df["quantity"] != 0)]
    df = df[~df["stock_code"].isin(NON_PRODUCT_CODES)]
    df = df.drop_duplicates()

    df["is_return"] = df["invoice"].str.startswith("C") | (df["quantity"] < 0)
    df["revenue"] = df["quantity"] * df["price"]
    df = df.sort_values("invoice_date").reset_index(drop=True)
    return drop_cancelled_orders(df)


def drop_cancelled_orders(df: pd.DataFrame, days: int = 30) -> pd.DataFrame:
    """Remove sale lines that were reversed in full, together with their reversal.

    A cancellation matches the most recent earlier sale line from the same
    customer for the same product and the exact same quantity, within `days`.
    Without this, mistyped orders such as an 80,995-unit order cancelled the
    same day would count as revenue. Partial returns stay as returns.
    """
    keyed = df[df["customer_id"].notna()].copy()
    keyed["cust"] = keyed["customer_id"].astype("int64")
    keyed["qty_abs"] = keyed["quantity"].abs().astype("int64")
    keyed["row"] = keyed.index
    sales = keyed[~keyed["is_return"]].sort_values("invoice_date")
    rets = keyed[keyed["is_return"]].sort_values("invoice_date")
    if sales.empty or rets.empty:
        return df

    matched = pd.merge_asof(
        rets[["invoice_date", "cust", "stock_code", "qty_abs", "row"]],
        sales[["invoice_date", "cust", "stock_code", "qty_abs", "row"]],
        on="invoice_date", by=["cust", "stock_code", "qty_abs"],
        direction="backward", tolerance=pd.Timedelta(days=days), suffixes=("_ret", "_sale"),
    ).dropna(subset=["row_sale"])
    # one cancellation per sale line
    matched = matched.drop_duplicates(subset="row_sale", keep="last")
    drop = set(matched["row_ret"].astype(int)) | set(matched["row_sale"].astype(int))
    return df.drop(index=list(drop)).reset_index(drop=True)


def load_transactions(refresh: bool = False) -> pd.DataFrame:
    """Return cleaned transactions, downloading and caching on first use."""
    if config.TRANSACTIONS.exists() and not refresh:
        df = pd.read_csv(config.TRANSACTIONS, parse_dates=["invoice_date"],
                         dtype={"invoice": str, "stock_code": str})
        df["customer_id"] = df["customer_id"].astype("Int64")
        return df
    if not config.RAW_XLSX.exists():
        download()
    df = clean(read_raw_excel())
    df.to_csv(config.TRANSACTIONS, index=False, compression="gzip")
    return df


def make_demo_transactions(seed: int = 7, n_customers: int = 1200,
                           n_products: int = 250) -> pd.DataFrame:
    """Small synthetic dataset with the same columns, used for tests and offline demos.

    It has weekly noise, a strong Q4 peak and customers who stop buying,
    so every part of the pipeline has something to find. It is not real data.
    """
    rng = np.random.default_rng(seed)
    start, end = pd.Timestamp("2009-12-01"), pd.Timestamp("2011-12-09")
    days = pd.date_range(start, end, freq="D")

    countries = np.array(["United Kingdom", "Germany", "France", "EIRE",
                          "Netherlands", "Spain", "Belgium", "Switzerland"])
    country_p = np.array([0.82, 0.05, 0.04, 0.03, 0.02, 0.02, 0.01, 0.01])
    cust_country = rng.choice(countries, size=n_customers, p=country_p)
    cust_start = rng.integers(0, len(days) - 60, size=n_customers)
    cust_life = rng.exponential(320, size=n_customers).astype(int) + 30
    cust_rate = rng.gamma(2.0, 0.012, size=n_customers)  # orders per day

    words = ["HEART", "LANTERN", "MUG", "BAG", "CANDLE", "FRAME", "CLOCK",
             "TIN", "BUNTING", "CUSHION", "VINTAGE", "RED", "WHITE", "PINK"]
    prod_desc = [" ".join(rng.choice(words, size=3, replace=False)) for _ in range(n_products)]
    prod_price = np.round(rng.lognormal(1.0, 0.6, size=n_products), 2)
    prod_pop = rng.dirichlet(np.ones(n_products) * 0.6)

    rows = []
    invoice_no = 500000
    for d_idx, day in enumerate(days):
        season = 1.0 + 0.9 * np.exp(-((day.dayofyear - 320) / 28) ** 2)
        weekday = 0.25 if day.dayofweek == 5 else 1.0
        active = (cust_start <= d_idx) & (d_idx < cust_start + cust_life)
        p = np.clip(cust_rate * season * weekday, 0, 1)
        buyers = np.flatnonzero(active & (rng.random(n_customers) < p))
        for c in buyers:
            invoice_no += 1
            n_lines = rng.integers(1, 12)
            prods = rng.choice(n_products, size=n_lines, p=prod_pop)
            qty = rng.integers(1, 25, size=n_lines)
            ts = day + pd.Timedelta(minutes=int(rng.integers(8 * 60, 18 * 60)))
            for pid, q in zip(prods, qty):
                rows.append((str(invoice_no), f"{20000 + pid}", prod_desc[pid], int(q), ts,
                             float(prod_price[pid]), 12000 + c, cust_country[c]))
            if rng.random() < 0.03:  # occasional return
                pid = prods[0]
                rows.append((f"C{invoice_no}", f"{20000 + pid}", prod_desc[pid], -1, ts,
                             float(prod_price[pid]), 12000 + c, cust_country[c]))

    raw = pd.DataFrame(rows, columns=["Invoice", "StockCode", "Description", "Quantity",
                                      "InvoiceDate", "Price", "Customer ID", "Country"])
    return clean(raw)
