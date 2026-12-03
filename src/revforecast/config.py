from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

DATA_DIR = ROOT / "data"
RAW_ZIP = DATA_DIR / "online_retail_II.zip"
RAW_XLSX = DATA_DIR / "online_retail_II.xlsx"
TRANSACTIONS = DATA_DIR / "transactions.csv.gz"

OUTPUT_DIR = ROOT / "outputs"
POWERBI_DIR = OUTPUT_DIR / "powerbi"
SITE_DIR = ROOT / "site"
SITE_DATA_DIR = SITE_DIR / "data"

UCI_URL = "https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip"

# forecasting
FORECAST_HORIZON_WEEKS = 12
BACKTEST_ORIGINS = 8
BACKTEST_HORIZON_WEEKS = 4

# churn: a customer counts as churned if they place no order in this many days
CHURN_WINDOW_DAYS = 90
