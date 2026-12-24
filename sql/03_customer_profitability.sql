-- ============================================================================
-- Dashboard 2: Customer Profitability, Retention & Cross-Sell Queries
-- Thames & Shire Wholesale Ltd (SYNTHETIC DATA)
-- ============================================================================

-- Q1: Customer Profitability Ranking, Purchase Frequency & Inactivity Flag
WITH ref AS (
    SELECT MAX(order_date) AS max_date FROM fact_sales
),
cust_stats AS (
    SELECT
        s.customer_id,
        COUNT(DISTINCT s.order_id) AS total_orders,
        ROUND(SUM(s.line_revenue), 2) AS total_revenue,
        ROUND(SUM(s.gross_profit), 2) AS total_gp,
        ROUND(SUM(s.gross_profit) / NULLIF(SUM(s.line_revenue), 0), 4) AS gross_margin_pct,
        ROUND(AVG(s.discount_pct), 4) AS avg_discount_pct,
        MIN(s.order_date) AS first_order_date,
        MAX(s.order_date) AS last_order_date,
        COUNT(DISTINCT s.category) AS categories_bought
    FROM fact_sales s
    GROUP BY s.customer_id
)
SELECT
    c.customer_id,
    c.customer_name,
    c.customer_segment,
    c.account_tier,
    c.region,
    cs.total_revenue,
    cs.total_gp,
    cs.gross_margin_pct,
    cs.avg_discount_pct,
    cs.total_orders,
    cs.categories_bought,
    CAST(julianday(r.max_date) - julianday(cs.last_order_date) AS INTEGER) AS days_since_last_order,
    CASE
        WHEN julianday(r.max_date) - julianday(cs.last_order_date) >= 90 THEN 'Inactive (90d+)'
        WHEN julianday(r.max_date) - julianday(cs.last_order_date) >= 60 THEN 'At Risk (60-89d)'
        WHEN cs.gross_margin_pct < 0.145 THEN 'Low-Margin Watch'
        ELSE 'Active & Healthy'
    END AS account_health
FROM cust_stats cs
JOIN dim_customers c ON c.customer_id = cs.customer_id
CROSS JOIN ref r
ORDER BY cs.total_revenue DESC
LIMIT 25;

-- Q2: Low-Margin High-Revenue Accounts ("Margin Drainers")
SELECT
    c.customer_id,
    c.customer_name,
    c.customer_segment,
    c.sub_segment,
    c.account_tier,
    ROUND(SUM(s.line_revenue), 2) AS total_revenue,
    ROUND(SUM(s.gross_profit), 2) AS total_gp,
    ROUND(SUM(s.gross_profit) / NULLIF(SUM(s.line_revenue), 0), 4) AS gm_pct,
    ROUND(AVG(s.discount_pct), 4) AS avg_discount_pct
FROM fact_sales s
JOIN dim_customers c ON c.customer_id = s.customer_id
GROUP BY c.customer_id, c.customer_name, c.customer_segment, c.sub_segment, c.account_tier
HAVING SUM(s.line_revenue) > 80000
   AND (SUM(s.gross_profit) / NULLIF(SUM(s.line_revenue), 0)) < 0.145
ORDER BY total_revenue DESC;

-- Q3: Cross-Selling Gap Analysis (Active Customers missing Catering Supplies)
WITH active_custs AS (
    SELECT
        customer_id,
        SUM(line_revenue) AS rev_total,
        SUM(CASE WHEN category = 'Catering Supplies' THEN line_revenue ELSE 0 END) AS catering_rev
    FROM fact_sales
    WHERE year = 2026
    GROUP BY customer_id
)
SELECT
    c.customer_segment,
    COUNT(*) AS active_customers_2026,
    SUM(CASE WHEN a.catering_rev = 0 THEN 1 ELSE 0 END) AS zero_catering_customers,
    ROUND(1.0 * SUM(CASE WHEN a.catering_rev = 0 THEN 1 ELSE 0 END) / COUNT(*), 4) AS pct_not_buying_catering
FROM active_custs a
JOIN dim_customers c ON c.customer_id = a.customer_id
GROUP BY c.customer_segment
ORDER BY zero_catering_customers DESC;

-- Q4: Annual Customer Retention (2025 Active -> Retained in 2026)
WITH y25 AS (SELECT DISTINCT customer_id FROM fact_sales WHERE year = 2025),
     y26 AS (SELECT DISTINCT customer_id FROM fact_sales WHERE year = 2026)
SELECT
    COUNT(*) AS active_2025_customers,
    SUM(CASE WHEN y26.customer_id IS NOT NULL THEN 1 ELSE 0 END) AS retained_in_2026,
    SUM(CASE WHEN y26.customer_id IS NULL THEN 1 ELSE 0 END) AS churned_after_2025,
    ROUND(1.0 * SUM(CASE WHEN y26.customer_id IS NOT NULL THEN 1 ELSE 0 END) / COUNT(*), 4) AS annual_retention_rate
FROM y25
LEFT JOIN y26 ON y26.customer_id = y25.customer_id;
