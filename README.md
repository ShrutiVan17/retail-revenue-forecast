# Retail Revenue Forecast

Forecasting next quarter's revenue for a UK online retailer, finding the customers most likely to
stop buying, and putting both in a dashboard that a sales or planning team could actually use.

**Live dashboard:** https://shrutivan17.github.io/retail-revenue-forecast/

The data is the [Online Retail II](https://archive.ics.uci.edu/dataset/502/online+retail+ii)
dataset from UCI: about 1.07 million invoice lines from a UK gift-ware wholesaler, December 2009
to December 2011.

## What it answers

1. **How much revenue should we expect in the next 12 weeks?** A weekly forecast with an 80% range.
2. **Can we trust that number?** Every model is tested on 8 rolling 4-week windows it never saw,
   and the forecast uses whichever model had the lowest error.
3. **Which customers are about to go quiet, and how much money is that?** A churn model scores
   each active customer, and revenue at risk = churn probability × the customer's typical 90-day spend.
4. **Why did revenue move in a given month?** Each month gets a short written note (change vs last
   month and last year, the country and product behind the change). You can search these notes
   from the dashboard, or ask the API, which can pass the matching notes to an LLM.

## Results

From the full dataset (1,012,534 lines after cleaning). Numbers come from the latest
`build and publish dashboard` run, which prints them in its job summary.

| Forecast backtest, 8 rolling 4-week windows | WAPE | MAPE |
| --- | --- | --- |
| **Ridge regression (chosen)** | **15.1%** | 16.9% |
| Same week last year | 17.3% | 19.7% |
| 4-week moving average | 20.1% | 20.1% |
| Gradient boosting | 20.1% | 20.5% |

- Next 12 weeks: **£1.80M**, 80% range £1.42M to £2.32M, up 8.5% on the same weeks a year earlier.
- Churn (out-of-time test on 4,298 customers): ROC-AUC **0.76**, PR-AUC 0.73. Of the customers the
  model ranked in its top 20%, 77% did stop ordering, against a 49% base rate.
- **942** customers are high risk, with **£662K** of expected revenue at risk over the next 90 days.
- 830 of 3,766 products (22%) make 80% of revenue.

Gradient boosting lost to a simple ridge model here. With about 100 weekly points there is not
enough history for trees to learn the seasonal shape, and the honest backtest shows it.

## How it works

```
UCI zip ──> clean ──> weekly revenue ──> backtest 4 models ──> best model ──> 12-week forecast + range
                 └──> customer features at a cutoff ──> churn model (train on T-180, test on T-90) ──> score today
                 └──> monthly notes ──> TF-IDF search (+ optional LLM answer)
all outputs ──> dashboard.json (website) + CSV tables (Power BI / Tableau)
```

**Cleaning.** Drops postage, bank charges, manual adjustments and zero-price rows, and exact
duplicate lines. Orders that were cancelled in full (same customer, product and quantity reversed
within 30 days) are removed together with their cancellation, so mistakes like an 80,995-unit
order reversed the same day don't count as revenue. Partial returns stay in as returns.

**Forecasting** (`src/revforecast/forecast.py`). Weekly gross product revenue. Two baselines
(same week last year, 4-week moving average) compete with ridge regression and gradient boosting
built on lag 1–4, lag 52, 4 and 12-week rolling means, week-of-year and weeks-to-Christmas
features. Multi-week forecasts are made recursively. The 50% and 80% ranges come from the chosen
model's own backtest errors, so they widen if the model has been unreliable.

**Churn** (`src/revforecast/churn.py`). A customer counts as churned if they place no order in the
next 90 days. Features: recency, tenure, order count, spend, average order value, order frequency,
product variety, last-90-day activity, return rate. The model is trained at one cutoff and tested
at a later one, which is closer to how it would be used than a random split. Logistic regression
and gradient boosting are compared on ROC-AUC, PR-AUC and precision in the top 20%.

**Q&A** (`src/revforecast/assistant.py`). Retrieval over the generated notes with TF-IDF. If
`LLM_API_BASE`, `LLM_API_KEY` and `LLM_MODEL` are set (any OpenAI-compatible endpoint, including a
local Ollama model), the API sends the top notes to the LLM and asks for a short answer that
cites them. Without a key it returns the best matching note, so nothing breaks.

## Run it

```bash
pip install -r requirements.txt
make run      # downloads the data on first run (~44 MB), then about a minute
make site     # dashboard at http://localhost:8080
make api      # REST API at http://localhost:8000/docs
make test
```

No internet? `make demo` runs the whole pipeline on a small synthetic dataset with the same columns.

API:

```bash
curl localhost:8000/forecast
curl localhost:8000/customers/at-risk?limit=5
curl -X POST localhost:8000/ask -H "Content-Type: application/json" \
     -d '{"question": "Why did revenue drop in January 2011?"}'
```

Docker: `make docker`.

`make slides` draws a 11-slide carousel (1080×1350 PNGs and a PDF) from the latest results.
The build also publishes them at `/linkedin/` on the live site.

## Power BI

The pipeline also writes star-schema tables to `outputs/powerbi/`. `powerbi/measures.dax` has the
DAX measures (12-month growth, forecast range, revenue at risk) and `powerbi/README.md` has the
page layout. The same CSVs are published with the website, so Power BI or Tableau can load them
straight from the web.

## Project layout

```
src/revforecast/   data.py · forecast.py · churn.py · assistant.py · export.py · pipeline.py · api.py
site/              dashboard page (ECharts): forecast fan, revenue bridge, Pareto, calendar
                   heatmap, cohort retention, churn risk map; deployed to GitHub Pages by Actions
powerbi/           DAX measures and report guide
tests/             pytest, runs on every push
```

## Limits

- Two years of weekly data is not much history; the lag-52 feature only exists for the second year.
- The Christmas shutdown weeks have almost no sales, which pulls down any December error metric.
- Revenue at risk is an expectation, not a promise; it is most useful for ranking who to contact first.

Data: Online Retail II by Daqing Chen, UCI Machine Learning Repository, CC BY 4.0.
