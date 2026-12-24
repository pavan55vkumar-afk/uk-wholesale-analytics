# UK Wholesale Sales & Commercial Performance Analytics

**Thames & Shire Wholesale Ltd** — *Independent Portfolio Project*

An end-to-end commercial analytics platform modelled around a fictional UK national food & drinks wholesaler supplying **restaurants, hotels, pubs & bars, and retail stores** (mirroring commercial challenges faced by **Booker Group**).

> **Synthetic Data Notice:** All company names, transactions, unit costs, gross margins, sales targets, promotional campaigns, pricing histories, and CRM pipeline opportunities are **100% SYNTHETIC**, generated programmatically for demonstration in an independent analytics portfolio project.

---

## Tech Stack

`Python 3` · `Pandas` · `NumPy` · `SQL (SQLite Star Schema)` · `Tableau` · `Excel (.xlsx OpenXML)` · `Power Query (M)` · `Plotly` · `Matplotlib` · `GitHub Actions`

---

## Key Project Highlights

- **£4.04M 2026 YTD Revenue** (+36.4% YoY vs £2.96M FY2025; 99.4% target attainment) across **31,960 validated invoice lines**, **9,132 orders**, **180 accounts**, **80 SKUs**, and **6 UK regions**.
- **Automated Python ETL & Weekly Excel Report** (`src/etl_pipeline.py`) that ingests 103 weekly CSV batches, strips 270 duplicates, imputes 217 missing values (0 remaining), corrects 221 line-revenue formula mismatches (£6,543.21), flags unusual transactions across 5 anomaly rules, exports 12 Tableau-ready CSVs, and builds a formatted 7-tab `.xlsx` executive workbook with live formulas.
- **SQL Analytical Star Schema** (`sql/01_schema.sql` – `05_pricing_margin.sql`) powering Executive KPIs, Customer Profitability/Retention/Cross-Sell, Sales Pipeline, and Pricing/Margin analyses — automatically verified against SQLite (`data/processed/uk_wholesale.db`).
- **4 Interactive Dashboards + Forecasting + Data Quality Audit** — delivered as both an **offline interactive Plotly HTML suite** (`dashboards/index.html`) and a **Tableau Desktop/Public build kit** (`docs/TABLEAU_BUILD_GUIDE.md` + `data/exports/tableau/`).
- **Sales Forecasting & Backtesting** (`src/forecasting.py`) comparing 3 time-series models on a 12-week held-out window (**Ridge Harmonic Regression** selected: **10.39% MAPE / 11.29% WAPE**, forecasting **£1.03M** over the next 12 weeks).
- **Power Query (M) Scripts** (`power_query/`) replicating the ETL and KPI joins directly inside Excel or Power BI.

---

## Architecture

```mermaid
flowchart LR
    A["Raw Weekly CSVs\n(103 batches + DQ issues)"] --> B["Python ETL Pipeline\n(src/etl_pipeline.py)"]
    B --> C["SQLite Star Schema\n(sql/01–05*.sql)"]
    B --> D["Tableau-Ready CSVs\n(data/exports/tableau/)"]
    B --> E["Weekly Excel Report\n(7-tab .xlsx w/ formulas)"]
    B --> F["Forecasting Module\n(src/forecasting.py)"]
    C --> G["Interactive HTML Suite\n(dashboards/index.html)"]
    F --> D
    F --> G
    A --> H["Power Query M\n(Excel / Power BI)"]
```

---

## Dashboard Previews

### 1. Executive Sales Performance
![Monthly Revenue vs Target and Gross Margin](reports/figures/01_executive_revenue_trend.png)

### 2. Pricing & Category Margin Erosion
![Category Margin Shift 2025 vs 2026](reports/figures/02_category_margin_erosion.png)

### 3. B2B Sales Pipeline & Lost Reasons
![Sales Pipeline Overview](reports/figures/03_sales_pipeline.png)

### 4. Weekly Sales Forecast & Backtest
![Weekly Sales Forecast](reports/figures/04_sales_forecast.png)

*(Open [`dashboards/index.html`](dashboards/index.html) locally in any browser for the full interactive 6-tab suite — works 100% offline!)*

---

## Dashboards Covered

