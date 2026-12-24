-- Dashboard 3: sales pipeline

-- Of the closed deals that reached each stage, how many were won?
-- This measured rate replaces the CRM's default probability when weighting the pipeline.
CREATE TABLE mart_stage AS
WITH r AS (
    SELECT h.stage, o.status, o.annual_value_gbp, o.opportunity_id
    FROM fact_opportunity_stage h JOIN fact_opportunity o USING (opportunity_id)
), crm(stage, stage_order, crm_probability) AS (
    VALUES ('Lead', 1, 0.10), ('Qualified', 2, 0.30), ('Proposal', 3, 0.55), ('Negotiation', 4, 0.80)
)
SELECT crm.stage, crm.stage_order, COUNT(*) AS reached,
       SUM(status = 'Won') AS won, SUM(status = 'Lost') AS lost,
       1.0 * SUM(status = 'Won') / SUM(status <> 'Open') AS historic_win_rate, crm.crm_probability
FROM r JOIN crm USING (stage) GROUP BY crm.stage, crm.stage_order, crm.crm_probability ORDER BY crm.stage_order;

CREATE TABLE mart_open_pipeline AS
SELECT o.opportunity_id, o.prospect_name, o.segment, o.region, r.sales_rep_name, o.lead_source, o.stage, s.stage_order,
       o.created_date, o.expected_close_date, o.annual_value_gbp AS expected_revenue,
       o.annual_value_gbp * o.crm_probability AS weighted_crm,
       o.annual_value_gbp * s.historic_win_rate AS weighted_historic,
       o.expected_close_date < (SELECT as_of FROM report_date) AS is_overdue,
       julianday((SELECT as_of FROM report_date)) - julianday(o.created_date) AS age_days
FROM fact_opportunity o JOIN mart_stage s USING (stage) JOIN dim_sales_rep r USING (sales_rep_id)
WHERE o.status = 'Open' ORDER BY weighted_historic DESC;

CREATE TABLE mart_pipeline_quarter AS
WITH ev AS (
    SELECT created_date AS d, 1 AS created, annual_value_gbp AS created_value, 0 AS won, 0 AS lost, 0.0 AS won_value, 0.0 AS lost_value
    FROM fact_opportunity
    UNION ALL
    SELECT closed_date, 0, 0, status = 'Won', status = 'Lost', annual_value_gbp * (status = 'Won'), annual_value_gbp * (status = 'Lost')
    FROM fact_opportunity WHERE closed_date IS NOT NULL
)
SELECT strftime('%Y', d) || ' Q' || ((strftime('%m', d) + 2) / 3) AS quarter, SUM(created) AS new_opportunities,
       SUM(created_value) AS new_value, SUM(won) AS won, SUM(lost) AS lost, SUM(won_value) AS won_value, SUM(lost_value) AS lost_value,
       1.0 * SUM(won) / NULLIF(SUM(won) + SUM(lost), 0) AS conversion_rate
FROM ev WHERE d >= '2024-01-01' GROUP BY 1 ORDER BY 1;

CREATE TABLE mart_loss AS
SELECT lost_reason, region, COUNT(*) AS deals, SUM(annual_value_gbp) AS lost_value
FROM fact_opportunity WHERE status = 'Lost' GROUP BY lost_reason, region;

CREATE TABLE mart_lead_source AS
SELECT lead_source, COUNT(*) AS opportunities, SUM(status = 'Won') AS won,
       1.0 * SUM(status = 'Won') / SUM(status <> 'Open') AS conversion_rate,
       SUM(CASE WHEN status = 'Won' THEN annual_value_gbp ELSE 0 END) AS won_value
FROM fact_opportunity GROUP BY lead_source ORDER BY conversion_rate DESC;

-- Do won deals deliver? Forecast value against the customer's actual first 52 weeks.
CREATE TABLE mart_deal_delivery AS
SELECT o.opportunity_id, o.sales_rep_id, c.customer_name, o.annual_value_gbp AS promised,
       SUM(s.line_revenue) AS delivered
FROM fact_opportunity o JOIN dim_customer c USING (customer_id)
JOIN fact_sales s ON s.customer_id = c.customer_id AND s.order_date < date(c.onboarded_date, '+364 days')
WHERE date(c.onboarded_date, '+364 days') <= (SELECT as_of FROM report_date)
GROUP BY o.opportunity_id;

CREATE TABLE mart_rep AS
WITH opp AS (
    SELECT sales_rep_id, SUM(status = 'Won') AS won, SUM(status = 'Lost') AS lost,
           1.0 * SUM(status = 'Won') / SUM(status <> 'Open') AS conversion_rate,
           SUM(CASE WHEN status = 'Won' THEN annual_value_gbp ELSE 0 END) AS won_value,
           SUM(CASE WHEN status = 'Open' THEN annual_value_gbp ELSE 0 END) AS open_value
    FROM fact_opportunity GROUP BY sales_rep_id
), s AS (
    SELECT sales_rep_id, SUM(CASE WHEN ytd = 'CY' THEN line_revenue END) AS revenue,
           SUM(CASE WHEN ytd = 'PY' THEN line_revenue END) AS revenue_py,
           SUM(CASE WHEN ytd = 'CY' THEN gross_profit END) AS gross_profit,
           SUM(CASE WHEN ytd = 'CY' AND quantity > 0 THEN gross_value * discretionary_disc_pct END) AS discretionary_discount,
           SUM(CASE WHEN ytd = 'CY' AND quantity > 0 THEN gross_value END) AS gross_value,
           COUNT(DISTINCT CASE WHEN ytd = 'CY' THEN customer_id END) AS customers
    FROM v_sales WHERE ytd IS NOT NULL GROUP BY sales_rep_id
), d AS (SELECT sales_rep_id, SUM(delivered) / SUM(promised) AS delivery_rate FROM mart_deal_delivery GROUP BY sales_rep_id)
SELECT r.sales_rep_id, r.sales_rep_name, r.region, r.role, s.customers, s.revenue, s.revenue / s.revenue_py - 1 AS yoy_growth,
       s.gross_profit, s.gross_profit / s.revenue AS gross_margin, s.discretionary_discount,
       s.discretionary_discount / s.gross_value AS discretionary_rate, opp.won, opp.lost, opp.conversion_rate,
       opp.won_value, opp.open_value, d.delivery_rate
FROM dim_sales_rep r JOIN s USING (sales_rep_id) LEFT JOIN opp USING (sales_rep_id) LEFT JOIN d USING (sales_rep_id)
ORDER BY s.revenue DESC;
