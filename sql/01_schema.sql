-- ============================================================================
-- Thames & Shire Wholesale Ltd — Analytical Data Warehouse Star Schema (SQLite)
-- SYNTHETIC DATA — Independent UK Wholesale Portfolio Project
-- ============================================================================

DROP TABLE IF EXISTS fact_sales;
DROP TABLE IF EXISTS fact_targets;
DROP TABLE IF EXISTS fact_pipeline;
DROP TABLE IF EXISTS fact_price_history;
DROP TABLE IF EXISTS fact_pricing_recommendations;
DROP TABLE IF EXISTS flagged_transactions;
DROP TABLE IF EXISTS data_quality_audit;
DROP TABLE IF EXISTS dim_customers;
DROP TABLE IF EXISTS dim_products;
DROP TABLE IF EXISTS dim_sales_reps;
DROP TABLE IF EXISTS dim_promotions;

CREATE TABLE dim_sales_reps (
    sales_rep_id      TEXT PRIMARY KEY,
    sales_rep_name    TEXT NOT NULL,
    region            TEXT NOT NULL,
    role              TEXT NOT NULL,
    annual_quota_gbp  REAL NOT NULL,
    hire_date         TEXT NOT NULL,
    data_source       TEXT NOT NULL
);

CREATE TABLE dim_products (
    sku               TEXT PRIMARY KEY,
    product_name      TEXT NOT NULL,
    category          TEXT NOT NULL,
    sub_category      TEXT NOT NULL,
    pack_size         TEXT NOT NULL,
    base_unit_cost    REAL NOT NULL,
    base_list_price   REAL NOT NULL,
    unit_type         TEXT NOT NULL,
    supplier          TEXT NOT NULL,
    base_margin_pct   REAL NOT NULL,
    is_active         INTEGER NOT NULL,
    data_source       TEXT NOT NULL
);

CREATE TABLE dim_customers (
    customer_id           TEXT PRIMARY KEY,
    customer_name         TEXT NOT NULL,
    customer_segment      TEXT NOT NULL,
    sub_segment           TEXT NOT NULL,
    account_tier          TEXT NOT NULL,
    region                TEXT NOT NULL,
    city                  TEXT NOT NULL,
    sales_rep_id          TEXT REFERENCES dim_sales_reps(sales_rep_id),
    onboarded_date        TEXT NOT NULL,
    contract_discount_pct REAL NOT NULL,
    payment_terms_days    INTEGER NOT NULL,
    data_source           TEXT NOT NULL
);

CREATE TABLE dim_promotions (
    promo_code          TEXT PRIMARY KEY,
    promo_name          TEXT NOT NULL,
    start_date          TEXT NOT NULL,
    end_date            TEXT NOT NULL,
    target_category     TEXT NOT NULL,
    promo_discount_pct  REAL NOT NULL,
    mechanic            TEXT NOT NULL,
    data_source         TEXT NOT NULL
);

CREATE TABLE fact_sales (
    invoice_line_id         TEXT PRIMARY KEY,
    order_id                TEXT NOT NULL,
    order_date              TEXT NOT NULL,
    customer_id             TEXT NOT NULL REFERENCES dim_customers(customer_id),
    customer_segment        TEXT NOT NULL,
    region                  TEXT NOT NULL,
    sales_rep_id            TEXT NOT NULL REFERENCES dim_sales_reps(sales_rep_id),
    sku                     TEXT NOT NULL REFERENCES dim_products(sku),
    category                TEXT NOT NULL,
    quantity                INTEGER NOT NULL,
    list_price              REAL NOT NULL,
    unit_price              REAL NOT NULL,
    unit_cost               REAL NOT NULL,
    discount_pct            REAL NOT NULL,
    promo_code              TEXT,
    line_revenue            REAL NOT NULL,
    raw_line_revenue        REAL NOT NULL,
    expected_line_revenue   REAL NOT NULL,
    revenue_variance_gbp    REAL NOT NULL,
    revenue_validation_flag INTEGER NOT NULL,
    list_revenue            REAL NOT NULL,
    gross_before_discount   REAL NOT NULL,
    discount_amount         REAL NOT NULL,
    price_vs_list_variance  REAL NOT NULL,
    cogs                    REAL NOT NULL,
    gross_profit            REAL NOT NULL,
    gross_margin_pct        REAL NOT NULL,
    is_promo                INTEGER NOT NULL,
    year                    INTEGER NOT NULL,
    quarter                 TEXT NOT NULL,
    year_quarter            TEXT NOT NULL,
    month                   INTEGER NOT NULL,
    year_month              TEXT NOT NULL,
    month_start             TEXT NOT NULL,
    iso_year                INTEGER NOT NULL,
    iso_week                INTEGER NOT NULL,
    year_week               TEXT NOT NULL,
    week_start              TEXT NOT NULL,
    anomaly_reasons         TEXT,
    is_unusual_transaction  INTEGER NOT NULL,
    payment_terms_days      INTEGER NOT NULL,
    source_file             TEXT,
    data_source             TEXT NOT NULL
);

CREATE TABLE fact_targets (
    month_start             TEXT NOT NULL,
    year                    INTEGER NOT NULL,
    month                   INTEGER NOT NULL,
    region                  TEXT NOT NULL,
    customer_segment        TEXT NOT NULL,
    target_revenue_gbp      REAL NOT NULL,
    target_gross_margin_pct REAL NOT NULL,
    data_source             TEXT NOT NULL,
    PRIMARY KEY (month_start, region, customer_segment)
);

CREATE TABLE fact_pipeline (
    opportunity_id       TEXT PRIMARY KEY,
    prospect_name        TEXT NOT NULL,
    customer_segment     TEXT NOT NULL,
    region               TEXT NOT NULL,
    sales_rep_id         TEXT NOT NULL REFERENCES dim_sales_reps(sales_rep_id),
    sales_rep_name       TEXT NOT NULL,
    lead_source          TEXT NOT NULL,
    stage                TEXT NOT NULL,
    status               TEXT NOT NULL,
    probability          REAL NOT NULL,
    deal_value_gbp       REAL NOT NULL,
    weighted_value_gbp   REAL NOT NULL,
    created_date         TEXT NOT NULL,
    expected_close_date  TEXT NOT NULL,
    sales_cycle_days     INTEGER NOT NULL,
    lost_reason          TEXT,
    data_source          TEXT NOT NULL
);

CREATE TABLE fact_price_history (
    effective_date    TEXT NOT NULL,
    event_name        TEXT NOT NULL,
    sku               TEXT NOT NULL REFERENCES dim_products(sku),
    category          TEXT NOT NULL,
    prev_unit_cost    REAL NOT NULL,
    unit_cost         REAL NOT NULL,
    cost_change_pct   REAL NOT NULL,
    prev_list_price   REAL NOT NULL,
    list_price        REAL NOT NULL,
    price_change_pct  REAL NOT NULL,
    list_margin_pct   REAL NOT NULL,
    data_source       TEXT NOT NULL,
    PRIMARY KEY (effective_date, sku)
);

CREATE INDEX idx_sales_order_date ON fact_sales(order_date);
CREATE INDEX idx_sales_customer   ON fact_sales(customer_id);
CREATE INDEX idx_sales_sku        ON fact_sales(sku);
CREATE INDEX idx_sales_region     ON fact_sales(region);
CREATE INDEX idx_sales_ym         ON fact_sales(year_month);
