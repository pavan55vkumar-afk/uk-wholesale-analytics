-- Dashboard 1: executive sales performance

-- Targets are monthly. Each month is spread over its days in the shape of last year's sales (same weekday,
-- 364 days earlier), so a part month before Christmas is not flattered by an even split.
CREATE TABLE target_day AS
WITH ly AS (SELECT date(order_date, '+364 days') AS date, SUM(line_revenue) AS rev FROM fact_sales GROUP BY 1)
SELECT d.date, d.month_start, d.week_start, COALESCE(ly.rev, 0) / SUM(ly.rev) OVER (PARTITION BY d.month_start) AS weight
FROM dim_date d LEFT JOIN ly USING (date) WHERE d.month_start IN (SELECT month_start FROM fact_target);

CREATE TABLE mart_target AS
WITH done AS (
    SELECT month_start, SUM(CASE WHEN date <= (SELECT as_of FROM report_date) THEN weight ELSE 0 END) AS elapsed
    FROM target_day GROUP BY month_start
)
SELECT t.*, t.target_revenue_gbp * done.elapsed AS target_to_date_gbp
FROM fact_target t JOIN done USING (month_start);

CREATE TABLE mart_monthly AS
WITH m AS (
    SELECT month_start, SUM(line_revenue) AS revenue, SUM(gross_profit) AS gross_profit,
           COUNT(DISTINCT sale_order_id) AS orders, COUNT(DISTINCT customer_id) AS customers
    FROM v_sales WHERE order_date <= (SELECT as_of FROM report_date) GROUP BY month_start
),
t AS (SELECT month_start, SUM(target_to_date_gbp) AS target FROM mart_target GROUP BY month_start),
-- same days of the month last year and last month, so a part month is compared fairly
lfl AS (
    SELECT d.month_start,
           SUM(CASE WHEN s.k = 'PY' THEN s.line_revenue END) AS revenue_py,
           SUM(CASE WHEN s.k = 'PM' THEN s.line_revenue END) AS revenue_pm
    FROM (SELECT 'PY' AS k, date(order_date, '+1 year') AS shifted, line_revenue FROM fact_sales
          UNION ALL
          SELECT 'PM', strftime('%Y-%m-', order_date, 'start of month', '+1 month')
                       || MIN(strftime('%d', order_date), strftime('%d', order_date, 'start of month', '+2 months', '-1 day')),
                 line_revenue FROM fact_sales) s
    JOIN dim_date d ON d.date = s.shifted
    WHERE s.shifted <= (SELECT as_of FROM report_date)
    GROUP BY d.month_start
)
SELECT m.*, m.gross_profit / m.revenue AS gross_margin, m.revenue / m.orders AS avg_order_value,
       t.target, m.revenue / t.target AS attainment,
       lfl.revenue_pm, m.revenue / lfl.revenue_pm - 1 AS mom_growth,
       lfl.revenue_py, m.revenue / lfl.revenue_py - 1 AS yoy_growth
FROM m LEFT JOIN t USING (month_start) LEFT JOIN lfl USING (month_start)
ORDER BY month_start;

CREATE TABLE mart_kpi AS
SELECT SUM(CASE WHEN ytd = 'CY' THEN line_revenue END) AS revenue,
       SUM(CASE WHEN ytd = 'PY' THEN line_revenue END) AS revenue_py,
       SUM(CASE WHEN ytd = 'CY' THEN gross_profit END) AS gross_profit,
       SUM(CASE WHEN ytd = 'PY' THEN gross_profit END) AS gross_profit_py,
       COUNT(DISTINCT CASE WHEN ytd = 'CY' THEN sale_order_id END) AS orders,
       COUNT(DISTINCT CASE WHEN ytd = 'PY' THEN sale_order_id END) AS orders_py,
       (SELECT SUM(target_to_date_gbp) FROM mart_target t, v_period p
         WHERE t.month_start BETWEEN p.cy_start AND p.as_of) AS target,
       (SELECT SUM(target_to_date_gbp * target_margin_pct) / SUM(target_to_date_gbp) FROM mart_target t, v_period p
         WHERE t.month_start BETWEEN p.cy_start AND p.as_of) AS target_margin
FROM v_sales WHERE ytd IS NOT NULL;

