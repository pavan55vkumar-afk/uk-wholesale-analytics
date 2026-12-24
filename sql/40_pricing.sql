-- Dashboard 4: pricing and margin

-- Discount depth: what does each band of discount do to margin?
CREATE TABLE mart_discount_band AS
SELECT CASE WHEN discount_pct < 0.025 THEN '0-2.5%' WHEN discount_pct < 0.05 THEN '2.5-5%' WHEN discount_pct < 0.10 THEN '5-10%'
            WHEN discount_pct < 0.15 THEN '10-15%' WHEN discount_pct < 0.20 THEN '15-20%' ELSE '20%+' END AS band,
       MIN(discount_pct) AS sort_key, COUNT(*) AS lines, SUM(line_revenue) AS revenue, SUM(gross_profit) AS gross_profit,
       SUM(discount_value) AS discount_value, SUM(gross_profit) / SUM(line_revenue) AS gross_margin
FROM v_sales WHERE ytd = 'CY' AND quantity > 0 GROUP BY 1 ORDER BY sort_key;

-- Where the discount came from: agreed terms, promotions, or the salesperson
CREATE TABLE mart_discount_source AS
WITH x AS (SELECT * FROM v_sales WHERE ytd IS NOT NULL AND quantity > 0),
g AS (SELECT ytd, SUM(gross_value) AS gv FROM x GROUP BY ytd)
SELECT u.ytd, u.source, SUM(u.v) AS discount_value, SUM(u.v) / g.gv AS share_of_list_sales
FROM (SELECT ytd, 'Contract terms' AS source, gross_value * contract_disc_pct AS v FROM x
      UNION ALL SELECT ytd, 'Promotions', gross_value * promo_disc_pct FROM x
      UNION ALL SELECT ytd, 'Salesperson discretion', gross_value * discretionary_disc_pct FROM x) u
JOIN g USING (ytd) GROUP BY u.ytd, u.source, g.gv;

-- Each round of price changes: did we pass the cost increase on?
CREATE TABLE mart_price_event AS
SELECT h.effective_date, h.reason, p.category, AVG(h.unit_cost / h.prev_unit_cost - 1) AS cost_change,
       AVG(h.list_price / h.prev_list_price - 1) AS price_change,
       SUM(h.list_price - h.prev_list_price) / NULLIF(SUM(h.unit_cost - h.prev_unit_cost), 0) AS pass_through
FROM fact_price_history h JOIN dim_product p USING (sku)
WHERE h.effective_date > (SELECT MIN(effective_date) FROM fact_price_history)
GROUP BY h.effective_date, h.reason, p.category;

-- Promotions, judged on incremental profit.
-- Baseline = the 28 days before launch, moved by how the NON-promoted categories changed over the same dates
-- (difference in differences), so seasonality is not mistaken for promotion uplift.
CREATE TABLE mart_promotion AS
WITH win AS (
    SELECT p.*, date(start_date, '-28 days') AS base_start, date(start_date, '-1 day') AS base_end,
           MIN(end_date, (SELECT as_of FROM report_date)) AS run_end
    FROM dim_promotion p WHERE start_date <= (SELECT as_of FROM report_date)
), days AS (
    SELECT w.promo_code, SUM(d.date BETWEEN w.start_date AND w.run_end AND is_trading_day) * 1.0 AS promo_days,
           SUM(d.date BETWEEN w.base_start AND w.base_end AND is_trading_day) * 1.0 AS base_days
    FROM win w JOIN dim_date d ON d.date BETWEEN w.base_start AND w.run_end GROUP BY w.promo_code
), v AS (
    SELECT w.promo_code,
           SUM(CASE WHEN s.category = w.category AND s.order_date >= w.start_date THEN gross_value ELSE 0 END) AS promo_list,
           SUM(CASE WHEN s.category = w.category AND s.order_date < w.start_date THEN gross_value ELSE 0 END) AS base_list,
           SUM(CASE WHEN s.category <> w.category AND s.order_date >= w.start_date THEN gross_value ELSE 0 END) AS other_promo,
           SUM(CASE WHEN s.category <> w.category AND s.order_date < w.start_date THEN gross_value ELSE 0 END) AS other_base,
           SUM(CASE WHEN s.category = w.category AND s.order_date >= w.start_date THEN gross_profit ELSE 0 END) AS promo_gp,
           SUM(CASE WHEN s.category = w.category AND s.order_date < w.start_date THEN gross_profit ELSE 0 END) AS base_gp,
           SUM(CASE WHEN s.category = w.category AND s.order_date >= w.start_date THEN line_revenue ELSE 0 END) AS promo_revenue
    FROM win w JOIN fact_sales s ON s.order_date BETWEEN w.base_start AND w.run_end AND s.quantity > 0 AND s.is_suspect = 0
    GROUP BY w.promo_code
), c AS (
    SELECT v.*, (other_promo / promo_days) / (other_base / base_days) AS market_move, promo_days, base_days FROM v JOIN days USING (promo_code)
)
SELECT w.promo_code, w.promo_name, w.category, w.mechanic, w.start_date, w.run_end AS end_date, w.promo_discount_pct,
       c.promo_revenue, c.promo_gp,
       (promo_list / promo_days) / (base_list / base_days * market_move) - 1 AS volume_uplift,
       -- uplift needed for the discount to pay for itself, at the margin earned before the promotion
       w.promo_discount_pct / NULLIF(base_gp / base_list - w.promo_discount_pct, 0) AS break_even_uplift,
       base_gp / base_days * promo_days * market_move AS baseline_gp,
       promo_gp - base_gp / base_days * promo_days * market_move AS incremental_gp
