-- Dashboard 2: customer profitability, retention and cross-sell

-- What margin SHOULD this customer make, given the categories it buys?
-- Comparing actual with this separates "buys low-margin goods" from "we give too much away".
CREATE TABLE mart_customer AS
WITH cat_margin AS (
    SELECT category, SUM(gross_profit) / SUM(line_revenue) AS gm FROM v_sales WHERE ytd = 'CY' GROUP BY category
), cy AS (
    SELECT s.customer_id, SUM(line_revenue) AS revenue, SUM(gross_profit) AS gross_profit,
           SUM(line_revenue * m.gm) AS expected_gp, SUM(discount_value) / SUM(gross_value) AS discount_rate,
           COUNT(DISTINCT sale_order_id) AS orders, COUNT(DISTINCT s.category) AS categories_bought
    FROM v_sales s JOIN cat_margin m USING (category) WHERE ytd = 'CY' GROUP BY s.customer_id
), py AS (
    SELECT customer_id, SUM(line_revenue) AS revenue_py, SUM(gross_profit) AS gross_profit_py
    FROM v_sales WHERE ytd = 'PY' GROUP BY customer_id
), life AS (
    SELECT customer_id, MIN(order_date) AS first_order, MAX(order_date) AS last_order
    FROM fact_sales WHERE quantity > 0 GROUP BY customer_id
), gaps AS (  -- the customer's own rhythm in the 52 weeks before its last order
    SELECT s.customer_id, COUNT(DISTINCT s.order_date) AS order_days, SUM(s.line_revenue) AS last_52w_revenue,
           (julianday(l.last_order) - julianday(MIN(s.order_date))) / NULLIF(COUNT(DISTINCT s.order_date) - 1, 0) AS avg_gap_days
    FROM fact_sales s JOIN life l USING (customer_id)
    WHERE s.quantity > 0 AND s.order_date > date(l.last_order, '-364 days') GROUP BY s.customer_id
), j AS (
    SELECT c.customer_id, c.customer_name, c.segment, c.sub_segment, c.region, c.account_tier, c.sales_rep_id, c.origin,
           c.contract_discount_pct, l.first_order, l.last_order, g.avg_gap_days, g.last_52w_revenue,
           COALESCE(cy.revenue, 0) AS revenue, COALESCE(cy.gross_profit, 0) AS gross_profit, cy.expected_gp,
           cy.discount_rate, COALESCE(cy.orders, 0) AS orders, COALESCE(cy.categories_bought, 0) AS categories_bought,
           COALESCE(py.revenue_py, 0) AS revenue_py, COALESCE(py.gross_profit_py, 0) AS gross_profit_py,
           julianday((SELECT as_of FROM report_date)) - julianday(l.last_order) AS days_since_order
    FROM dim_customer c JOIN life l USING (customer_id) LEFT JOIN gaps g USING (customer_id)
    LEFT JOIN cy USING (customer_id) LEFT JOIN py USING (customer_id)
)
SELECT j.*, gross_profit / NULLIF(revenue, 0) AS gross_margin, expected_gp / NULLIF(revenue, 0) AS expected_margin,
       gross_profit - expected_gp AS margin_gap_gbp,
       CASE WHEN days_since_order > 365 THEN 'Lost'
            WHEN days_since_order >= 90 THEN 'Inactive'
            WHEN days_since_order > MAX(21, 3 * COALESCE(avg_gap_days, 14)) THEN 'At risk'
            ELSE 'Active' END AS status,
       RANK() OVER (ORDER BY revenue DESC) AS revenue_rank,
       RANK() OVER (ORDER BY gross_profit DESC) AS profit_rank
FROM j;