CREATE TABLE mart_region AS
WITH a AS (
    SELECT region, SUM(CASE WHEN ytd = 'CY' THEN line_revenue END) AS revenue,
           SUM(CASE WHEN ytd = 'PY' THEN line_revenue END) AS revenue_py,
           SUM(CASE WHEN ytd = 'CY' THEN gross_profit END) AS gross_profit,
           SUM(CASE WHEN ytd = 'PY' THEN gross_profit END) AS gross_profit_py,
           COUNT(DISTINCT CASE WHEN ytd = 'CY' THEN sale_order_id END) AS orders
    FROM v_sales WHERE ytd IS NOT NULL GROUP BY region
), t AS (
    SELECT region, SUM(target_to_date_gbp) AS target FROM mart_target, v_period
    WHERE month_start BETWEEN cy_start AND as_of GROUP BY region
)
SELECT a.*, t.target, revenue - target AS variance, revenue / target AS attainment, revenue / revenue_py - 1 AS yoy_growth,
       gross_profit / revenue AS gross_margin, gross_profit_py / revenue_py AS gross_margin_py, revenue / orders AS avg_order_value
FROM a JOIN t USING (region) ORDER BY revenue DESC;

CREATE TABLE mart_category AS
WITH a AS (
    SELECT category, SUM(CASE WHEN ytd = 'CY' THEN line_revenue END) AS revenue,
           SUM(CASE WHEN ytd = 'PY' THEN line_revenue END) AS revenue_py,
           SUM(CASE WHEN ytd = 'CY' THEN gross_profit END) AS gross_profit,
           SUM(CASE WHEN ytd = 'PY' THEN gross_profit END) AS gross_profit_py
    FROM v_sales WHERE ytd IS NOT NULL GROUP BY category
), t AS (
    SELECT category, SUM(target_to_date_gbp) AS target, MAX(target_margin_pct) AS target_margin FROM mart_target, v_period
    WHERE month_start BETWEEN cy_start AND as_of GROUP BY category
)
SELECT a.*, t.target, t.target_margin, revenue / target AS attainment, revenue / revenue_py - 1 AS yoy_growth,
       gross_profit / revenue AS gross_margin, gross_profit_py / revenue_py AS gross_margin_py,
       (gross_profit / revenue - gross_profit_py / revenue_py) * 10000 AS margin_change_bps
FROM a JOIN t USING (category) ORDER BY revenue DESC;

-- Why did gross profit change? Price / volume / mix / cost bridge at SKU level. The five effects sum exactly.
CREATE TABLE mart_gp_bridge AS
WITH k AS (
    SELECT sku, category,
           SUM(CASE WHEN ytd = 'PY' THEN quantity ELSE 0 END) * 1.0 AS q0,
           SUM(CASE WHEN ytd = 'CY' THEN quantity ELSE 0 END) * 1.0 AS q1,
           SUM(CASE WHEN ytd = 'PY' THEN gross_value ELSE 0 END) AS l0, SUM(CASE WHEN ytd = 'CY' THEN gross_value ELSE 0 END) AS l1,
           SUM(CASE WHEN ytd = 'PY' THEN discount_value ELSE 0 END) AS d0, SUM(CASE WHEN ytd = 'CY' THEN discount_value ELSE 0 END) AS d1,
           SUM(CASE WHEN ytd = 'PY' THEN cost_value ELSE 0 END) AS c0, SUM(CASE WHEN ytd = 'CY' THEN cost_value ELSE 0 END) AS c1
    FROM v_sales WHERE ytd IS NOT NULL GROUP BY sku, category
), tot AS (SELECT SUM(q1) / SUM(q0) AS growth FROM k)
SELECT category,
       SUM(l0 - d0 - c0)                                   AS gp_py,
       SUM((l0 - d0 - c0) * (growth - 1))                  AS volume_effect,
       SUM((l0 - d0 - c0) * (q1 / q0 - growth))            AS mix_effect,
       SUM(l1 - l0 * q1 / q0)                              AS list_price_effect,
       -SUM(d1 - d0 * q1 / q0)                             AS discount_effect,
       -SUM(c1 - c0 * q1 / q0)                             AS supplier_cost_effect,
       SUM(l1 - d1 - c1)                                   AS gp_cy
FROM k CROSS JOIN tot GROUP BY category;