FROM win w JOIN c USING (promo_code) ORDER BY w.start_date;

-- SKU margins, erosion and price recommendations
CREATE TABLE mart_sku AS
WITH s AS (
    SELECT sku, SUM(CASE WHEN ytd = 'CY' THEN line_revenue END) AS revenue, SUM(CASE WHEN ytd = 'PY' THEN line_revenue END) AS revenue_py,
           SUM(CASE WHEN ytd = 'CY' THEN gross_profit END) AS gross_profit, SUM(CASE WHEN ytd = 'PY' THEN gross_profit END) AS gross_profit_py,
           SUM(CASE WHEN ytd = 'CY' THEN discount_value END) / SUM(CASE WHEN ytd = 'CY' THEN gross_value END) AS discount_rate
    FROM v_sales WHERE ytd IS NOT NULL GROUP BY sku
), r AS (  -- the last 13 weeks, excluding likely keying errors, show today's run rate
    SELECT sku, SUM(quantity) AS q13, SUM(line_revenue) AS rev13, SUM(quantity * unit_cost) AS cost13
    FROM fact_sales WHERE order_date > (SELECT date(as_of, '-91 days') FROM report_date) AND is_suspect = 0 GROUP BY sku
), y AS (  -- 52-week volume, for annualising
    SELECT sku, SUM(quantity) AS q52 FROM fact_sales, v_period
    WHERE order_date > r12_start AND order_date <= as_of AND is_suspect = 0 GROUP BY sku
), h AS (
    SELECT DISTINCT sku, FIRST_VALUE(unit_cost) OVER w AS cost0, FIRST_VALUE(list_price) OVER w AS price0,
           LAST_VALUE(unit_cost) OVER w AS cost1, LAST_VALUE(list_price) OVER w AS price1
    FROM fact_price_history WHERE effective_date <= (SELECT as_of FROM report_date)
    WINDOW w AS (PARTITION BY sku ORDER BY effective_date ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING)
), j AS (
    SELECT p.sku, p.product_name, p.category, p.sub_category, s.revenue, s.revenue_py, s.gross_profit,
           s.gross_profit / s.revenue AS gross_margin, s.gross_profit_py / s.revenue_py AS gross_margin_py,
           (s.gross_profit / s.revenue - s.gross_profit_py / s.revenue_py) * 10000 AS margin_change_bps, s.discount_rate,
           h.cost1 / h.cost0 - 1 AS cost_inflation, h.price1 / h.price0 - 1 AS price_increase,
           1 - h.cost0 / h.price0 AS list_margin_start, 1 - h.cost1 / h.price1 AS list_margin_now,
           -- list price rise that restores the January 2024 list margin
           h.cost1 / (h.cost0 / h.price0) / h.price1 - 1 AS price_gap,
           r.rev13 / r.q13 AS net_price, h.cost1 AS unit_cost, y.q52
    FROM dim_product p JOIN s USING (sku) JOIN r USING (sku) JOIN y USING (sku) JOIN h USING (sku)
), rec AS (
    SELECT j.*, CASE WHEN price_gap >= 0.015 THEN ROUND(MIN(price_gap, 0.05), 3) ELSE 0 END AS recommended_increase FROM j
)
SELECT rec.*,
       CASE WHEN price_gap > 0.05 THEN 'Raise price 5% and renegotiate cost'
            WHEN price_gap >= 0.015 THEN 'Raise list price'
            WHEN price_gap <= -0.015 AND gross_margin > 0.30 THEN 'Hold price, push volume'
            ELSE 'Hold price' END AS recommendation,
       -- share of volume we could lose before the price rise costs us money
       recommended_increase * net_price / NULLIF(recommended_increase * net_price + net_price - unit_cost, 0) AS break_even_volume_loss,
       -- annual gross profit change if volume falls 1% (base) or 2% (cautious) for each 1% of price
       q52 * ((1 - 1.0 * recommended_increase) * (net_price * (1 + recommended_increase) - unit_cost) - (net_price - unit_cost)) AS gp_impact_base,
       q52 * ((1 - 2.0 * recommended_increase) * (net_price * (1 + recommended_increase) - unit_cost) - (net_price - unit_cost)) AS gp_impact_cautious
FROM rec ORDER BY gp_impact_base DESC;