| Dashboard | Metrics & Analyses Included |
| :--- | :--- |
| **1. Executive Sales Performance** | Total revenue, gross profit, gross margin %, MoM growth, YoY growth, revenue vs target & attainment %, AOV, top categories, regional performance, customer segment mix (with interactive period filter) |
| **2. Customer Profitability** | Highest revenue accounts, most profitable accounts, low-margin watchlist ("margin drainers"), purchase frequency distribution, inactive 60d+/90d+ customers, quarterly cohort retention heatmap, annual retention (90.3%), Segment × Category cross-sell penetration matrix |
| **3. Sales Pipeline** | New business opportunities, overall & segment conversion rate (42.8%), expected revenue (£2.03M), weighted pipeline value (£946.7k), lost opportunities & reasons, sales rep performance leaderboard |
| **4. Pricing & Margin Analysis** | Product-level margins (80 SKUs), supplier cost inflation vs list price increases, discount band impact, promo vs baseline margin, YoY margin erosion waterfall bridge (-182 bps), 52 actionable SKU pricing recommendations (£81.5k est. annual GP uplift) |
| **5. Forecasting (Bonus)** | 3-model comparison (Seasonal Naive, Damped Trend Decomp, Ridge Harmonic Regression) evaluated with MAE, RMSE, MAPE, WAPE & Bias % on a 12-week holdout + 12-week forward forecast with 80%/95% prediction intervals |
| **6. Data Quality & ETL Audit** | Deduplication log, missing-value imputation audit, revenue formula validation, multi-rule anomaly breakdown, flagged transaction sample |

---

## Repository Structure

```text
uk-wholesale-analytics/
├── .github/workflows/ci.yml        # Automated GitHub Actions pipeline verification
├── dashboards/
│   ├── index.html                  # Offline interactive 6-tab Plotly dashboard suite
│   └── assets/plotly.min.js        # Local Plotly bundle for zero-CDN viewing
├── data/
│   ├── raw/                        # Master dims + 103 weekly CSVs (with injected DQ issues)
│   ├── processed/                  # Cleaned tables, SQLite DB, forecast & audit outputs
│   └── exports/
│       ├── excel/Thames_Shire_Weekly_Sales_Report.xlsx
│       └── tableau/                # 12 clean star-schema CSVs ready for Tableau
├── docs/
│   └── TABLEAU_BUILD_GUIDE.md      # Relationships, calculated fields & wireframe guide
├── power_query/
│   ├── clean_weekly_sales.pq       # Power Query M ingestion & cleaning script
│   ├── merge_targets_and_kpis.pq   # Monthly actuals vs targets merge query
│   └── README.md
├── reports/
│   ├── EXECUTIVE_SALES_REPORT.md   # Commercial KPI commentary & action plan
│   └── figures/                    # Static high-res charts embedded in README
├── sql/
│   ├── 01_schema.sql               # Star-schema DDL
│   ├── 02_executive_kpis.sql
│   ├── 03_customer_profitability.sql
│   ├── 04_pipeline_analysis.sql
│   └── 05_pricing_margin.sql
└── src/
    ├── generate_synthetic_data.py  # Generates all clearly labelled synthetic data
    ├── xlsx_writer.py              # Zero-dependency formatted OpenXML .xlsx writer
    ├── etl_pipeline.py             # Weekly batch ETL, validation, anomaly flagging & Excel report
    ├── build_db_and_verify_sql.py  # Builds SQLite warehouse & executes every SQL query
    ├── forecasting.py              # 3-model time-series benchmark & 12-week forecast
    ├── build_dashboards.py         # Builds offline interactive HTML dashboard suite
    └── generate_readme_charts.py   # Exports static PNG figures for GitHub
```

---

## Reproduce Locally

```bash
pip install pandas numpy matplotlib plotly

python3 src/generate_synthetic_data.py
python3 src/etl_pipeline.py
python3 src/build_db_and_verify_sql.py
python3 src/forecasting.py
python3 src/build_dashboards.py
python3 src/generate_readme_charts.py
```

Then open:
- **Interactive Dashboards:** `dashboards/index.html`
- **Weekly Excel Report:** `data/exports/excel/Thames_Shire_Weekly_Sales_Report.xlsx`
- **Executive Commentary:** `reports/EXECUTIVE_SALES_REPORT.md`
- **Tableau Build Guide:** `docs/TABLEAU_BUILD_GUIDE.md`

---

## How to Present on Your CV

> **UK Wholesale Sales & Commercial Performance Analytics** *(Independent Portfolio Project)*  
> *Python, Pandas, SQL, Tableau, Excel, Power Query*
> - Developed an interactive commercial dashboard suite (Tableau-ready star schema & Plotly) analysing revenue, gross profit, customer profitability, pipeline health, product pricing, and sales trends across 31,960+ validated wholesale transactions.
> - Automated weekly CSV ingestion, deduplication, missing-value imputation, revenue formula validation, anomaly flagging, and recurring 7-tab Excel reporting using Python, Pandas, and Power Query (M).
> - Investigated pricing, discounting, and supplier cost inflation to explain -182 bps YoY margin erosion, identifying 52 SKU-level pricing interventions (~£81.5k est. annual GP uplift) and 52 cross-sell whitespace accounts.
> - Built and backtested a 12-week weekly revenue forecasting pipeline (10.4% MAPE) and produced an executive sales report with KPI commentary, variance explanations, and prioritized commercial recommendations.
