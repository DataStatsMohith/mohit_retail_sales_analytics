# Retail Customer & Sales Performance Analytics

An end-to-end analysis of two years of sales from a UK online gift retailer:
raw Excel to PostgreSQL, a documented cleaning layer, a star schema, SQL
analysis and a two-page Power BI dashboard.

**Stack:** PostgreSQL 17, Python 3.11 (pandas, psycopg, pytest), Power BI Desktop.

## Headline results

Net sales = gross sales, less cancellations, less sales reversed by a manual credit.

| Measure | Value |
|---|---|
| Net sales (1 Dec 2009 to 9 Dec 2011) | £18.86M |
| Orders | 39,492 |
| Average order value | £495.83 |
| Identified customers | 5,850 |
| Cancellations as % of gross sales | 3.65% |

- Year 2 (Dec 2010 to Nov 2011) net sales grew **1.4%** on year 1. Orders fell
  4.0% and average order value rose 6.2%, so growth came from larger orders.
- September to November produces 36 to 38% of annual sales.
- The top 20% of identified customers produce **77%** of identified net sales.
- 733 repeat customers (3+ orders) have not bought for over six months. A
  win-back scenario is sized in [docs/insights.md](docs/insights.md); even the
  optimistic case is under 1% of yearly sales.

Full findings, with the limits of the analysis: [docs/insights.md](docs/insights.md).

## Dashboard

Power BI file: [powerbi/retail_dashboard.pbix](powerbi/retail_dashboard.pbix).
Every card and chart total was checked against SQL.

![Overview page](docs/screenshots/overview.png)
![Customers page](docs/screenshots/customers.png)

## How the data flows

```
Excel (2 sheets) -> staging -> clean -> model (star schema) -> analysis views -> Power BI
```

| Layer | What it holds | Built by |
|---|---|---|
| `staging` | Raw rows exactly as loaded. Never edited. | `src/load_staging.py` |
| `clean` | Flags and exclusions, each documented and reconciled | `src/clean.py`, `sql/02*.sql` |
| `model` | `fact_sales` plus date, product, customer and country dimensions | `src/build_model.py`, `sql/03_model.sql` |
| `analysis` | Views for KPIs, trends, products, countries, retention, RFM | `src/analyse.py`, `sql/04_analysis.sql` |

## Cleaning decisions

Each rule is explained, with row counts and £ values, in
[docs/cleaning_log.md](docs/cleaning_log.md). In short:

- **Overlap:** the two sheets share 22,523 rows for the same dates. One copy is dropped.
- **Repeated lines** inside a sheet are flagged and excluded by default.
- **Cancellations** (invoice starts with C) are kept and flagged, so gross and net can both be reported.
- **Missing customer ID** (13.6% of net sales) is kept for sales and left out of customer analysis.
- **Zero or negative prices** and **non-product codes** (postage, fees, manual entries and similar) are excluded from product sales, with a full list.
- **Manual-credit reversals:** a sale later cancelled by a manual credit for the same customer and amount is flagged as reversed. Only one-to-one matches are flagged; ambiguous ones are listed and left alone. 14 weaker matches (£1,174.41) are flagged but documented as lower-confidence.

Staging is checked by a test to make sure it is never changed, and row counts and
value reconcile at every step from 1,067,371 raw rows to the final figures.

## Derived categories

The source data has no product categories. Categories here are **derived from
keywords** in product descriptions ([rules](data/reference/category_rules.csv)).
Coverage and a spot check are in [docs/category_report.md](docs/category_report.md).
The spot check of 80 products was judged mostly by Claude (AI); a person
reviewed only the 6 rows flagged as wrong or debatable. It is not an independent
accuracy measure.

## Limits

- No cost or profit data, so nothing here is about profit.
- Categories are derived, not supplied.
- Manual-credit matching is an inference from customer and amount.
- 13.6% of net sales have no customer ID, so customer analysis covers 86%.
- No marketing or stock data, so causes of changes are unknown.
- December 2011 is partial (data ends 9 December) and is excluded from the yearly comparison and trend.

## Run it yourself

1. Install PostgreSQL and Python 3.11. Create a virtual environment and run
   `pip install -r requirements.txt`.
2. Copy `.env.example` to `.env` and fill in your own database password.
   `.env` is ignored by git.
3. Download the dataset (see below) and save it as `data/raw/online_retail_II.xlsx`.
4. From the project root:

```
python src/check_connection.py   # creates the database if needed
python src/profile_raw.py        # docs/raw_data_profile.md
python src/load_staging.py       # staging load (safe to rerun)
python src/clean.py              # clean layer and docs/cleaning_log.md
python src/build_model.py        # star schema and docs/category_report.md
python src/analyse.py            # analysis views and docs/analysis_results.md
python -m pytest                 # about 15 minutes for the full suite
```

5. Open the `.pbix` in Power BI Desktop and update its connection to your
   own database (Home > Transform data > Data source settings), then refresh.

## Data source and citation

UCI Machine Learning Repository, Online Retail II, licensed CC BY 4.0.

Chen, D. (2012). *Online Retail II* [Dataset]. UCI Machine Learning Repository.
https://doi.org/10.24432/C5CG6D

The data file is not included in this repository.

## Project layout

```
data/reference/   rule files used by the cleaning and category steps
docs/             cleaning log, category report, analysis results, insights, screenshots
powerbi/          dashboard file
sql/              staging, cleaning, reversal, model and analysis SQL
src/              Python scripts for each step
tests/            pytest checks for each step
```
