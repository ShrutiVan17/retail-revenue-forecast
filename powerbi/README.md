# Power BI report

The pipeline writes seven tables to `outputs/powerbi/`. The same files are published with the
live dashboard under `data/powerbi/`, so the report can also load them straight from the web.

| Table | Grain | Used for |
| --- | --- | --- |
| `fact_sales_daily` | date × country × sale/return | revenue, orders, returns, trends |
| `fact_weekly_forecast` | week (actual + 12 forecast weeks) | forecast line with 80% range |
| `dim_customer_risk` | customer | churn probability, revenue at risk |
| `dim_product` | product | top products |
| `model_scores_forecast` | model | backtest WAPE / MAPE per model |
| `model_scores_churn` | model | ROC-AUC, PR-AUC per model |
| `model_backtest` | model × origin × week | predicted vs actual in backtests |

## Build steps

1. Run `python -m revforecast.pipeline` (or download the CSVs from the live site).
2. Power BI Desktop → Get data → Text/CSV, load all seven files. To load from the web instead,
   use Get data → Web with `https://shrutivan17.github.io/retail-revenue-forecast/data/powerbi/<table>.csv`.
3. In Power Query set `date` and `week_ending` to Date, money columns to Fixed decimal.
4. Create the `Date` table and the measures from `measures.dax`. Mark `Date` as a date table.
5. Relationships: `Date[Date]` 1→* `fact_sales_daily[date]` and `Date[Date]` 1→* `fact_weekly_forecast[week_ending]`.

## Pages

**Overview**
- Cards: Revenue Last 12M (with Revenue Growth 12M), Forecast Next 12W (with Forecast Range Text),
  Best Model WAPE, Revenue At Risk 90D, High Risk Customers, Churn Model AUC.
- Line chart: x = `fact_weekly_forecast[week_ending]`, y = Actual Weekly Revenue and Forecast Weekly Revenue.
  On the forecast series turn on Error bars with Forecast Lower / Forecast Upper as the bounds and
  "Error band" style to draw the 80% range.
- Clustered bar: `model_scores_forecast[model]` by WAPE, sorted ascending.

**Sales**
- Stacked column: Date[Month] by Gross Revenue, legend = country (Top N filter = 5 on the legend).
- Bar: `dim_product[description]` by revenue, Top N = 10.
- Three small line/column charts: Orders, Average Order Value, Return Rate by month.
- Slicers: country, date range.

**Customers**
- Column chart: `dim_customer_risk[risk_band]` by Customers Scored (colors: Low green, Medium orange, High red).
- Bar: country by Revenue At Risk 90D.
- Table: customer_id, country, recency_days, n_orders, churn_probability, revenue_at_risk,
  sorted by revenue_at_risk, with a data bar on revenue_at_risk.

Save the report as `powerbi/retail_revenue_forecast.pbix` and add a screenshot to `docs/` for the README.