-- Rolling 52 weeks against the 52 weeks before
CREATE TABLE mart_retention AS
WITH b AS (
    SELECT s.customer_id, s.segment, s.region,
           SUM(CASE WHEN order_date > r12_start THEN line_revenue ELSE 0 END) AS now_rev,
           SUM(CASE WHEN order_date <= r12_start THEN line_revenue ELSE 0 END) AS prev_rev
    FROM v_sales s CROSS JOIN v_period
    WHERE order_date > prev_r12_start AND order_date <= as_of GROUP BY s.customer_id, s.segment, s.region
), g AS (
    SELECT 'Total' AS dimension, 'All customers' AS member, * FROM b
    UNION ALL SELECT 'Segment', segment, * FROM b
    UNION ALL SELECT 'Region', region, * FROM b
)
SELECT dimension, member,
       SUM(prev_rev > 0) AS customers_before,
       SUM(prev_rev > 0 AND now_rev > 0) AS customers_kept,
       SUM(prev_rev <= 0 AND now_rev > 0) AS customers_new,
       1.0 * SUM(prev_rev > 0 AND now_rev > 0) / SUM(prev_rev > 0) AS customer_retention,
       SUM(CASE WHEN prev_rev > 0 THEN MIN(now_rev, prev_rev) END) / SUM(CASE WHEN prev_rev > 0 THEN prev_rev END) AS gross_revenue_retention,
       SUM(CASE WHEN prev_rev > 0 THEN now_rev END) / SUM(CASE WHEN prev_rev > 0 THEN prev_rev END) AS net_revenue_retention
FROM g GROUP BY dimension, member;

-- Cohorts of newly won customers: share still ordering N quarters after their first order
CREATE TABLE mart_cohort AS
WITH q AS (
    SELECT DISTINCT s.customer_id,
           (CAST(strftime('%Y', order_date) AS INT) * 4 + (CAST(strftime('%m', order_date) AS INT) - 1) / 3) AS qn
    FROM fact_sales s JOIN dim_customer c USING (customer_id) WHERE c.origin = 'Won opportunity' AND s.quantity > 0
), f AS (SELECT customer_id, MIN(qn) AS q0 FROM q GROUP BY customer_id),
size AS (SELECT q0, COUNT(*) AS cohort_size FROM f GROUP BY q0)
SELECT (q0 / 4) || ' Q' || (q0 % 4 + 1) AS cohort, qn - q0 AS quarters_since, cohort_size,
       COUNT(*) AS active_customers, 1.0 * COUNT(*) / cohort_size AS share_active
FROM q JOIN f USING (customer_id) JOIN size USING (q0) GROUP BY q0, qn, cohort_size;

-- Cross-sell: active customers missing a category that most of their segment buys.
-- Value = the category's normal share of spend among segment peers x this customer's own revenue.
CREATE TABLE mart_cross_sell AS
WITH spend AS (
    SELECT customer_id, segment, category, SUM(line_revenue) AS rev, SUM(gross_profit) AS gp
    FROM v_sales WHERE ytd = 'CY' GROUP BY customer_id, segment, category HAVING SUM(line_revenue) > 0
), total AS (SELECT customer_id, segment, SUM(rev) AS rev FROM spend GROUP BY customer_id, segment),
seg AS (SELECT segment, COUNT(*) AS n FROM total GROUP BY segment),
peer AS (
    SELECT s.segment, s.category, 1.0 * COUNT(*) / g.n AS penetration, SUM(s.rev) / SUM(t.rev) AS share_of_spend,
           SUM(s.gp) / SUM(s.rev) AS gm
    FROM spend s JOIN total t USING (customer_id) JOIN seg g ON g.segment = s.segment GROUP BY s.segment, s.category, g.n
)
SELECT c.customer_id, c.customer_name, c.segment, c.region, c.sales_rep_id, p.category, p.penetration,
       c.revenue, c.revenue * p.share_of_spend / (1 - p.share_of_spend) AS potential_revenue,
       c.revenue * p.share_of_spend / (1 - p.share_of_spend) * p.gm AS potential_gross_profit
FROM mart_customer c JOIN peer p ON p.segment = c.segment
LEFT JOIN spend s ON s.customer_id = c.customer_id AND s.category = p.category
WHERE c.status = 'Active' AND c.revenue > 0 AND s.customer_id IS NULL AND p.penetration >= 0.6
ORDER BY potential_gross_profit DESC;
CREATE TABLE mart_penetration AS
WITH t AS (SELECT segment, COUNT(DISTINCT customer_id) AS n FROM v_sales WHERE ytd = 'CY' GROUP BY segment)
SELECT s.segment, s.category, COUNT(DISTINCT s.customer_id) AS buyers, 1.0 * COUNT(DISTINCT s.customer_id) / t.n AS penetration,
       SUM(line_revenue) AS revenue
FROM v_sales s JOIN t USING (segment) WHERE ytd = 'CY' GROUP BY s.segment, s.category, t.n;
