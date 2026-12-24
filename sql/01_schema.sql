-- Star schema for the wholesale warehouse (SQLite). All data is synthetic.
PRAGMA foreign_keys = ON;

CREATE TABLE report_date (as_of TEXT NOT NULL);

CREATE TABLE dim_date (
    date TEXT PRIMARY KEY, month_start TEXT NOT NULL, week_start TEXT NOT NULL,
    year INTEGER NOT NULL, is_trading_day INTEGER NOT NULL
);
CREATE TABLE dim_product (
    sku TEXT PRIMARY KEY, product_name TEXT NOT NULL, category TEXT NOT NULL,
    sub_category TEXT NOT NULL, pack_size TEXT NOT NULL, supplier TEXT NOT NULL
);
CREATE TABLE dim_sales_rep (
    sales_rep_id TEXT PRIMARY KEY, sales_rep_name TEXT NOT NULL, region TEXT NOT NULL, role TEXT NOT NULL
);
CREATE TABLE dim_customer (
    customer_id TEXT PRIMARY KEY, customer_name TEXT NOT NULL UNIQUE, segment TEXT NOT NULL,
    sub_segment TEXT NOT NULL, region TEXT NOT NULL, town TEXT NOT NULL,
    sales_rep_id TEXT NOT NULL REFERENCES dim_sales_rep, account_tier TEXT NOT NULL,
    onboarded_date TEXT NOT NULL, contract_discount_pct REAL NOT NULL, origin TEXT NOT NULL
);
CREATE TABLE dim_promotion (
    promo_code TEXT PRIMARY KEY, promo_name TEXT NOT NULL, start_date TEXT NOT NULL, end_date TEXT NOT NULL,
    category TEXT NOT NULL, promo_discount_pct REAL NOT NULL, mechanic TEXT NOT NULL
);
CREATE TABLE fact_sales (
    invoice_line_id TEXT PRIMARY KEY, order_id TEXT NOT NULL, order_date TEXT NOT NULL REFERENCES dim_date(date),
    customer_id TEXT NOT NULL REFERENCES dim_customer, region TEXT NOT NULL,
    sales_rep_id TEXT NOT NULL REFERENCES dim_sales_rep, sku TEXT NOT NULL REFERENCES dim_product,
    category TEXT NOT NULL, quantity INTEGER NOT NULL, list_price REAL NOT NULL, unit_cost REAL NOT NULL,
    discount_pct REAL NOT NULL, contract_disc_pct REAL NOT NULL, promo_disc_pct REAL NOT NULL,
    discretionary_disc_pct REAL NOT NULL, promo_code TEXT NOT NULL,
    gross_value REAL NOT NULL, discount_value REAL NOT NULL, line_revenue REAL NOT NULL,
    cost_value REAL NOT NULL, gross_profit REAL NOT NULL, gross_margin_pct REAL,
    revenue_corrected INTEGER NOT NULL, is_flagged INTEGER NOT NULL, is_suspect INTEGER NOT NULL
);
CREATE TABLE fact_target (
    month_start TEXT NOT NULL, region TEXT NOT NULL, category TEXT NOT NULL,
    target_revenue_gbp REAL NOT NULL, target_margin_pct REAL NOT NULL,
    PRIMARY KEY (month_start, region, category)
);
CREATE TABLE fact_price_history (
    effective_date TEXT NOT NULL, reason TEXT NOT NULL, sku TEXT NOT NULL REFERENCES dim_product,
    prev_unit_cost REAL NOT NULL, unit_cost REAL NOT NULL, prev_list_price REAL NOT NULL, list_price REAL NOT NULL,
    PRIMARY KEY (effective_date, sku)
);
CREATE TABLE fact_opportunity (
    opportunity_id TEXT PRIMARY KEY, prospect_name TEXT NOT NULL, segment TEXT NOT NULL, region TEXT NOT NULL,
    sales_rep_id TEXT NOT NULL REFERENCES dim_sales_rep, lead_source TEXT NOT NULL, created_date TEXT NOT NULL,
    stage TEXT NOT NULL, status TEXT NOT NULL CHECK (status IN ('Open', 'Won', 'Lost')),
    annual_value_gbp REAL NOT NULL, crm_probability REAL NOT NULL, expected_close_date TEXT NOT NULL,
    closed_date TEXT, lost_reason TEXT, customer_id TEXT REFERENCES dim_customer
);
CREATE TABLE fact_opportunity_stage (
    opportunity_id TEXT NOT NULL REFERENCES fact_opportunity, stage TEXT NOT NULL, entered_date TEXT NOT NULL,
    PRIMARY KEY (opportunity_id, stage)
);
CREATE INDEX ix_sales_date ON fact_sales(order_date);
CREATE INDEX ix_sales_customer ON fact_sales(customer_id, order_date);
CREATE INDEX ix_sales_sku ON fact_sales(sku, order_date);

-- Like-for-like periods: this year to date, and the same dates last year
CREATE VIEW v_period AS
SELECT as_of,
       strftime('%Y-01-01', as_of)          AS cy_start,
       date(as_of, '-1 year')               AS py_end,
       strftime('%Y-01-01', as_of, '-1 year') AS py_start,
       date(as_of, '-364 days')             AS r12_start,      -- rolling 52 weeks
       date(as_of, '-728 days')             AS prev_r12_start
FROM report_date;

CREATE VIEW v_sales AS
SELECT s.*, CASE WHEN s.quantity > 0 THEN s.order_id END AS sale_order_id,  -- credit notes are not orders
       c.segment, c.account_tier, d.month_start, d.week_start, d.year,
       CASE WHEN s.order_date BETWEEN p.cy_start AND p.as_of THEN 'CY'
            WHEN s.order_date BETWEEN p.py_start AND p.py_end THEN 'PY' END AS ytd
FROM fact_sales s
JOIN dim_customer c USING (customer_id)
JOIN dim_date d ON d.date = s.order_date
CROSS JOIN v_period p;
