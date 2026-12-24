# Power Query (M) Automation Guide

These Power Query M scripts mirror the Python ETL pipeline so Excel / Power BI users can refresh directly from `data/raw/weekly_batches/` without writing Python:

1. **`clean_weekly_sales.pq`** — Combines all weekly CSV drop files, trims/normalizes text casing (`region`, `customer_segment`), deduplicates by `invoice_line_id`, imputes missing discounts, validates line revenue formulas, calculates COGS/gross profit/gross margin %, and flags unusual transactions.
2. **`merge_targets_and_kpis.pq`** — Aggregates cleaned sales to `month_start × region × customer_segment`, joins `data/exports/tableau/fact_targets.csv`, and outputs `revenue_variance_gbp`, `target_attainment_pct`, `gross_margin_pct`, and `avg_order_value_gbp`.

## How to Run in Excel (or Power BI Desktop)
1. Open Excel → **Data** → **Get Data** → **From Other Sources** → **Blank Query**.
2. Open **Advanced Editor** and paste `clean_weekly_sales.pq`.
3. Update `FolderPath` to match your local repo path (macOS or Windows).
4. Repeat for `fact_targets.csv` (load as connection only) and `merge_targets_and_kpis.pq`.
5. Click **Close & Load** to create refreshable Excel tables / PivotTables.

> All data processed by these queries is **SYNTHETIC** for an independent portfolio project.
