# Tableau Desktop / Public Build Guide

This guide explains how to connect **Tableau Desktop** or **Tableau Public** directly to the cleaned star-schema CSV exports in `data/exports/tableau/` to build all 4 interactive dashboards (plus Forecasting).

> **Data Notice:** All CSVs in `data/exports/tableau/` contain clearly labelled **SYNTHETIC** data (`data_source = "SYNTHETIC"`) for an independent portfolio project.

---

## 1. Data Model (Tableau Relationships)

Connect `fact_sales.csv` as the primary logical table, then relate:

| Related CSV | Relationship Key | Cardinality |
| :--- | :--- | :--- |
| `dim_customers.csv` | `customer_id = customer_id` | Many-to-One |
| `dim_products.csv` | `sku = sku` | Many-to-One |
| `dim_sales_reps.csv` | `sales_rep_id = sales_rep_id` | Many-to-One |
| `dim_promotions.csv` | `promo_code = promo_code` | Many-to-One (left) |
| `fact_targets.csv` | `month_start`, `region`, `customer_segment` | Separate Logical Relation / Blend |

Load `fact_pipeline.csv`, `fact_price_history.csv`, `fact_pricing_recommendations.csv`, `fact_forecast.csv`, and `data_quality_audit.csv` as additional data sources for Dashboards 3, 4, Forecast, and Audit tabs.

---

## 2. Core Calculated Fields (Copy-Paste Ready)

```tableau
// Gross Margin %
SUM([gross_profit]) / NULLIF(SUM([line_revenue]), 0)

// Average Order Value (AOV)
SUM([line_revenue]) / COUNTD([order_id])

// Target Attainment % (when blended/related with fact_targets)
SUM([line_revenue]) / SUM([fact_targets].[target_revenue_gbp])

// MoM Revenue Growth % (Table Calc — Compute Using: Order Date Month)
(SUM([line_revenue]) - LOOKUP(SUM([line_revenue]), -1)) / ABS(LOOKUP(SUM([line_revenue]), -1))

// YoY Revenue Growth % (Table Calc — Compute Using: Order Date Month)
(SUM([line_revenue]) - LOOKUP(SUM([line_revenue]), -12)) / ABS(LOOKUP(SUM([line_revenue]), -12))

// Days Since Last Order (LOD — Customer Profitability)
DATEDIFF('day', {FIXED [customer_id] : MAX([order_date])}, {MAX([order_date])})

// Account Health Status
IF [Days Since Last Order] >= 90 THEN "Inactive (90d+)"
ELSEIF [Days Since Last Order] >= 60 THEN "At Risk (60-89d)"
ELSEIF {FIXED [customer_id] : SUM([gross_profit]) / SUM([line_revenue])} < 0.145 THEN "Low-Margin Watch"
ELSE "Healthy"
END

// Weighted Pipeline Value (fact_pipeline data source)
[deal_value_gbp] * [probability]

// Pipeline Win Conversion Rate
SUM(IF [status] = "Closed Won" THEN 1 ELSE 0 END)
/ NULLIF(SUM(IF [status] IN ("Closed Won", "Closed Lost") THEN 1 ELSE 0 END), 0)

// Cost Pass-Through Gap (fact_price_history)
AVG([price_change_pct]) - AVG([cost_change_pct])
```

---

## 3. Recommended Layout Wireframes (1366 × 800 Fixed Canvas)

### Dashboard 1 — Executive Sales Performance
- **Top Strip:** 6 KPI cards (Total Revenue, Gross Profit, GM %, Target Attainment, YoY Growth, AOV)
- **Middle Row:** Dual-axis Combo (Monthly Revenue Bars + Target Line + GM % Line) | Regional Horizontal Bar vs Target Reference Line
- **Bottom Row:** Category Revenue + GM % Bar | Segment Donut | MoM/YoY Growth Sparkbars
- **Global Filters:** Year, Region, Customer Segment, Category

### Dashboard 2 — Customer Profitability
- **Top Strip:** Active Accounts, Annual Retention %, Low-Margin Watchlist, Inactive 60d+ Count, Cross-Sell Opportunity £
- **Main Row:** Scatter Plot (`SUM(line_revenue)` vs `GM %`, reference line at 14.5% GM) | Top 12 GP Customers Bar
- **Bottom Row:** Quarterly Cohort Retention Heatmap | Segment × Category Penetration Matrix | Inactive Accounts Action Table

### Dashboard 3 — Sales Pipeline
- **Top Strip:** Open Opps, Expected Revenue, Weighted Pipeline, Win Conversion %, Won Value, Lost Value
- **Main Row:** Open Pipeline Stage Bar (Expected vs Weighted) | Lost Reasons Bar
- **Bottom Row:** Segment Conversion Combo | Sales Rep Leaderboard Table

### Dashboard 4 — Pricing & Margin Analysis
- **Top Strip:** 2025 GM %, 2026 GM %, YoY Erosion (bps), Avg Discount %, Promo Share %, Est. GP Uplift £
- **Main Row:** Margin Erosion Waterfall (2025 GM → Cost/Price Gap → Mix → Discount Drag → 2026 GM) | SKU Scatter (Rev vs GM %)
- **Bottom Row:** Discount Band vs GM % | Price Event Cost vs List Price Bar | Actionable Recommendations Table

---

## 4. Reference Prototype
Open `dashboards/index.html` in any browser to view the completed, fully interactive offline Plotly version of all 4 dashboards + Forecasting + Data Quality Audit.
