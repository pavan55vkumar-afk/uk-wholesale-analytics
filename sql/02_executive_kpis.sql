-- ============================================================================
-- Dashboard 1: Executive Sales Performance Queries
-- Thames & Shire Wholesale Ltd (SYNTHETIC DATA)
-- ============================================================================

-- Q1: Monthly Revenue, GP, Gross Margin, AOV, MoM Growth & YoY Growth
WITH monthly AS (
    SELECT
        year_month,
        year,
        month,
        ROUND(SUM(line_revenue), 2)                     AS revenue_gbp,
        ROUND(SUM(gross_profit), 2)                     AS gross_profit_gbp,
        ROUND(SUM(gross_profit) / NULLIF(SUM(line_revenue), 0), 4) AS gross_margin_pct,
        COUNT(DISTINCT order_id)                        AS total_orders,
        ROUND(SUM(line_revenue) / NULLIF(COUNT(DISTINCT order_id), 0), 2) AS avg_order_value_gbp
    FROM fact_sales
    GROUP BY year_month, year, month
),
targets AS (
    SELECT
        strftime('%Y-%m', month_start) AS year_month,
        ROUND(SUM(target_revenue_gbp), 2) AS target_revenue_gbp
    FROM fact_targets
    GROUP BY strftime('%Y-%m', month_start)
)
SELECT
    m.year_month,
    m.revenue_gbp,
    t.target_revenue_gbp,
    ROUND(m.revenue_gbp - t.target_revenue_gbp, 2) AS target_variance_gbp,
    ROUND(m.revenue_gbp / NULLIF(t.target_revenue_gbp, 0), 4) AS target_attainment_pct,
    m.gross_profit_gbp,
    m.gross_margin_pct,
    m.total_orders,
    m.avg_order_value_gbp,
    ROUND((m.revenue_gbp - LAG(m.revenue_gbp, 1) OVER (ORDER BY m.year_month))
          / NULLIF(LAG(m.revenue_gbp, 1) OVER (ORDER BY m.year_month), 0), 4) AS mom_growth_pct,
    ROUND((m.revenue_gbp - LAG(m.revenue_gbp, 12) OVER (ORDER BY m.year_month))
          / NULLIF(LAG(m.revenue_gbp, 12) OVER (ORDER BY m.year_month), 0), 4) AS yoy_growth_pct
FROM monthly m
LEFT JOIN targets t ON t.year_month = m.year_month
ORDER BY m.year_month;

-- Q2: 2026 Regional Sales Performance vs Target & Prior Year
WITH r_actual AS (
    SELECT
        region,
        SUM(CASE WHEN year = 2026 THEN line_revenue ELSE 0 END) AS rev_2026,
        SUM(CASE WHEN year = 2025 THEN line_revenue ELSE 0 END) AS rev_2025,
        SUM(CASE WHEN year = 2026 THEN gross_profit ELSE 0 END) AS gp_2026,
        COUNT(DISTINCT CASE WHEN year = 2026 THEN order_id END) AS orders_2026
    FROM fact_sales
    GROUP BY region
),
r_target AS (
    SELECT region, SUM(target_revenue_gbp) AS target_2026
    FROM fact_targets
    WHERE year = 2026
    GROUP BY region
)
SELECT
    a.region,
    ROUND(a.rev_2026, 2) AS rev_2026,
    ROUND(t.target_2026, 2) AS target_2026,
    ROUND(a.rev_2026 - t.target_2026, 2) AS variance_gbp,
    ROUND(a.rev_2026 / NULLIF(t.target_2026, 0), 4) AS attainment_pct,
    ROUND(a.gp_2026 / NULLIF(a.rev_2026, 0), 4) AS gm_2026,
    ROUND((a.rev_2026 / NULLIF(a.rev_2025, 0)) - 1.0, 4) AS yoy_growth_pct,
    ROUND(a.rev_2026 / NULLIF(a.orders_2026, 0), 2) AS aov_2026
FROM r_actual a
JOIN r_target t ON t.region = a.region
ORDER BY a.rev_2026 DESC;

-- Q3: Category Performance & YoY Margin Movement
SELECT
    category,
    ROUND(SUM(CASE WHEN year = 2026 THEN line_revenue ELSE 0 END), 2) AS rev_2026,
    ROUND(SUM(CASE WHEN year = 2025 THEN line_revenue ELSE 0 END), 2) AS rev_2025,
    ROUND((SUM(CASE WHEN year = 2026 THEN line_revenue ELSE 0 END)
          / NULLIF(SUM(CASE WHEN year = 2025 THEN line_revenue ELSE 0 END), 0)) - 1, 4) AS yoy_rev_growth,
    ROUND(SUM(CASE WHEN year = 2026 THEN gross_profit ELSE 0 END), 2) AS gp_2026,
    ROUND(SUM(CASE WHEN year = 2026 THEN gross_profit ELSE 0 END)
          / NULLIF(SUM(CASE WHEN year = 2026 THEN line_revenue ELSE 0 END), 0), 4) AS gm_2026,
    ROUND(SUM(CASE WHEN year = 2025 THEN gross_profit ELSE 0 END)
          / NULLIF(SUM(CASE WHEN year = 2025 THEN line_revenue ELSE 0 END), 0), 4) AS gm_2025
FROM fact_sales
GROUP BY category
ORDER BY rev_2026 DESC;
